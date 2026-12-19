from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class ProductCreate(BaseModel):
    name: str
    sku: str
    category: str | None = None


class ProductResponse(BaseModel):
    id: UUID
    name: str
    sku: str
    category: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class BatchCreate(BaseModel):
    product_id: UUID
    batch_number: str
    manufacture_date: date
    quantity: int
    code_prefix: str


class BatchResponse(BaseModel):
    id: UUID
    product_id: UUID
    batch_number: str
    manufacture_date: date
    quantity: int
    codes_exported: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class BatchStats(BaseModel):
    batch_id: UUID
    total_codes: int
    genuine: int
    already_used: int
    invalid: int
