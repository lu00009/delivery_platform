"""Development data: ``python -m app.cli seed-dev`` (refused unless ENV=dev).

Creates, in one transaction:

- platform categories for food, groceries and pharmacies;
- three approved merchants in Adama (one per category), each with an owner,
  opening hours, menu sections and 10 products (burgers with option groups);
- two approved couriers;
- one customer on the dev test phone (+251900000000, OTP 000000 in dev) with
  a default address;
- an active delivery zone covering central Adama, so checkout has a zone;
- about 30 landmarks for place search, all flagged "to verify".

Running it again changes nothing: it stops if the seed merchants exist, and
adds the landmarks only when there are none.
Users are matched by phone, so a phone already used by someone with another
role is an error rather than a silent role change.
"""

from dataclasses import dataclass, field
from datetime import date, time

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.seed_landmarks import seed_landmarks
from app.modules.addresses.models import Address, AddressLabel
from app.modules.addresses.repository import point
from app.modules.auth.service import DEV_TEST_PHONE
from app.modules.catalog.icons import IconKey
from app.modules.catalog.models import (
    MenuSection,
    PlatformCategory,
    Product,
    ProductOption,
    ProductOptionGroup,
)
from app.modules.couriers.models import Courier, CourierStatus, VehicleType
from app.modules.merchants.models import (
    Merchant,
    MerchantCategory,
    MerchantHours,
    MerchantStaff,
    MerchantStaffRole,
    MerchantStatus,
)
from app.modules.payouts.models import PayoutAccount, PayoutMethod, PayoutPartyType
from app.modules.users.models import User, UserRole
from app.modules.zones.models import DeliveryZone
from app.modules.zones.repository import polygon_element, polygon_wkt

ETB = 100  # santim

FOOD, GROCERY, PHARMACY = (
    MerchantCategory.FOOD,
    MerchantCategory.GROCERY_SHOP,
    MerchantCategory.PHARMACY,
)

# slug -> (merchant category, English, Amharic, Afaan Oromo)
CATEGORIES: dict[str, tuple[MerchantCategory, str, str, str]] = {
    "burgers": (FOOD, "Burgers", "በርገር", "Baargarii"),
    "pizza": (FOOD, "Pizza", "ፒዛ", "Piizaa"),
    "ethiopian-dishes": (FOOD, "Ethiopian dishes", "የኢትዮጵያ ምግቦች", "Nyaata Itoophiyaa"),
    "drinks": (FOOD, "Drinks", "መጠጦች", "Dhugaatii"),
    "fruits-vegetables": (
        GROCERY,
        "Fruits & vegetables",
        "ፍራፍሬና አትክልት",
        "Muduraalee fi kuduraalee",
    ),
    "dairy-eggs": (GROCERY, "Dairy & eggs", "የወተት ተዋጽኦና እንቁላል", "Aannan fi hanqaaquu"),
    "bakery": (GROCERY, "Bakery", "ዳቦ ቤት", "Buddeena"),
    "household": (GROCERY, "Household", "የቤት ውስጥ ዕቃዎች", "Meeshaalee manaa"),
    "pain-relief": (PHARMACY, "Pain relief", "የህመም ማስታገሻ", "Qoricha dhukkubbii"),
    "vitamins": (PHARMACY, "Vitamins", "ቫይታሚኖች", "Vaayitaaminii"),
    "personal-care": (PHARMACY, "Personal care", "የግል ንጽህና", "Qulqullina dhuunfaa"),
    "prescription-medicines": (
        PHARMACY,
        "Prescription medicines",
        "በሐኪም ትዕዛዝ የሚሰጡ መድኃኒቶች",
        "Qorichoota ajaja ogeessaa",
    ),
}

CATEGORY_ICONS = {
    "burgers": IconKey.BURGER,
    "pizza": IconKey.PIZZA,
    "ethiopian-dishes": IconKey.INJERA_COMBO,
    "drinks": IconKey.SOFT_DRINK,
    "fruits-vegetables": IconKey.FRUITS,
    "dairy-eggs": IconKey.DAIRY,
    "bakery": IconKey.BAKERY_BREAD,
    "household": IconKey.CLEANING,
    "pain-relief": IconKey.MEDICINE_OTC,
    "vitamins": IconKey.VITAMINS,
    "personal-care": IconKey.PERSONAL_CARE,
    "prescription-medicines": IconKey.MEDICINE_OTC,
}


@dataclass(frozen=True)
class SeedOption:
    name: str
    price_delta_santim: int = 0


@dataclass(frozen=True)
class SeedGroup:
    name: str
    min_select: int
    max_select: int
    options: tuple[SeedOption, ...]


