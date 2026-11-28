"""Settings: the config form, vacation and the notification buttons."""
import re

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from hub.core import activity, setup, vacation
from hub.core.appconfig import edit_config, load_config
from hub.core.constants import DATE_FORMATS, DAY_KEYS
from hub.core.i18n import normalize_lang, tr
from hub.jobs.scheduler import spawn_script
from hub.web.deps import get_db
from hub.web.responses import fail
from hub.web.schemas import ConfigUpdate, SetupBody, VacationRequest
from hub.web.validation import parse_token_field

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

router = APIRouter()


def announce_dev_mode(on: bool) -> None:
    """One message to the linked chat when DEV MODE is switched: while it is on, automatic notifications are
    silent, and without this note nothing in the chat would say why the digests stopped."""
    from hub.jobs import notify            # here, not at the top: the web app must start without the bot token
    chat_id = load_config().get("TG_CHAT_ID")
    if not notify.BOT_TOKEN or not chat_id:
        return
    text = f"🛠 <b>{tr('notify.dev_on_title')}</b>\n{tr('notify.dev_on_text')}" if on else f"✅ {tr('notify.dev_off')}"
    notify.send_tg_message(chat_id, text, kind="bot")


@router.post("/api/config")
def update_config_route(data: ConfigUpdate, background: BackgroundTasks):
    for key, day in (data.notify_days or {}).items():
        if key not in DAY_KEYS:
            return fail(tr("err.unknown_day", key=key))
        if not TIME_RE.match(day.time or ""):
            return fail(tr("err.bad_time_day", day=tr(f"day.{key}")))
    if data.language is not None and normalize_lang(data.language) is None:
        return fail(tr("err.unknown_language"))
    if data.tg_cleanup is not None and data.tg_cleanup not in ("keep_46h", "latest_only", "off"):
        return fail(tr("err.bad_value"))
    if data.date_format is not None and data.date_format not in DATE_FORMATS:
        return fail(tr("err.bad_date_format"))
    project_cost = None
    if data.dev_mode and data.project_cost is not None:
        project_cost, err = parse_token_field(data.project_cost)
        if err:
            return fail(err)

    with edit_config() as cfg:
        dev_before = bool(cfg.get("DEV_MODE"))
        days = dict(cfg["SCHEDULE"]["notify_days"])
        for key, day in (data.notify_days or {}).items():
            days[key] = {"enabled": day.enabled, "time": day.time}
        cfg["DEV_MODE"] = data.dev_mode
        if project_cost is not None:
            cfg["PROJECT_COST"] = project_cost
        cfg["DELETE_KEEPS_BALANCE"] = data.delete_keeps_balance
        if data.tg_cleanup is not None:
            cfg["TG_CLEANUP"] = data.tg_cleanup
        if data.calendar_export is not None:
            cfg["CALENDAR_EXPORT"] = data.calendar_export
        if data.language is not None:
            cfg["LANGUAGE"] = normalize_lang(data.language)
        if data.date_format is not None:
            cfg["DATE_FORMAT"] = data.date_format
        if data.ask_spent_time is not None:
            cfg["ASK_SPENT_TIME"] = data.ask_spent_time
        old_notify = cfg.get("NOTIFY") or {}
        cfg["NOTIFY"] = {
            "allow_postpone": data.allow_postpone,
            "stagnation_alert": data.stagnation_alert,
            "stagnation_days": min(90, max(1, data.stagnation_days)),
            "friday_digest": data.friday_digest,
            "weekly_done": old_notify.get("weekly_done", True) if data.weekly_done is None else data.weekly_done,
            "weekly_ahead": old_notify.get("weekly_ahead", True) if data.weekly_ahead is None else data.weekly_ahead,
            "monthly_report": data.monthly_report
        }
        cfg["SCHEDULE"] = {
            "notify_enabled": data.notify_enabled,
            "notify_days": days,
        }
    if bool(data.dev_mode) != dev_before:
        background.add_task(announce_dev_mode, bool(data.dev_mode))      # after the answer: Telegram may be slow
    return {"status": "ok"}


@router.post("/api/setup")
def first_run_setup(data: SetupBody, db: Session = Depends(get_db)):
    """The choice of a new installation: a starting token balance or DEV_MODE. Works once (see setup.py)."""
    tokens = 0
    if data.mode == setup.MODE_TOKENS:
        tokens, err = parse_token_field(data.tokens)
        if err:
            return fail(err)
    elif data.mode != setup.MODE_DEV:
        return fail(tr("err.bad_value"))
    if not setup.finish(db, data.mode, tokens):
        return fail(tr("setup.err_done"))
    return {"status": "ok"}


@router.post("/api/vacation")
def start_vacation(data: VacationRequest, db: Session = Depends(get_db)):
    with activity.quiet_deadlines():
        err, moved = vacation.start(db, data.days)
    if not err:
        activity.log_vacation(data.days, moved)
    if err == "bad_days":
        return fail(tr("err.vacation_days", n=vacation.MAX_DAYS))
    if err == "already":
        return fail(tr("err.vacation_active"))
    return {"status": "ok", "vacation": vacation.state(), **moved}


@router.post("/api/vacation/cancel")
def cancel_vacation():
    vacation.cancel()
    return {"status": "ok", "vacation": vacation.state()}

@router.post("/api/notify/test")
async def trigger_test_notify():
    spawn_script("hub.jobs.notify", ["--test"])
    return {"status": "ok"}

@router.post("/api/notify/now")
async def trigger_notify_now():
    """The regular digest right now, as the timer would send it (ignores DEV_MODE, vacation and the slot check)."""
    spawn_script("hub.jobs.notify", ["--now", "--source=manual"])
    return {"status": "ok"}
