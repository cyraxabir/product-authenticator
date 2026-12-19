from pydantic import BaseModel


class VerifyRequest(BaseModel):
    code: str


class ProductInfo(BaseModel):
    name: str | None
    sku: str | None
    category: str | None


class BatchInfo(BaseModel):
    batch_number: str | None
    manufacture_date: str | None


class VerifyGenuineResponse(BaseModel):
    result: str
    product: ProductInfo
    batch: BatchInfo


class VerifyAlreadyUsedResponse(BaseModel):
    result: str
    first_scanned_at: str | None


class VerifyInvalidResponse(BaseModel):
    result: str