@dataclass(frozen=True)
class SeedProduct:
    section: str
    category: str
    name: str
    price_santim: int
    description: str | None = None
    stock_qty: int | None = None
    requires_prescription: bool = False
    groups: tuple[SeedGroup, ...] = ()


@dataclass(frozen=True)
class SeedMerchant:
    slug: str
    name: str
    category: MerchantCategory
    owner_phone: str
    owner_name: str
    phone: str
    latitude: float
    longitude: float
    address_text: str
    description: str
    # (opens_at, closes_at) for Monday..Sunday; None is a closed day.
    hours: tuple[tuple[time, time] | None, ...]
    sections: tuple[str, ...]
    products: tuple[SeedProduct, ...] = field(default=())


BURGER_GROUPS = (
    SeedGroup("Size", 1, 1, (SeedOption("Regular"), SeedOption("Large", 60 * ETB))),
    SeedGroup(
        "Extras",
        0,
        3,
        (
            SeedOption("Extra cheese", 25 * ETB),
            SeedOption("Fried egg", 20 * ETB),
            SeedOption("Extra patty", 90 * ETB),
        ),
    ),
)

DAILY_8_TO_22 = tuple((time(8), time(22)) for _ in range(7))

MERCHANTS: tuple[SeedMerchant, ...] = (
    SeedMerchant(
        slug="adama-burger-house",
        name="Adama Burger House",
        category=FOOD,
        owner_phone="+251900000101",
        owner_name="Dev Owner Burger House",
        phone="+251900000111",
        # Near Adama Stadium.
        latitude=8.5414,
        longitude=39.2689,
        address_text="Kebele 04, near Adama Stadium, Adama",
        description="Burgers, pizza and fresh juice.",
        hours=DAILY_8_TO_22,
        sections=("Burgers", "Pizza", "Sides", "Drinks"),
        products=(
            SeedProduct(
                "Burgers", "burgers", "Classic Beef Burger", 280 * ETB, groups=BURGER_GROUPS
            ),
            SeedProduct("Burgers", "burgers", "Cheese Burger", 320 * ETB, groups=BURGER_GROUPS),
            SeedProduct("Burgers", "burgers", "Chicken Burger", 300 * ETB, groups=BURGER_GROUPS),
            SeedProduct("Burgers", "burgers", "Double Beef Burger", 450 * ETB),
            SeedProduct("Burgers", "burgers", "Veggie Burger", 250 * ETB),
            SeedProduct("Pizza", "pizza", "Margherita Pizza", 380 * ETB),
            SeedProduct("Pizza", "pizza", "Special Pizza", 480 * ETB),
            SeedProduct("Sides", "burgers", "French Fries", 120 * ETB),
            SeedProduct("Drinks", "drinks", "Fresh Mango Juice", 90 * ETB),
            SeedProduct("Drinks", "drinks", "Spris Juice", 100 * ETB, "Avocado, mango, papaya."),
        ),
    ),
    SeedMerchant(
        slug="nafyad-grocery",
        name="Nafyad Grocery",
        category=GROCERY,
        owner_phone="+251900000102",
        owner_name="Dev Owner Nafyad Grocery",
        phone="+251900000112",
        latitude=8.5466,
        longitude=39.2683,
        address_text="Bole road, near Franko, Adama",
        description="Fresh produce, dairy and household goods.",
        # Closed on Sundays.
        hours=(*((time(7), time(21)) for _ in range(6)), None),
        sections=("Fruits & vegetables", "Dairy & eggs", "Bakery", "Household"),
        products=(
            SeedProduct(
                "Fruits & vegetables", "fruits-vegetables", "Bananas 1 kg", 60 * ETB, stock_qty=40
            ),
            SeedProduct(
                "Fruits & vegetables", "fruits-vegetables", "Tomatoes 1 kg", 45 * ETB, stock_qty=50
            ),
            SeedProduct(
                "Fruits & vegetables",
                "fruits-vegetables",
                "Red onions 1 kg",
                55 * ETB,
                stock_qty=60,
            ),
            SeedProduct(
                "Fruits & vegetables", "fruits-vegetables", "Avocados 1 kg", 80 * ETB, stock_qty=25
            ),
            SeedProduct("Dairy & eggs", "dairy-eggs", "Fresh milk 1 L", 75 * ETB, stock_qty=30),
            SeedProduct("Dairy & eggs", "dairy-eggs", "Eggs, 12 pack", 190 * ETB, stock_qty=20),
            SeedProduct("Dairy & eggs", "dairy-eggs", "Yoghurt 500 g", 95 * ETB, stock_qty=15),
            SeedProduct("Bakery", "bakery", "White bread loaf", 50 * ETB, stock_qty=30),
            SeedProduct("Household", "household", "Laundry soap 1 kg", 160 * ETB),
            SeedProduct("Household", "household", "Toilet paper, 4 rolls", 120 * ETB),
        ),
    ),
    SeedMerchant(
        slug="medhin-pharmacy",
        name="Medhin Pharmacy",
        category=PHARMACY,
        owner_phone="+251900000103",
        owner_name="Dev Owner Medhin Pharmacy",
        phone="+251900000113",
        latitude=8.5362,
        longitude=39.2648,
        address_text="Near Adama Hospital Medical College, Adama",
        description="Medicines, vitamins and personal care.",
        # Open late: 08:00 to 02:00 the next morning.
        hours=tuple((time(8), time(2)) for _ in range(7)),
        sections=("Pain relief", "Vitamins", "Personal care", "Prescription medicines"),
        products=(
            SeedProduct("Pain relief", "pain-relief", "Paracetamol 500 mg, 10 tablets", 30 * ETB),
            SeedProduct("Pain relief", "pain-relief", "Ibuprofen 400 mg, 10 tablets", 45 * ETB),
            SeedProduct("Vitamins", "vitamins", "Vitamin C 1000 mg, 20 tablets", 220 * ETB),
            SeedProduct("Vitamins", "vitamins", "Multivitamin, 30 tablets", 350 * ETB),
            SeedProduct(
                "Personal care", "personal-care", "Oral rehydration salts, 5 sachets", 40 * ETB
            ),
            SeedProduct("Personal care", "personal-care", "Hand sanitizer 250 ml", 110 * ETB),
            SeedProduct("Personal care", "personal-care", "Adhesive bandages, 20 pack", 60 * ETB),
            SeedProduct("Personal care", "personal-care", "Toothpaste 100 ml", 85 * ETB),
            SeedProduct(
                "Prescription medicines",
                "prescription-medicines",
                "Amoxicillin 500 mg, 21 capsules",
                150 * ETB,
                requires_prescription=True,
            ),
            SeedProduct(
                "Prescription medicines",
                "prescription-medicines",
                "Metformin 500 mg, 30 tablets",
                130 * ETB,
                requires_prescription=True,
            ),
        ),
    ),
)

