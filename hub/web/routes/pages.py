"""The page itself and the PWA files."""
import os

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, HTMLResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from hub.core import progress
from hub.core.appconfig import load_config
from hub.core.constants import PROJECT_STATUSES, STATUS_FINISHED
from hub.core.convert import iso_date
from hub.core.database import Activity, ProgressPhoto, Project, Task
from hub.core.i18n import get_lang, table_for, tr
from hub.core.photofiles import photo_url
from hub.core.queries import live_project, live_projects
from hub.paths import BASE_DIR
from hub.web import ics
from hub.web.deps import get_db
from hub.web.templating import templates

router = APIRouter()


# PWA (install on a phone home screen). The service worker and the manifest are served from the site root:
# a service worker only controls URLs below its own, so from /static/ it could not serve the main page.
@router.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(os.path.join(BASE_DIR, "static", "sw.js"), media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


@router.get("/manifest.webmanifest", include_in_schema=False)
def web_manifest():
    return FileResponse(os.path.join(BASE_DIR, "static", "manifest.webmanifest"),
                        media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@router.get("/favicon.ico", include_in_schema=False)
def favicon():
    ico_path = os.path.join(BASE_DIR, "static", "favicon.ico")
    if os.path.exists(ico_path):
        return FileResponse(ico_path, media_type="image/x-icon", headers={"Cache-Control": "public, max-age=86400"})
    png_path = os.path.join(BASE_DIR, "static", "icons", "favicon-32.png")
    return FileResponse(png_path, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@router.get("/", response_class=HTMLResponse)
def index(request: Request):
    lang = get_lang()
    return templates.TemplateResponse(
        request=request, name="index.html",
        context={"lang": lang, "i18n": table_for(lang), "date_format": load_config()["DATE_FORMAT"],
                 "calendar_export": ics.enabled()},
    )


_PASSPORT_PRIORITIES = {
    "Low": "passport.priority_low",
    "Medium": "passport.priority_medium",
    "High": "passport.priority_high",
    "Critical": "passport.priority_critical",
}


def _passport_duration(minutes):
    if not minutes:
        return ""
    hours, remainder = divmod(minutes, 60)
    if not hours:
        return tr("passport.duration_m", m=remainder)
    return tr("passport.duration_hm", h=hours, m=f"{remainder:02d}")


def _passport_details(db, project):
    tasks = db.query(Task).filter_by(project_id=project.id).all()
    photos = [progress.serialize(photo) for photo in reversed(progress.list_photos(db, project.id))]
    completed = project.completed_at
    started = None
    recorded_period = False
    if completed:
        events = db.query(func.min(Activity.created_at)).filter(
            Activity.project_id == project.id, Activity.created_at <= completed,
        )
        started = events.filter(Activity.kind == "project_created").scalar()
        if started is None:
            first_photo = db.query(func.min(ProgressPhoto.created_at)).filter(
                ProgressPhoto.project_id == project.id, ProgressPhoto.created_at <= completed,
            ).scalar()
            evidence = [events.scalar(), first_photo, *(task.completed_at for task in tasks)]
            started = min((date for date in evidence if date and date <= completed), default=None)
            recorded_period = started is not None
    latest_photo = photos[-1]["Url"] if photos else photo_url(project.photo)
    return {
        "tasks": tasks,
        "photos": photos,
        "hero_url": latest_photo,
        "done_count": sum(task.status == STATUS_FINISHED for task in tasks),
        "time_spent": _passport_duration((project.extra_spent_min or 0) + sum(task.spent_min or 0 for task in tasks)),
        "completed": iso_date(completed),
        "period_start": iso_date(started),
        "period_days": (completed.date() - started.date()).days if started else None,
        "recorded_period": recorded_period,
        "priority_key": _PASSPORT_PRIORITIES.get(project.priority),
        "status_key": f"status.{project.status}" if project.status in PROJECT_STATUSES else None,
        "duration": _passport_duration,
    }


@router.get("/print-card", response_class=HTMLResponse)
def print_card(request: Request, id: str = "", db: Session = Depends(get_db)):
    lang = get_lang()
    choices = live_projects(db).with_entities(Project.id, Project.name).filter(
        Project.status == STATUS_FINISHED,
    ).order_by(Project.completed_at.desc(), Project.id).all()
    selected_id = id or (choices[0].id if choices else "")
    project = live_project(db, selected_id) if selected_id else None
    if project and project.status != STATUS_FINISHED:
        choices.insert(0, project)
    context = {"lang": lang, "i18n": table_for(lang), "project": project, "choices": choices}
    if project:
        context.update(_passport_details(db, project))
    return templates.TemplateResponse(
        request=request, name="print_card.html", context=context,
        status_code=404 if id and not project else 200,
        headers={"Cache-Control": "no-store"},
    )

