from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import check_verify_rate_limit
from app.database import get_db
from app.schemas.verify import VerifyAlreadyUsedResponse, VerifyGenuineResponse, VerifyInvalidResponse, VerifyRequest
from app.services.verification import verify_code

router = APIRouter(tags=["public"])


@router.post("/verify")
async def verify(
    data: VerifyRequest,
    request: Request,
    _rate_check: None = Depends(check_verify_rate_limit),
    db: AsyncSession = Depends(get_db),
):
    client_ip = request.client.host if request.client else "unknown"
    xff = request.headers.get("x-forwarded-for")
    if xff:
        client_ip = xff.split(",")[0].strip()

    result = await verify_code(db, code=data.code, ip=client_ip)

    if result["result"] == "genuine":
        return VerifyGenuineResponse(**result)
    elif result["result"] == "already_used":
        return VerifyAlreadyUsedResponse(**result)
    else:
        return VerifyInvalidResponse(**result)
