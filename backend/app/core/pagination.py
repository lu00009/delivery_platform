"""Page-based pagination for list endpoints.

    @router.get("/things", response_model=Page[ThingOut])
    async def list_things(page: PageParamsDep, ...) -> Page[ThingOut]:
        rows = await repository.list_things(..., limit=page.fetch_limit, offset=page.offset)
        return page.build([to_out(r) for r in rows])

``page_size`` is capped at ``MAX_PAGE_SIZE`` (a larger value is a 422). The
repository fetches one row more than the page size, so ``has_next`` needs no
``COUNT(*)``.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Query
from pydantic import BaseModel, Field

MAX_PAGE_SIZE = 50
DEFAULT_PAGE_SIZE = 20
# Deep pages are expensive with OFFSET and nobody scrolls that far.
MAX_PAGE = 1000


class Page[T](BaseModel):
    items: list[T]
    page: int = Field(description="1-based page number.")
    page_size: int
    has_next: bool = Field(description="True when another page follows.")


@dataclass(frozen=True)
class PageParams:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size

    @property
    def fetch_limit(self) -> int:
        """Rows to fetch: one extra tells whether a next page exists."""
        return self.page_size + 1

    def build[T](self, rows: Sequence[T]) -> Page[T]:
        return Page[T](
            items=list(rows[: self.page_size]),
            page=self.page,
            page_size=self.page_size,
            has_next=len(rows) > self.page_size,
        )


def page_params(
    page: Annotated[int, Query(ge=1, le=MAX_PAGE)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PageParams:
    return PageParams(page=page, page_size=page_size)


PageParamsDep = Annotated[PageParams, Depends(page_params)]