# (phone, full name, vehicle, plate, latitude, longitude)
COURIERS = (
    ("+251900000201", "Dev Courier Abebe", VehicleType.MOTORBIKE, "OR 3-A12345", 8.5400, 39.2700),
    ("+251900000202", "Dev Courier Chaltu", VehicleType.BICYCLE, None, 8.5450, 39.2660),
)
CUSTOMER_NAME = "Dev Customer"


class SeedError(Exception):
    pass


@dataclass
class SeedResult:
    created: bool
    merchants: int = 0
    products: int = 0
    couriers: int = 0
    customers: int = 0
    zones: int = 0
    # Seeded on their own, so also when ``created`` is False.
    landmarks: int = 0


async def _user(session: AsyncSession, phone: str, role: UserRole, full_name: str) -> User:
    user = await session.scalar(select(User).where(User.phone == phone))
    if user is None:
        user = User(phone=phone, role=role, full_name=full_name)
        session.add(user)
        await session.flush()
    elif user.role is not role:
        raise SeedError(f"{phone} already belongs to a {user.role.value}, not a {role.value}.")
    return user


async def _categories(session: AsyncSession) -> dict[str, PlatformCategory]:
    existing = {c.slug: c for c in await session.scalars(select(PlatformCategory))}
    for order, (slug, (merchant_category, en, am, om)) in enumerate(CATEGORIES.items()):
        if slug not in existing:
            existing[slug] = PlatformCategory(
                slug=slug,
                merchant_category=merchant_category,
                name_en=en,
                name_am=am,
                name_om=om,
                sort_order=order,
                icon_key=CATEGORY_ICONS[slug],
            )
            session.add(existing[slug])
    await session.flush()
    return existing


