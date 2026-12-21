"""What each parcel event sends: pushes (``notifications``) and SMS (here).

The outbox relay calls ``enqueue_for_event`` for every parcel event: the push
task is queued when ``notifications.rules.plan`` finds someone to notify, the
SMS task when ``sms_plan`` does. The SMS task (``send_sms_for_event``):

- status -> ``picked_up``: the recipient gets the delivery code and the
  tracking link;
- status -> ``at_dropoff``: the recipient hears the courier is arriving;
- status -> ``returning``: the sender gets the new (return) code.

A recipient who is a user gets the SMS in their language; anyone else gets
Amharic and English. Each event's SMS is sent at most once (a Redis key
claimed before sending): a lost SMS is better than a doubled one, since the
codes are also in the apps. Codes are derived when sending (``codes``), never
stored in the event.
"""

import asyncio
import uuid
from collections.abc import Mapping
from enum import StrEnum
from typing import Any, Final

import structlog
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.phone import mask_phone
from app.core.sms import SmsAdapter
from app.modules.notifications import enqueue as push_enqueue
from app.modules.parcels import codes, event_types, repository
from app.modules.parcels.codes import CodeKind
from app.modules.parcels.models import ParcelStatus
from app.modules.users import repository as users_repository
from app.modules.users.models import Language

logger = structlog.get_logger(__name__)

SEND_SMS_TASK: Final = "parcels.send_sms_for_event"
SMS_ONCE_TTL_SECONDS: Final = 7 * 24 * 60 * 60


class SmsKind(StrEnum):
    RECIPIENT_PICKED_UP = "recipient_picked_up"
    RECIPIENT_ARRIVING = "recipient_arriving"
    SENDER_RETURN_CODE = "sender_return_code"


_ON_STATUS: Final = {
    ParcelStatus.PICKED_UP: SmsKind.RECIPIENT_PICKED_UP,
    ParcelStatus.AT_DROPOFF: SmsKind.RECIPIENT_ARRIVING,
    ParcelStatus.RETURNING: SmsKind.SENDER_RETURN_CODE,
}

# {code}: the parcel's delivery (or return) code; {ref}: its short code; {link}: tracking.
# The Amharic and Afaan Oromo wording needs a native-speaker review.
TEXTS: Final[dict[SmsKind, dict[Language, str]]] = {
    SmsKind.RECIPIENT_PICKED_UP: {
        Language.EN: "Code {code}: a parcel ({ref}) is on its way to you. Track: {link}",
        Language.AM: "ኮድ {code}: እሽግ ({ref}) ወደ እርስዎ እየመጣ ነው። {link}",
        Language.OM: "Koodii {code}: paarsalli ({ref}) gara keessanitti dhufaa jira. {link}",
    },
    SmsKind.RECIPIENT_ARRIVING: {
        Language.EN: "Your parcel {ref} is arriving: the courier is at the drop-off.",
        Language.AM: "እሽግዎ {ref} ደርሷል፤ አድራሹ እዚያ ነው።",
        Language.OM: "Paarsalli keessan {ref} gaheera: geejjibaan achi jira.",
    },
    SmsKind.SENDER_RETURN_CODE: {
        Language.EN: "Code {code}: parcel {ref} is coming back to you. Give the courier this code.",
        Language.AM: "ኮድ {code}: እሽግ {ref} ወደ እርስዎ እየተመለሰ ነው። ኮዱን ለአድራሹ ይስጡ።",
        Language.OM: "Koodii {code}: paarsalli {ref} isinitti deebi'aa jira. Koodii kenni.",
    },
}


def sms_plan(payload: Mapping[str, Any]) -> SmsKind | None:
    if payload.get("event_type") != event_types.STATUS_CHANGED:
        return None
    try:
        return _ON_STATUS.get(ParcelStatus(str(payload.get("to_status"))))
    except ValueError:
        return None


def _send_task(payload: dict[str, Any]) -> None:
    # Imported here: only this path needs the Celery app.
    from app.worker import celery_app

    celery_app.send_task(SEND_SMS_TASK, args=[payload], retry=False)


async def enqueue_for_event(payload: Mapping[str, Any]) -> None:
    """Queue the event's push and SMS tasks. Raises if the broker refuses (the relay retries)."""
    await push_enqueue.enqueue_for_event(payload)
    if sms_plan(payload) is not None:
        await asyncio.to_thread(_send_task, dict(payload))


def render(kind: SmsKind, language: Language | None, **values: str) -> str:
    """The text in ``language``; with no language (not a user), Amharic then English."""
    texts = TEXTS[kind]
    if language is None:
        return texts[Language.AM].format(**values) + "\n" + texts[Language.EN].format(**values)
    return (texts.get(language) or texts[Language.EN]).format(**values)


async def send_sms_for_event(
    session: AsyncSession,
    redis: Redis,
    sms: SmsAdapter,
    settings: Settings,
    payload: Mapping[str, Any],
) -> bool:
    """Send the event's SMS, at most once per event. True if one was sent now."""
    kind = sms_plan(payload)
    if kind is None:
        return False
    parcel = await repository.get(session, uuid.UUID(str(payload["parcel_id"])))
    if parcel is None:
        return False
    if kind == SmsKind.SENDER_RETURN_CODE:
        user = await users_repository.get_by_id(session, parcel.sender_user_id)
        phone = user.phone if user is not None else None
        language: Language | None = user.preferred_language if user is not None else Language.EN
    else:
        phone = parcel.recipient_phone
        recipient = (
            await users_repository.get_by_id(session, parcel.recipient_user_id)
            if parcel.recipient_user_id is not None
            else None
        )
        language = recipient.preferred_language if recipient is not None else None
    if phone is None:
        return False
    values = {
        "ref": parcel.short_code,
        "code": codes.current(parcel, CodeKind.DELIVERY) or "",
        "link": f"{settings.parcel_tracking_url_base.rstrip('/')}/{parcel.tracking_token or ''}",
    }
    text = render(kind, language, **values)
    if not await redis.set(
        f"parcels:sms:{payload['event_id']}", "1", nx=True, ex=SMS_ONCE_TTL_SECONDS
    ):
        return False  # sent (or being sent) by an earlier run
    await sms.send_sms(phone, text)
    logger.info("parcel.sms_sent", kind=kind.value, phone=mask_phone(phone))
    return True
