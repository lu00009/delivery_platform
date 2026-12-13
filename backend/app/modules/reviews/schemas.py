import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.modules.reviews.models import COMMENT_MAX_LENGTH, RATING_MAX, RATING_MIN, ReviewTarget

CommentText = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=COMMENT_MAX_LENGTH)
]


class ReviewCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target: ReviewTarget = Field(description="Rate the order's merchant or its courier.")
    rating: int = Field(ge=RATING_MIN, le=RATING_MAX)
    comment: CommentText | None = None


class ReviewOut(BaseModel):
    id: uuid.UUID
    order_id: uuid.UUID
    target: ReviewTarget
    merchant_id: uuid.UUID | None
    courier_id: uuid.UUID | None
    rating: int
    comment: str | None
    created_at: datetime
    target_rating_avg: Decimal = Field(
        description="The merchant's or courier's average rating including this review."
    )
    target_rating_count: int