async def _merchant(
    session: AsyncSession, spec: SeedMerchant, categories: dict[str, PlatformCategory]
) -> int:
    owner = await _user(session, spec.owner_phone, UserRole.MERCHANT_OWNER, spec.owner_name)
    merchant = Merchant(
        owner_user_id=owner.id,
        name=spec.name,
        slug=spec.slug,
        category=spec.category,
        description=spec.description,
        phone=spec.phone,
        location=point(spec.latitude, spec.longitude),
        address_text=spec.address_text,
        status=MerchantStatus.APPROVED,
        is_open=True,
    )
    session.add(merchant)
    await session.flush()
    session.add(
        MerchantStaff(merchant_id=merchant.id, user_id=owner.id, role=MerchantStaffRole.OWNER)
    )
    session.add(
        PayoutAccount(
            party_type=PayoutPartyType.MERCHANT,
            party_id=merchant.id,
            method=PayoutMethod.BANK_TRANSFER,
            account_holder_name=spec.name,
            bank_name="Commercial Bank of Ethiopia",
            account_number="1000" + spec.owner_phone[-9:],
        )
    )
    for weekday, hours in enumerate(spec.hours):
        session.add(
            MerchantHours(
                merchant_id=merchant.id,
                weekday=weekday,
                is_closed=hours is None,
                opens_at=hours[0] if hours else None,
                closes_at=hours[1] if hours else None,
            )
        )
    sections = {
        name: MenuSection(merchant_id=merchant.id, name=name, sort_order=order)
        for order, name in enumerate(spec.sections)
    }
    session.add_all(sections.values())
    await session.flush()

    for order, item in enumerate(spec.products):
        product = Product(
            merchant_id=merchant.id,
            section_id=sections[item.section].id,
            platform_category_id=categories[item.category].id,
            name=item.name,
            description=item.description,
            price_santim=item.price_santim,
            stock_qty=item.stock_qty,
            requires_prescription=item.requires_prescription,
            sort_order=order,
        )
        session.add(product)
        await session.flush()
        for group_order, group in enumerate(item.groups):
            row = ProductOptionGroup(
                product_id=product.id,
                name=group.name,
                min_select=group.min_select,
                max_select=group.max_select,
                required=group.min_select >= 1,
                sort_order=group_order,
            )
            session.add(row)
            await session.flush()
            session.add_all(
                ProductOption(
                    group_id=row.id,
                    name=option.name,
                    price_delta_santim=option.price_delta_santim,
                    sort_order=option_order,
                )
                for option_order, option in enumerate(group.options)
            )
    await session.flush()
    return len(spec.products)


async def _couriers(session: AsyncSession) -> int:
    for phone, name, vehicle, plate, latitude, longitude in COURIERS:
        user = await _user(session, phone, UserRole.COURIER, name)
        if await session.scalar(select(Courier.id).where(Courier.user_id == user.id)) is None:
            courier = Courier(
                user_id=user.id,
                full_name=name,
                national_id_number=f"DEV-{phone[-4:]}",
                vehicle_type=vehicle,
                plate_number=plate,
                # Insurance goes with the plate: motor vehicles only.
                insurance_policy_number=f"DEV-INS-{phone[-4:]}" if plate else None,
                insurance_expires_on=date(2099, 12, 31) if plate else None,
                status=CourierStatus.APPROVED,
                last_location=point(latitude, longitude),
            )
            session.add(courier)
            await session.flush()
            session.add(
                PayoutAccount(
                    party_type=PayoutPartyType.COURIER,
                    party_id=courier.id,
                    method=PayoutMethod.TELEBIRR,
                    account_holder_name=name,
                    telebirr_phone=phone,
                )
            )
    await session.flush()
    return len(COURIERS)


async def _customer(session: AsyncSession) -> None:
    customer = await _user(session, DEV_TEST_PHONE, UserRole.CUSTOMER, CUSTOMER_NAME)
    has_address = await session.scalar(select(Address.id).where(Address.user_id == customer.id))
    if has_address is None:
        session.add(
            Address(
                user_id=customer.id,
                label=AddressLabel.HOME,
                location=point(8.5430, 39.2715),
                address_text="Kebele 03, near Adama Ras Hotel, Adama",
                landmark="Blue gate opposite the pharmacy",
                is_default=True,
            )
        )
        await session.flush()


# Central Adama, (longitude, latitude); covers every seed merchant and the customer.
ADAMA_ZONE_NAME = "Adama"
ADAMA_ZONE_RING = [(39.20, 8.48), (39.34, 8.48), (39.34, 8.60), (39.20, 8.60), (39.20, 8.48)]


async def _zone(session: AsyncSession) -> int:
    if await session.scalar(select(DeliveryZone.id).where(DeliveryZone.name == ADAMA_ZONE_NAME)):
        return 0
    session.add(
        DeliveryZone(name=ADAMA_ZONE_NAME, polygon=polygon_element(polygon_wkt([ADAMA_ZONE_RING])))
    )
    await session.flush()
    return 1


async def seed_dev(session: AsyncSession) -> SeedResult:
    """Insert the development data in ``session`` (the caller commits)."""
    landmarks = await seed_landmarks(session)
    slugs = [m.slug for m in MERCHANTS]
    if await session.scalar(select(Merchant.id).where(Merchant.slug.in_(slugs))) is not None:
        return SeedResult(created=False, landmarks=landmarks)
    categories = await _categories(session)
    products = 0
    for spec in MERCHANTS:
        products += await _merchant(session, spec, categories)
    couriers = await _couriers(session)
    await _customer(session)
    zones = await _zone(session)
    return SeedResult(
        created=True,
        merchants=len(MERCHANTS),
        products=products,
        couriers=couriers,
        customers=1,
        zones=zones,
        landmarks=landmarks,
    )
