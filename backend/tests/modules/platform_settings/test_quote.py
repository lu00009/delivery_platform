"""quote_delivery_fee: a pure function of the distance and the settings."""

from decimal import Decimal

import pytest

from app.modules.platform_settings.models import DEFAULT_VALUES
from app.modules.platform_settings.schemas import PlatformSettingsValues
from app.modules.platform_settings.service import quote_delivery_fee

# Base 40 ETB for the first 2 km, then 10 ETB/km pro rata, capped at 200 ETB.
DEFAULTS = PlatformSettingsValues.model_validate(DEFAULT_VALUES)


@pytest.mark.parametrize(
    ("distance_m", "fee_santim"),
    [
        (0, 4_000),  # 0 km: base fee
        (2_000, 4_000),  # 2 km: still the base fee
        (2_100, 4_100),  # 2.1 km: base + 100 m at 10 ETB/km
        (30_000, 20_000),  # 30 km: 4,000 + 28,000 capped at 20,000
    ],
)
def test_quote_delivery_fee(distance_m: int, fee_santim: int) -> None:
    assert quote_delivery_fee(distance_m, DEFAULTS) == fee_santim


def test_part_metres_and_part_santim_round_up() -> None:
    assert quote_delivery_fee(2_000.2, DEFAULTS) == 4_001  # 1 m → 1 santim
    settings = DEFAULTS.model_copy(update={"delivery_per_km_santim": 333})
    assert quote_delivery_fee(2_001, settings) == 4_001  # 0.333 santim rounds up


def test_cap_reached_exactly() -> None:
    assert quote_delivery_fee(18_000, DEFAULTS) == 20_000


def test_fractional_base_distance() -> None:
    settings = DEFAULTS.model_copy(update={"delivery_base_km": Decimal("2.55")})
    assert quote_delivery_fee(2_550, settings) == 4_000
    assert quote_delivery_fee(2_650, settings) == 4_100


def test_result_is_an_integer() -> None:
    assert isinstance(quote_delivery_fee(2_345.6, DEFAULTS), int)


@pytest.mark.parametrize("distance_m", [-1, float("nan"), float("inf")])
def test_invalid_distance(distance_m: float) -> None:
    with pytest.raises(ValueError, match="distance_m"):
        quote_delivery_fee(distance_m, DEFAULTS)
