import pytest
from structlog.testing import capture_logs

from app.core.sms import (
    ConsoleSmsAdapter,
    GatewaySmsAdapter,
    InMemorySmsAdapter,
    SentSms,
    get_sms_adapter,
)
from tests.core.test_config import make_settings


async def test_console_adapter_logs_message_with_masked_phone() -> None:
    with capture_logs() as logs:
        await ConsoleSmsAdapter().send_sms("+251911223312", "Your code is 123456.")

    assert logs == [
        {
            "event": "sms_console",
            "phone": "+2519******12",
            "text": "Your code is 123456.",
            "log_level": "info",
        }
    ]


async def test_gateway_adapter_is_a_placeholder() -> None:
    with pytest.raises(NotImplementedError):
        await GatewaySmsAdapter().send_sms("+251911223312", "hi")


async def test_in_memory_adapter_records_messages() -> None:
    adapter = InMemorySmsAdapter()

    await adapter.send_sms("+251911223312", "hi")

    assert adapter.outbox == [SentSms(phone="+251911223312", text="hi")]


@pytest.mark.parametrize(
    ("provider", "adapter_type"),
    [("console", ConsoleSmsAdapter), ("gateway", GatewaySmsAdapter)],
)
def test_adapter_is_selected_by_sms_provider(provider: str, adapter_type: type) -> None:
    adapter = get_sms_adapter(make_settings(sms_provider=provider))

    assert isinstance(adapter, adapter_type)
