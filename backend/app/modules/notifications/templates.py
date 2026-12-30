"""Notification texts in English, Amharic and Afaan Oromo.

Each kind has a title and a body per language. Bodies take ``{code}`` (the
order's short code) and, for refunds, ``{amount}`` (ETB, e.g. ``305.00``).
The payout texts are also sent as SMS; their ``{code}`` is the transfer's
reference, or the new payout account with its number masked.
Every kind must have every language: ``tests/modules/notifications`` checks it.
"""

from dataclasses import dataclass
from typing import Final

from app.modules.notifications.models import NotificationKind
from app.modules.users.models import Language

K = NotificationKind
EN, AM, OM = Language.EN, Language.AM, Language.OM


@dataclass(frozen=True)
class Text:
    title: str
    body: str


TEMPLATES: Final[dict[NotificationKind, dict[Language, Text]]] = {
    K.PAYMENT_CONFIRMED: {
        EN: Text("Payment confirmed", "We received your payment for order {code}."),
        AM: Text("ክፍያ ተረጋግጧል", "ለትዕዛዝ {code} ክፍያዎን ተቀብለናል።"),
        OM: Text("Kaffaltiin mirkanaa'eera", "Kaffaltii ajaja {code} keessanii argannee jirra."),
    },
    K.ORDER_ACCEPTED: {
        EN: Text("Order accepted", "The store accepted order {code}."),
        AM: Text("ትዕዛዝዎ ተቀባይነት አግኝቷል", "መደብሩ ትዕዛዝ {code}ን ተቀብሏል።"),
        OM: Text("Ajajni keessan fudhatameera", "Daldalaan ajaja {code} fudhateera."),
    },
    K.ORDER_REJECTED: {
        EN: Text(
            "Order rejected",
            "The store could not take order {code}. Your payment will be refunded.",
        ),
        AM: Text("ትዕዛዝዎ ውድቅ ተደርጓል", "መደብሩ ትዕዛዝ {code}ን መቀበል አልቻለም። ክፍያዎ ተመላሽ ይደረጋል።"),
        OM: Text(
            "Ajajni keessan didameera",
            "Daldalaan ajaja {code} fudhachuu hin dandeenye. Kaffaltiin keessan ni deebi'a.",
        ),
    },
    K.COURIER_ASSIGNED: {
        EN: Text("Courier assigned", "A courier will deliver order {code}."),
        AM: Text("አድራሽ ተመድቧል", "ትዕዛዝ {code}ን አድራሽ ያደርስልዎታል።"),
        OM: Text("Geejjibaan ramadameera", "Geejjibaan ajaja {code} isiniif fida."),
    },
    K.ORDER_PICKED_UP: {
        EN: Text("On the way", "Your courier picked up order {code} and is on the way."),
        AM: Text("በመንገድ ላይ ነው", "አድራሹ ትዕዛዝ {code}ን ወስዶ በመንገድ ላይ ነው።"),
        OM: Text("Karaa irra jira", "Geejjibaan ajaja {code} fudhatee karaa irra jira."),
    },
    K.ORDER_DELIVERED: {
        EN: Text("Order delivered", "Order {code} was delivered. Enjoy!"),
        AM: Text("ትዕዛዝዎ ደርሷል", "ትዕዛዝ {code} ደርሷል። መልካም ጊዜ!"),
        OM: Text("Ajajni keessan gaheera", "Ajajni {code} isin gaheera. Nagaan itti fayyadamaa!"),
    },
    K.REFUND: {
        EN: Text("Refund on its way", "We are refunding ETB {amount} for order {code}."),
        AM: Text("ገንዘብዎ ተመላሽ እየተደረገ ነው", "ለትዕዛዝ {code} {amount} ብር ተመላሽ እያደረግን ነው።"),
        OM: Text(
            "Maallaqni keessan deebi'aa jira", "Ajaja {code}f qarshii {amount} deebisaa jirra."
        ),
    },
    K.NEW_ORDER: {
        EN: Text("New order", "Order {code} is waiting for you to accept it."),
        AM: Text("አዲስ ትዕዛዝ", "ትዕዛዝ {code} እንዲቀበሉት እየጠበቀ ነው።"),
        OM: Text("Ajaja haaraa", "Ajajni {code} akka fudhattan isin eegaa jira."),
    },
    K.NEW_OFFER: {
        EN: Text("New delivery offer", "Order {code}: accept it before the offer expires."),
        AM: Text("አዲስ የማድረስ ጥያቄ", "ትዕዛዝ {code}: ጊዜው ሳያልፍ ይቀበሉ።"),
        OM: Text("Carraa geejjibaa haaraa", "Ajaja {code}: yeroon osoo hin darbin fudhadhaa."),
    },
    # Parcels. The Amharic and Afaan Oromo wording needs a native-speaker review.
    K.PARCEL_COURIER_ASSIGNED: {
        EN: Text("Courier on the way", "A courier is coming to pick up parcel {code}."),
        AM: Text("አድራሽ እየመጣ ነው", "አድራሹ እሽግ {code}ን ለመውሰድ እየመጣ ነው።"),
        OM: Text("Geejjibaan dhufaa jira", "Geejjibaan paarsala {code} fudhachuuf dhufaa jira."),
    },
    K.PARCEL_PICKED_UP: {
        EN: Text("Parcel picked up", "Parcel {code} is on its way to the recipient."),
        AM: Text("እሽጉ ተወስዷል", "እሽግ {code} ወደ ተቀባዩ በመንገድ ላይ ነው።"),
        OM: Text("Paarsalli fudhatameera", "Paarsalli {code} gara fudhataatti karaa irra jira."),
    },
    K.PARCEL_DELIVERED: {
        EN: Text("Parcel delivered", "Parcel {code} was delivered."),
        AM: Text("እሽጉ ደርሷል", "እሽግ {code} ደርሷል።"),
        OM: Text("Paarsalli gaheera", "Paarsalli {code} gaheera."),
    },
    K.PARCEL_REFUSED: {
        EN: Text(
            "Parcel not picked up",
            "The courier could not take parcel {code}. We are refunding you minus the fee.",
        ),
        AM: Text("እሽጉ አልተወሰደም", "አድራሹ እሽግ {code}ን መውሰድ አልቻለም። ክፍያው ተቀንሶ ገንዘብዎ ይመለሳል።"),
        OM: Text(
            "Paarsalli hin fudhatamne",
            "Geejjibaan paarsala {code} fudhachuu hin dandeenye. Kaffaltiin ni deebi'a.",
        ),
    },
    K.PARCEL_RETURNING: {
        EN: Text(
            "Parcel coming back",
            "Parcel {code} is coming back to you. Your return code is in the app and by SMS.",
        ),
        AM: Text(
            "እሽጉ እየተመለሰ ነው",
            "እሽግ {code} ወደ እርስዎ እየተመለሰ ነው። የመመለሻ ኮድዎ በመተግበሪያው እና በኤስኤምኤስ ነው።",
        ),
        OM: Text(
            "Paarsalli deebi'aa jira",
            "Paarsalli {code} gara keessanitti deebi'aa jira. Koodiin appii fi SMS keessa jira.",
        ),
    },
    K.PARCEL_RETURNED: {
        EN: Text("Parcel returned", "Parcel {code} was returned to you."),
        AM: Text("እሽጉ ተመልሷል", "እሽግ {code} ተመልሶልዎታል።"),
        OM: Text("Paarsalli deebi'eera", "Paarsalli {code} isiniif deebi'eera."),
    },
    K.PARCEL_REFUND: {
        EN: Text("Refund on its way", "We are refunding ETB {amount} for parcel {code}."),
        AM: Text("ገንዘብዎ ተመላሽ እየተደረገ ነው", "ለእሽግ {code} {amount} ብር ተመላሽ እያደረግን ነው።"),
        OM: Text(
            "Maallaqni keessan deebi'aa jira", "Paarsala {code}f qarshii {amount} deebisaa jirra."
        ),
    },
    K.PARCEL_NEW_OFFER: {
        EN: Text("New parcel offer", "Parcel {code}: accept it before the offer expires."),
        AM: Text("አዲስ የእሽግ ጥያቄ", "እሽግ {code}: ጊዜው ሳያልፍ ይቀበሉ።"),
        OM: Text("Carraa paarsalaa haaraa", "Paarsala {code}: yeroon osoo hin darbin fudhadhaa."),
    },
    K.JOB_REASSIGNED: {
        EN: Text("Delivery reassigned", "{code} was given to another courier. Do not go there."),
        AM: Text("ማድረሱ ለሌላ ተሰጥቷል", "{code} ለሌላ አድራሽ ተሰጥቷል። ወደዚያ አይሂዱ።"),
        OM: Text(
            "Geejjibni jijjiirameera", "{code} geejjibaa biraatiif kennameera. Achi hin deemina."
        ),
    },
    # Payouts, push and SMS. The Amharic and Afaan Oromo wording needs a native-speaker review.
    K.PAYOUT_PAID: {
        EN: Text("Payout sent", "AdamaGo sent you ETB {amount}. Reference: {code}."),
        AM: Text("ክፍያ ተልኳል", "አዳማጎ {amount} ብር ልኮልዎታል። ማጣቀሻ: {code}"),
        OM: Text("Kaffaltiin ergameera", "AdamaGo qarshii {amount} isiniif erge. Wabii: {code}."),
    },
    K.PAYOUT_FAILED: {
        EN: Text(
            "Payout failed",
            "AdamaGo could not send you ETB {amount}. The money is back in your balance. "
            "Check your payout account.",
        ),
        AM: Text(
            "ክፍያው አልተላከም",
            "አዳማጎ {amount} ብር መላክ አልቻለም። ገንዘቡ ወደ ሂሳብዎ ተመልሷል። የክፍያ መቀበያዎን ያረጋግጡ።",
        ),
        OM: Text(
            "Kaffaltiin hin milkoofne",
            "AdamaGo qarshii {amount} erguu hin dandeenye. Maallaqni herrega keessanitti "
            "deebi'eera. Herrega kaffaltii keessan mirkaneessaa.",
        ),
    },
    K.PAYOUT_ACCOUNT_NEEDED: {
        EN: Text(
            "Add your payout account",
            "Your weekly AdamaGo payout is waiting. Add or correct your payout account in the app.",
        ),
        AM: Text(
            "የክፍያ መቀበያ ያስገቡ",
            "ሳምንታዊ የአዳማጎ ክፍያዎ እየጠበቀ ነው። በመተግበሪያው የክፍያ መቀበያዎን ያስገቡ ወይም ያስተካክሉ።",
        ),
        OM: Text(
            "Herrega kaffaltii galchaa",
            "Kaffaltiin AdamaGo torbanii isin eegaa jira. Appii keessatti herrega kaffaltii "
            "galchaa yookaan sirreessaa.",
        ),
    },
    K.PAYOUT_ACCOUNT_CHANGED: {
        EN: Text(
            "Payout account changed",
            "Your AdamaGo payout account is now {code}. Withdrawals are paused for 24 hours. "
            "Not you? Contact support now.",
        ),
        AM: Text(
            "የክፍያ መቀበያዎ ተቀይሯል",
            "የአዳማጎ ክፍያ መቀበያዎ አሁን {code} ነው። ገንዘብ ማውጣት ለ24 ሰዓት ቆሟል። እርስዎ ካልሆኑ ወዲያውኑ ያሳውቁን።",
        ),
        OM: Text(
            "Herregni kaffaltii jijjiirameera",
            "Herregni kaffaltii AdamaGo keessan amma {code} dha. Maallaqa baasuun sa'aatii 24f "
            "dhaabbateera. Isin miti yoo ta'e amma nu qunnamaa.",
        ),
    },
}


def format_etb(santim: int) -> str:
    """``30500`` -> ``"305.00"``. Integer arithmetic only."""
    birr, cents = divmod(santim, 100)
    return f"{birr:,}.{cents:02d}"


def render(
    kind: NotificationKind, language: Language, *, code: str, amount_santim: int = 0
) -> Text:
    """The text for ``kind`` in ``language`` (English if that language had no entry)."""
    by_language = TEMPLATES[kind]
    text = by_language.get(language) or by_language[EN]
    values = {"code": code, "amount": format_etb(amount_santim)}
    return Text(title=text.title.format(**values), body=text.body.format(**values))
