"""Full backup as one zip archive: the database, config.json and every photo (covers, references, progress).

    make_archive(path)          writes the archive (works while the app is running)
    restore_archive(path)       puts an archive in place of the current data

Used by the web app (Settings -> Backup: "Download archive" / "Restore from archive") and by tools/archive_tool.py.

Inside the archive:
    manifest.json      format, creation time, schema version of the database, counts
    tracker.db         a consistent snapshot (sqlite3 backup API: no need to stop the app)
    config.json        settings
    photos/...         the photos folder as is

Not included: .env and auth.json (the bot token, the login password), tls/ certificates, logs, orphans/ and backups/.
After a restore on another machine these stay as they are there.
config.json goes in whole, so that a restore brings back a working setup: that includes the Telegram proxy address
(with its password, if it has one), the device API key and the calendar subscription token. Treat the archive as
a private file.

Restore:
- the database is checked and migrated in a temporary directory, and all restored files are prepared there;
- the current database is saved to backups/tracker-before-restore-<date>.db;
- photos and settings are installed with rollback copies. Using the SQLite backup API for the last step commits
  the prepared database without replacing the open file. If installation fails, the previous files are put back.
- extra photos are left in place for the regular orphan check.
"""
import contextlib
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from sqlalchemy import URL, create_engine

from hub.core import migrations
from hub.core.appconfig import CONFIG_FILE, lock_config
from hub.core.database import Base, DATA_DIR, DB_PATH, ProgressPhoto, Project, Reference
from hub.core.filelock import FileLock

FORMAT = 1
PHOTOS_DIR = os.path.join(DATA_DIR, "photos")
BACKUPS_DIR = os.path.join(DATA_DIR, "backups")
ARCHIVE_LOCK = os.path.join(DATA_DIR, ".archive.lock")
KEEP_RESTORE_COPIES = 3

# Photos are JPEG/PNG/WebP already: compressing them again only costs time on a Raspberry Pi
_STORED_EXT = (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".avif")


class ArchiveError(Exception):
    """An archive operation failed. `key` is a locales.json key, `params` its placeholders."""

    def __init__(self, key: str, **params):
        super().__init__(key)
        self.key = key
        self.params = params


def cleanup_temp(max_age_sec: int = 3600) -> int:
    """Removes temp files and folders left by an archive job that was cut off (the app stopped in the middle)."""
    import time
    removed = 0
    try:
        entries = list(os.scandir(DATA_DIR))
    except OSError:
        return 0
    for entry in entries:
        if not entry.name.startswith((".archive-", ".restore-", ".download-", ".upload-")):
            continue
        try:
            if time.time() - entry.stat(follow_symlinks=False).st_mtime < max_age_sec:
                continue
            if entry.is_dir(follow_symlinks=False):
                shutil.rmtree(entry.path, ignore_errors=True)
            else:
                os.remove(entry.path)
            removed += 1
        except OSError:
            continue
    return removed


def archive_name(now: datetime = None) -> str:
    return f"project-hub-{(now or datetime.now()):%Y-%m-%d-%H%M}.zip"


def _copy_db(src_path: str, dst_path: str) -> None:
    with contextlib.closing(sqlite3.connect(src_path, timeout=30)) as src, \
            contextlib.closing(sqlite3.connect(dst_path, timeout=30)) as dst:
        src.backup(dst)


def _snapshot_db(dst_path: str) -> None:
    _copy_db(DB_PATH, dst_path)


