"""Well-known places in Adama for development, inserted by ``seed-dev``.

Every one is flagged ``needs_verification`` ("to verify" in the admin site):
positions come from OpenStreetMap (© OpenStreetMap contributors, ODbL,
read December 2026) and many of the Amharic and Afaan Oromo names are our own
translations. A person who knows Adama must check them before real use.
"""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.addresses.repository import point
from app.modules.geo import repository
from app.modules.geo.models import Landmark, LandmarkCategory

_C = LandmarkCategory


@dataclass(frozen=True)
class SeedLandmark:
    category: LandmarkCategory
    latitude: float
    longitude: float
    name_en: str
    name_am: str
    name_om: str
    aliases: tuple[str, ...] = ()


LANDMARKS = (
    SeedLandmark(
        _C.UNIVERSITY,
        8.56346,
        39.28978,
        "Adama Science and Technology University",
        "አዳማ ሳይንስና ቴክኖሎጂ ዩኒቨርሲቲ",
        "Yuunivarsiitii Saayinsii fi Teeknooloojii Adaamaa",
        ("Adama University", "ASTU", "አዳማ ዩኒቨርሲቲ", "Yuunivarsiitii Adaamaa"),
    ),
    SeedLandmark(
        _C.UNIVERSITY,
        8.53944,
        39.26438,
        "Rift Valley University",
        "ሪፍት ቫሊ ዩኒቨርሲቲ",
        "Yuunivarsiitii Rifti Vaalii",
    ),
    SeedLandmark(
        _C.UNIVERSITY,
        8.53991,
        39.24965,
        "Unity University Adama Campus",
        "ዩኒቲ ዩኒቨርሲቲ አዳማ ካምፓስ",
        "Yuunivarsiitii Yuunitii Kaampaasii Adaamaa",
    ),
    SeedLandmark(
        _C.UNIVERSITY,
        8.54840,
        39.27773,
        "Harambe University",
        "ሐራምቤ ዩኒቨርሲቲ",
        "Yuunivarsiitii Haraambee",
    ),
    SeedLandmark(
        _C.SCHOOL,
        8.54016,
        39.21822,
        "Oromia Police College",
        "ኦሮሚያ ፖሊስ ኮሌጅ",
        "Kolleejjii Poolisii Oromiyaa",
    ),
    SeedLandmark(
        _C.SCHOOL,
        8.53773,
        39.26373,
        "Nafyad School",
        "ናፍያድ ትምህርት ቤት",
        "Mana Barumsaa Naafyaad",
    ),
    SeedLandmark(
        _C.SCHOOL,
        8.55746,
        39.26194,
        "Goro Secondary School",
        "ጎሮ 2ኛ ደረጃ ትምህርት ቤት",
        "Mana Barumsaa Sadarkaa 2ffaa Gooroo",
    ),
    SeedLandmark(
        _C.HOSPITAL,
        8.54218,
        39.27118,
        "Rift Valley Hospital",
        "ሪፍት ቫሊ ሆስፒታል",
        "Hospitaala Rifti Vaalii",
    ),
    SeedLandmark(
        _C.HOSPITAL,
        8.54349,
        39.26921,
        "Sister Aklisia Hospital",
        "ሲስተር አቅሊሲያ ሆስፒታል",
        "Hospitaala Sistar Aqliisiyaa",
    ),
    SeedLandmark(
        _C.HOSPITAL,
        8.55452,
        39.27298,
        "Medhen Beza Hospital",
        "መድህን ቤዛ ሆስፒታል",
        "Hospitaala Madhin Beezaa",
    ),
    SeedLandmark(
        _C.BUS_STATION,
        8.54196,
        39.26399,
        "Adama Bus Station",
        "አዳማ መናኸሪያ",
        "Buufata Konkolaataa Adaamaa",
        ("Menaheria", "Nazret Bus Station"),
    ),
    SeedLandmark(
        _C.BUS_STATION,
        8.52430,
        39.27855,
        "Asella Road Bus Station",
        "አሰላ መንገድ አውቶቡስ መናኸሪያ",
        "Buufata Konkolaataa Karaa Asallaa",
    ),
    SeedLandmark(
        _C.TRAIN_STATION,
        8.50565,
        39.26452,
        "Adama Railway Station",
        "አዳማ ባቡር ጣቢያ",
        "Buufata Baaburaa Adaamaa",
        ("Train station",),
    ),
    SeedLandmark(
        _C.MARKET,
        8.55290,
        39.26880,
        "Jekale Market",
        "ዠቃለ ገበያ",
        "Gabaa Jaqqaalee",
    ),
    SeedLandmark(
        _C.MARKET,
        8.54211,
        39.26884,
        "German City Mall",
        "ጀርመን ሲቲ ሞል",
        "Giddugala Gabaa Jarman",
    ),
    SeedLandmark(
        _C.MARKET,
        8.54428,
        39.26966,
        "Shoa Shopping Center",
        "ሸዋ የገበያ ማዕከል",
        "Giddugala Gabaa Shawaa",
    ),
    SeedLandmark(
        _C.GOVERNMENT_OFFICE,
        8.54620,
        39.27310,
        "Adama City Administration",
        "አዳማ ከተማ አስተዳደር",
        "Bulchiinsa Magaalaa Adaamaa",
        ("City hall", "Municipality", "ማዘጋጃ ቤት"),
    ),
    SeedLandmark(
        _C.GOVERNMENT_OFFICE,
        8.53216,
        39.24236,
        "Aba Geda Hall",
        "አባ ገዳ አዳራሽ",
        "Galma Abbaa Gadaa",
        ("Galma", "Abba Gada Hall"),
    ),
    SeedLandmark(
        _C.GOVERNMENT_OFFICE,
        8.51943,
        39.27501,
        "Adama Customs Office",
        "አዳማ ጉምሩክ ጽሕፈት ቤት",
        "Waajjira Gumurukaa Adaamaa",
        ("Bekelcha customs",),
    ),
    SeedLandmark(
        _C.OTHER,
        8.53926,
        39.27125,
        "Abebe Bikila Stadium",
        "አበበ ቢቂላ ስታዲየም",
        "Istaadiyeemii Abbabaa Biqilaa",
        ("Adama Stadium",),
    ),
    SeedLandmark(
        _C.OTHER,
        8.54039,
        39.26607,
        "Oliyad Cinema",
        "ኦልያድ ሲኒማ",
        "Siinimaa Oliyaad",
    ),
    SeedLandmark(
        _C.HOTEL,
        8.53917,
        39.26136,
        "Adama Ras Hotel",
        "አዳማ ራስ ሆቴል",
        "Hoteela Raas Adaamaa",
    ),
    SeedLandmark(
        _C.HOTEL,
        8.53774,
        39.25417,
        "Kuriftu Resort Adama",
        "ኩሪፍቱ ሪዞርት አዳማ",
        "Riizoortii Kuriiftuu Adaamaa",
    ),
    SeedLandmark(
        _C.HOTEL,
        8.53361,
        39.24608,
        "Haile Resort Adama",
        "ኃይሌ ሪዞርት አዳማ",
        "Riizoortii Haayilee Adaamaa",
    ),
    SeedLandmark(
        _C.HOTEL,
        8.53978,
        39.26055,
        "Adama German Hotel",
        "አዳማ ጀርመን ሆቴል",
        "Hoteela Jarman Adaamaa",
        ("German House",),
    ),
    SeedLandmark(
        _C.HOTEL,
        8.52165,
        39.27395,
        "Dire International Hotel",
        "ድሬ ኢንተርናሽናል ሆቴል",
        "Hoteela Idil-addunyaa Dirree",
    ),
    SeedLandmark(
        _C.PLACE_OF_WORSHIP,
        8.53872,
        39.26597,
        "St. Gabriel Church",
        "ቅዱስ ገብርኤል ቤተ ክርስቲያን",
        "Mana Kiristaanaa Qulqulluu Gabri'eel",
    ),
    SeedLandmark(
        _C.PLACE_OF_WORSHIP,
        8.55797,
        39.26348,
        "Selassie Church",
        "ሥላሴ ቤተ ክርስቲያን",
        "Mana Kiristaanaa Sillaasee",
    ),
    SeedLandmark(
        _C.PLACE_OF_WORSHIP,
        8.53059,
        39.26250,
        "Bilal Mosque",
        "ቢላል መስጂድ",
        "Masjiida Bilaal",
    ),
    SeedLandmark(
        _C.AREA,
        8.54228,
        39.26891,
        "Derartu Tulu Square",
        "ደራርቱ ቱሉ አደባባይ",
        "Addababayii Daraartuu Tulluu",
        ("Derartu Adebabay",),
    ),
    SeedLandmark(
        _C.AREA,
        8.54220,
        39.28218,
        "Boste",
        "ቦስቴ",
        "Boostee",
    ),
)


async def seed_landmarks(session: AsyncSession) -> int:
    """Insert ``LANDMARKS`` unless there is any landmark already; the number inserted."""
    if await repository.any_landmark(session):
        return 0
    for spec in LANDMARKS:
        await repository.save(
            session,
            Landmark(
                name_en=spec.name_en,
                name_am=spec.name_am,
                name_om=spec.name_om,
                aliases=list(spec.aliases),
                category=spec.category,
                location=point(spec.latitude, spec.longitude),
                needs_verification=True,
            ),
        )
    return len(LANDMARKS)
