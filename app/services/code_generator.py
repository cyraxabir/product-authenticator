import hashlib
import hmac
import io
import secrets

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.batch import Batch
from app.models.code import Code
from app.models.tenant import Tenant


async def generate_codes(
    db: AsyncSession,
    tenant: Tenant,
    batch: Batch,
    prefix: str,
) -> list[str]:
    codes: list[str] = []
    code_objects: list[Code] = []
    seen_hashes: set[str] = set()

    for _ in range(batch.quantity):
        while True:
            plaintext = f"{prefix}{secrets.token_urlsafe(16)}"
            code_hash = hashlib.sha256(plaintext.encode()).hexdigest()
            if code_hash not in seen_hashes:
                seen_hashes.add(code_hash)
                hmac.new(
                    tenant.hmac_secret.encode(),
                    plaintext.encode(),
                    hashlib.sha256,
                ).hexdigest()
                code_obj = Code(
                    batch_id=batch.id,
                    tenant_id=tenant.id,
                    code_hash=code_hash,
                    status="unused",
                )
                code_objects.append(code_obj)
                codes.append(plaintext)
                break

    db.add_all(code_objects)
    await db.flush()
    return codes


def codes_to_csv(codes: list[str]) -> str:
    buf = io.StringIO()
    buf.write("code\n")
    for code in codes:
        buf.write(f"{code}\n")
    return buf.getvalue()
