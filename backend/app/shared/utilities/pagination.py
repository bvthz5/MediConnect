"""Standardized pagination, sorting, and response envelope models for /api/v1/."""

import math
from typing import Literal

from pydantic import BaseModel, Field

SortOrder = Literal["asc", "desc"]


class PageParams(BaseModel):
    """Validated pagination parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


class SortParams(BaseModel):
    """Validated sort parameters."""

    sort_by: str | None = None
    sort_order: SortOrder = "asc"


class PaginationMeta(BaseModel):
    """Metadata attached to every paginated API response."""

    page: int
    page_size: int
    total_items: int
    total_pages: int
    has_next: bool
    has_previous: bool


class PaginatedResponse[T](BaseModel):
    """Consistent paginated list response envelope."""

    items: list[T]
    meta: PaginationMeta

    @classmethod
    def create(
        cls,
        *,
        items: list[T],
        total_items: int,
        params: PageParams,
    ) -> "PaginatedResponse[T]":
        total_pages = math.ceil(total_items / params.page_size) if total_items > 0 else 0
        return cls(
            items=items,
            meta=PaginationMeta(
                page=params.page,
                page_size=params.page_size,
                total_items=total_items,
                total_pages=total_pages,
                has_next=params.page < total_pages,
                has_previous=params.page > 1,
            ),
        )


class ApiResponse[T](BaseModel):
    """Standardized single-resource API envelope."""

    data: T
    correlation_id: str | None = None
