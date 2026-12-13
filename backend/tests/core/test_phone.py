import pytest

from app.core.phone import InvalidPhone, mask_phone, normalize_phone


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("0911234567", "+251911234567"),
        ("0711234567", "+251711234567"),
        ("+251911234567", "+251911234567"),
        ("+251711234567", "+251711234567"),
        ("251911234567", "+251911234567"),
        ("251711234567", "+251711234567"),
        ("  0911234567\n", "+251911234567"),
    ],
)
def test_normalize_accepts_ethiopian_mobile_numbers(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "0811234567",  # not a mobile prefix
        "+251811234567",
        "091123456",  # too short
        "09112345678",  # too long
        "+2519112345678",
        "911234567",  # no prefix
        "+0911234567",
        "0911 234 567",
        "0911-234-567",
        "+12025550123",  # not Ethiopian
        "00251911234567",
        "09112345a7",
        "\uff10\uff19\uff11\uff11\uff12\uff13\uff14\uff15\uff16\uff17",  # full-width
    ],
)
def test_normalize_rejects_everything_else(raw: str) -> None:
    with pytest.raises(InvalidPhone) as excinfo:
        normalize_phone(raw)

    assert excinfo.value.code == "INVALID_PHONE"
    assert excinfo.value.http_status == 422


def test_mask_phone() -> None:
    assert mask_phone("+251911223312") == "+2519******12"
    assert mask_phone("+2519") == "*****"
