from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import APIRouter, FastAPI, Request
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.core.errors import NotFound
from app.main import create_app

TEST_ROUTES_PREFIX = "/api/v1/_test"
LEAKY_MESSAGE = "db password is hunter2"


class ItemIn(BaseModel):
    name: str = Field(min_length=1)
    quantity: int = Field(gt=0)


class ItemOut(BaseModel):
    name: str
    quantity: int


class BodySize(BaseModel):
    size: int


class Text(BaseModel):
    text: str


# Routes that exist only in tests, to exercise error handling and middleware.
test_router = APIRouter(prefix=TEST_ROUTES_PREFIX)


@test_router.get("/boom")
async def boom() -> None:
    raise RuntimeError(LEAKY_MESSAGE)


@test_router.post("/items", response_model=ItemOut)
async def create_item(item: ItemIn) -> ItemOut:
    return ItemOut(name=item.name, quantity=item.quantity)


@test_router.get("/missing")
async def missing() -> None:
    raise NotFound("Order not found.", details={"order_id": "abc"})


@test_router.post("/body-size", response_model=BodySize)
async def body_size(request: Request) -> BodySize:
    return BodySize(size=len(await request.body()))


@test_router.get("/large", response_model=Text)
async def large() -> Text:
    return Text(text="x" * 5000)


@pytest.fixture
def settings() -> Settings:
    return get_settings()


@pytest.fixture
def app(settings: Settings) -> Iterator[FastAPI]:
    application = create_app(settings)
    application.include_router(test_router)
    yield application
    application.dependency_overrides.clear()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
