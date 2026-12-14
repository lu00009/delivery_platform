"""The OTP SMS text, in the recipient's language.

The language is the registered user's ``preferred_language``; for a phone
without an account (or an anonymous request) the request's
``Accept-Language`` (``am``, ``om`` or ``en``, by q-value); else English.

The code comes first, so it shows in the notification preview. Each text fits
one SMS segment: GSM-7 texts (English, Afaan Oromo) at most 160 characters,
Unicode texts (Amharic, Ethiopic script) at most 70.

The translations should be reviewed by native speakers before launch.
"""

from typing import Final

from app.modules.users.models import Language

TEMPLATES: Final[dict[Language, str]] = {
    Language.EN: "{code} is your verification code. It expires in {minutes} minutes.",
    Language.AM: "{code} የማረጋገጫ ኮድዎ ነው። በ{minutes} ደቂቃ ውስጥ ያበቃል።",
    Language.OM: "{code} koodii mirkaneessaa keessani. Daqiiqaa {minutes} keessatti ni dhumata.",
}
GSM7_SEGMENT: Final = 160
UNICODE_SEGMENT: Final = 70


def otp_text(language: Language, *, code: str, minutes: int) -> str:
    return TEMPLATES[language].format(code=code, minutes=minutes)


def from_accept_language(header: str | None) -> Language | None:
    """The supported language the client prefers most (``am-ET`` counts as ``am``), if any."""
    if not header:
        return None
    best: tuple[float, int, Language] | None = None
    for position, part in enumerate(header.split(",")[:20]):
        tag, _, params = part.strip().partition(";")
        primary = tag.strip().split("-")[0].lower()
        try:
            language = Language(primary)
        except ValueError:
            continue
        quality = 1.0
        for param in params.split(";"):
            name, _, value = param.strip().partition("=")
            if name.strip().lower() == "q":
                try:
                    quality = float(value)
                except ValueError:
                    quality = 0.0
        if quality <= 0:
            continue
        candidate = (quality, -position, language)
        if best is None or candidate[:2] > best[:2]:
            best = candidate
    return best[2] if best else None