def _db_info(db_path: str) -> dict:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    try:
        info = {"db_version": conn.execute("PRAGMA user_version").fetchone()[0]}
        for table in ("projects", "tasks"):
            try:
                info[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            except sqlite3.Error:
                info[table] = 0
        return info
    finally:
        conn.close()


def _photo_files():
    """(full path, path inside the archive) for every file under photos/, symlinks skipped."""
    for root, dirs, files in os.walk(PHOTOS_DIR):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        for name in sorted(files):
            full = os.path.join(root, name)
            if os.path.islink(full) or not os.path.isfile(full):
                continue
            rel = os.path.relpath(full, DATA_DIR).replace(os.sep, "/")
            yield full, rel


def make_archive(out_path: str) -> dict:
    """Publish a complete ZIP at out_path. Returns the manifest."""
    with FileLock(ARCHIVE_LOCK), tempfile.TemporaryDirectory(prefix=".archive-", dir=DATA_DIR) as tmp_dir:
        db_copy = os.path.join(tmp_dir, "tracker.db")
        _snapshot_db(db_copy)
        # Stage the ZIP on the output filesystem, including for CLI exports to another drive.
        out_path = os.path.abspath(out_path)
        photos_on_disk = list(_photo_files())
        out_dir = os.path.dirname(out_path)
        with tempfile.TemporaryDirectory(prefix=".archive-", dir=out_dir) as out_tmp:
            staged = os.path.join(out_tmp, "archive.zip")
            with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as zf:
                # The archive can contain credentials from config.json.
                os.chmod(staged, 0o600)
                zf.write(db_copy, "tracker.db")
                with lock_config():
                    if os.path.isfile(CONFIG_FILE):
                        zf.write(CONFIG_FILE, "config.json")
                photos = set()
                for full, name in photos_on_disk:
                    if os.path.abspath(full) == out_path:
                        continue
                    if _safe_photo_path(name) is None:
                        raise ArchiveError("archive.err_bad_path", name=name)
                    kind = zipfile.ZIP_STORED if name.lower().endswith(_STORED_EXT) else zipfile.ZIP_DEFLATED
                    try:
                        zf.write(full, name, compress_type=kind)
                    except FileNotFoundError:
                        continue  # Missing originals from the snapshot are checked below.
                    photos.add(name)
                _require_photos(db_copy, photos)
                manifest = {
                    "format": FORMAT,
                    "app": "project-hub",
                    "created_at": datetime.now().isoformat(timespec="seconds"),
                    **_db_info(db_copy),
                    "photos": len(photos),
                    "config": "config.json" in zf.namelist(),
                }
                zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            os.replace(staged, out_path)
            return manifest


def _safe_photo_path(name: str):
    """photos/<...> inside the archive -> path relative to photos/, or None for anything unexpected."""
    if not name.startswith("photos/") or name.endswith("/") or "\\" in name:
        return None
    parts = name.split("/")[1:]
    if not parts or any(p in ("", ".", "..") or ":" in p for p in parts):
        return None
    return os.path.join(*parts)


@contextlib.contextmanager
def _open_archive(zip_path: str):
    try:
        zf = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveError("archive.err_not_zip") from exc
    with zf:
        try:
            yield zf
        except (zipfile.BadZipFile, RuntimeError) as exc:
            raise ArchiveError("archive.err_damaged", name=os.path.basename(zip_path)) from exc


def _archive_contents(zf):
    names = set()
    photos = {}
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename
        if name in names:
            raise ArchiveError("archive.err_bad_path", name=name[:80])
        names.add(name)
        if name not in ("manifest.json", "tracker.db", "config.json"):
            rel = _safe_photo_path(name)
            if rel is None:
                raise ArchiveError("archive.err_bad_path", name=name[:80])
            photos[name] = rel
    if not {"manifest.json", "tracker.db"} <= names:
        raise ArchiveError("archive.err_not_ours")
    try:
        manifest = json.loads(zf.read("manifest.json"))
    except ValueError as exc:
        raise ArchiveError("archive.err_not_ours") from exc
    if not isinstance(manifest, dict) or manifest.get("app") != "project-hub":
        raise ArchiveError("archive.err_not_ours")
    version = manifest.get("format", 0)
    if not isinstance(version, int) or version < 0:
        raise ArchiveError("archive.err_not_ours")
    if version > FORMAT:
        raise ArchiveError("archive.err_newer")

    config_bytes = None
    if "config.json" in names:
        config_bytes = zf.read("config.json")
        try:
            cfg = json.loads(config_bytes.decode("utf-8"))
        except ValueError as exc:
            raise ArchiveError("archive.err_bad_config") from exc
        if not isinstance(cfg, dict):
            raise ArchiveError("archive.err_bad_config")
    return manifest, photos, config_bytes


def _extract_file(zf, name: str, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zf.open(name) as src, target.open("wb") as dst:
        shutil.copyfileobj(src, dst, 1024 * 1024)


def _prepare_db(zf, db_path: Path, log) -> None:
    _extract_file(zf, "tracker.db", db_path)
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        try:
            if conn.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ArchiveError("archive.err_bad_db")
            conn.execute("SELECT id FROM projects LIMIT 0")
            conn.execute("SELECT id FROM tasks LIMIT 0")
            version = conn.execute("PRAGMA user_version").fetchone()[0]
        except sqlite3.Error as exc:
            raise ArchiveError("archive.err_bad_db") from exc
    if version > migrations.LATEST:
        raise ArchiveError("archive.err_newer")
    if version < migrations.LATEST:
        staged_engine = create_engine(URL.create("sqlite", database=str(db_path)))
        try:
            Base.metadata.create_all(staged_engine)
        finally:
            staged_engine.dispose()
        migrations.migrate(db_path, had_data=False, log=log)
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        try:
            for table in Base.metadata.sorted_tables:
                columns = ", ".join(c.name for c in table.columns)
                conn.execute(f"SELECT {columns} FROM {table.name} LIMIT 0")
        except sqlite3.Error as exc:
            raise ArchiveError("archive.err_bad_db") from exc


def _require_photos(db_path, names) -> None:
    """Verify original media for every row, including projects in the trash. Previews are optional."""
    media_columns = ((Project.photo, "photos"), (Reference.filename, "photos/refs"),
                     (ProgressPhoto.filename, "photos/progress"))
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        for column, folder in media_columns:
            for (value,) in conn.execute(f"SELECT {column.name} FROM {column.table.name}"):
                if value:
                    name = f"{folder}/{os.path.basename(value)}"
                    if name not in names:
                        raise ArchiveError("archive.err_missing_photo", name=name)


def _check_photos(db_path: Path, manifest: dict, photos: dict) -> None:
    _require_photos(db_path, photos)
    if manifest.get("photos", len(photos)) != len(photos):
        raise ArchiveError("archive.err_damaged", name="manifest.json")


def check_archive(zip_path: str) -> dict:
    """Check the ZIP, its database and the original media using a scratch copy."""
    with _open_archive(zip_path) as zf, tempfile.TemporaryDirectory(prefix="project-hub-check-") as tmp_dir:
        manifest, photos, _ = _archive_contents(zf)
        db_path = Path(tmp_dir, "tracker.db")
        _prepare_db(zf, db_path, log=lambda _: None)
        _check_photos(db_path, manifest, photos)
        bad = zf.testzip()
        if bad:
            raise ArchiveError("archive.err_damaged", name=bad[:80])
    return manifest


def _save_current_db() -> str:
    os.makedirs(BACKUPS_DIR, exist_ok=True)
    if not os.path.isfile(DB_PATH):
        return ""
    path = os.path.join(BACKUPS_DIR, f"tracker-before-restore-{datetime.now():%Y%m%d-%H%M%S-%f}.db")
    with tempfile.TemporaryDirectory(dir=BACKUPS_DIR) as tmp_dir:
        staged = os.path.join(tmp_dir, "tracker.db")
        _snapshot_db(staged)
        os.replace(staged, path)
    return path


def _prune_restore_copies() -> None:
    copies = sorted(f for f in os.listdir(BACKUPS_DIR) if f.startswith("tracker-before-restore-"))
    for old in copies[:-KEEP_RESTORE_COPIES]:
        with contextlib.suppress(OSError):
            os.remove(os.path.join(BACKUPS_DIR, old))


@contextlib.contextmanager
def _install_files(files, log):
    """Keep rollback copies until the SQLite backup commits."""
    rollback_dir = Path(tempfile.mkdtemp(prefix=".restore-files-", dir=BACKUPS_DIR))
    installed = []
    keep_copies = False
    try:
        for staged, target in files:
            target.parent.mkdir(parents=True, exist_ok=True)
            previous = rollback_dir / target.relative_to(DATA_DIR)
            if target.is_symlink():
                raise ArchiveError("archive.err_bad_path", name=target.name)
            if target.exists():
                previous.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, previous)
            else:
                previous = None
            os.replace(staged, target)
            installed.append((target, previous))
        yield
    except BaseException:
        for target, previous in reversed(installed):
            try:
                if previous is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(previous, target)
            except OSError:
                keep_copies = True
                log(f"[ARCHIVE] could not roll back {target}; rollback directory: {rollback_dir}")
        raise
    finally:
        if not keep_copies:
            shutil.rmtree(rollback_dir, ignore_errors=True)


def restore_archive(zip_path: str, with_config: bool = True, log=print) -> dict:
    """Prepare the archive, then install its files and commit the database. Returns a summary."""
    with FileLock(ARCHIVE_LOCK), tempfile.TemporaryDirectory(
        prefix=".restore-", dir=DATA_DIR, ignore_cleanup_errors=True
    ) as tmp:
        staging = Path(tmp)
        with _open_archive(zip_path) as zf:
            manifest, photos, config_bytes = _archive_contents(zf)
            unpack_bytes = zf.getinfo("tracker.db").file_size + sum(zf.getinfo(name).file_size for name in photos)
            if unpack_bytes > shutil.disk_usage(DATA_DIR).free:
                raise ArchiveError("archive.err_no_space")
            db_tmp = staging / "tracker.db"
            _prepare_db(zf, db_tmp, log)
            _check_photos(db_tmp, manifest, photos)

            files = []
            photo_root = Path(PHOTOS_DIR)
            for name, rel in photos.items():
                target = photo_root / rel
                if not target.parent.resolve().is_relative_to(photo_root.resolve()):
                    raise ArchiveError("archive.err_bad_path", name=name[:80])
                staged = staging / name
                _extract_file(zf, name, staged)
                files.append((staged, target))

        config = with_config and config_bytes is not None
        if config:
            staged = staging / "config.json"
            staged.write_bytes(config_bytes)
            staged.chmod(0o600)
            files.append((staged, Path(CONFIG_FILE)))

        with lock_config():
            saved = _save_current_db()
            if saved:
                log(f"[ARCHIVE] current database saved to {saved}")
            with _install_files(files, log):
                # The SQLite backup commits as one transaction on the destination.
                _copy_db(db_tmp, DB_PATH)
        with contextlib.suppress(OSError):
            _prune_restore_copies()
    summary = {
        "created_at": manifest.get("created_at", ""),
        "projects": manifest.get("projects", 0),
        "tasks": manifest.get("tasks", 0),
        "photos": len(photos),
        "config": config,
        "saved_copy": os.path.basename(saved),
    }
    log(f"[ARCHIVE] restored: {summary}")
    return summary
