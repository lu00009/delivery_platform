import uuid

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.core.client_ip import get_client_ip
from app.modules.audit.dependencies import AdminActor
from app.modules.audit.service import record_admin_action
from app.modules.users.models import UserRole
from tests.factories import UserFactory


def request_from(client: tuple[str, int] | None) -> Request:
    return Request({"type": "http", "method": "POST", "path": "/", "headers": [], "client": client})


@pytest.mark.parametrize(
    ("client", "ip"),
    [
        (("203.0.113.7", 5000), "203.0.113.7"),
        (("2001:db8::1", 5000), "2001:db8::1"),
        (("testclient", 50000), None),
        (None, None),
    ],
)
def test_client_ip(client: tuple[str, int] | None, ip: str | None) -> None:
    assert get_client_ip(request_from(client)) == ip


async def test_record_admin_action(user_factory: UserFactory, db_session: AsyncSession) -> None:
    admin = await user_factory(role=UserRole.ADMIN)
    entity_id = uuid.uuid4()

    entry = await record_admin_action(
        db_session,
        AdminActor(user=admin, ip="2001:db8::1"),
        action="thing.archive",
        entity_type="thing",
        entity_id=entity_id,
        before={"archived": False},
        after=None,
    )

    await db_session.refresh(entry)
    assert entry.actor_user_id == admin.id
    assert (entry.entity_type, entry.entity_id) == ("thing", entity_id)
    assert entry.before == {"archived": False}
    assert entry.after is None
    assert str(entry.ip) == "2001:db8::1"
    assert entry.created_at is not None
