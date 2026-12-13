"""discount_for and split_proportionally: pure functions."""

from datetime import UTC, datetime

import pytest

from app.modules.promos.models import DiscountType, PromoCode
from app.modules.promos.service import discount_for, split_proportionally


def promo(discount_type: DiscountType, value: int, cap: int | None = None) -> PromoCode:
    return PromoCode(
        code="X",
        discount_type=discount_type,
        discount_value=value,
        max_discount_santim=cap,
        valid_from=datetime(2026, 1, 1, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("code", "subtotal", "discount"),
    [
        (promo(DiscountType.PERCENT, 1_000), 40_000, 4_000),  # 10 %
        (promo(DiscountType.PERCENT, 1_000), 999, 99),  # rounds down
        (promo(DiscountType.PERCENT, 5_000, cap=2_000), 40_000, 2_000),  # capped
        (promo(DiscountType.PERCENT, 10_000), 12_345, 12_345),  # 100 %
        (promo(DiscountType.FIXED, 5_000), 40_000, 5_000),
        (promo(DiscountType.FIXED, 5_000), 3_000, 3_000),  # never above the subtotal
        (promo(DiscountType.FIXED, 5_000, cap=1_000), 40_000, 1_000),
    ],
)
def test_discount_for(code: PromoCode, subtotal: int, discount: int) -> None:
    assert discount_for(code, subtotal) == discount


@pytest.mark.parametrize(
    ("total", "weights", "parts"),
    [
        (4_000, [30_000, 10_000], [3_000, 1_000]),
        (1_001, [30_000, 10_000], [751, 250]),
        (100, [1, 1, 1], [34, 33, 33]),  # equal remainders: earlier first
        (2, [1, 1, 1], [1, 1, 0]),
        (0, [5, 7], [0, 0]),
        (12, [12], [12]),
        (10, [0, 5], [0, 10]),
    ],
)
def test_split_proportionally(total: int, weights: list[int], parts: list[int]) -> None:
    result = split_proportionally(total, weights)
    assert result == parts
    assert sum(result) == total


def test_split_never_exceeds_a_weight() -> None:
    weights = [1, 2, 3, 997, 5_003]
    for total in range(sum(weights) + 1):
        parts = split_proportionally(total, weights)
        assert sum(parts) == total
        assert all(p <= w for p, w in zip(parts, weights, strict=True))


@pytest.mark.parametrize(("total", "weights"), [(-1, [1]), (1, [-1]), (5, [0, 0])])
def test_split_rejects_impossible_input(total: int, weights: list[int]) -> None:
    with pytest.raises(ValueError):
        split_proportionally(total, weights)
