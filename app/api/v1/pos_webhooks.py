# app/api/v1/pos_webhooks.py
"""
Webhook endpoints for external POS providers (Square, Toast, Clover).
These endpoints receive real-time events from POS systems.
"""

from fastapi import APIRouter, Request, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from app.services.integrations.webhook_service import POSWebhookService
from app.api.dependencies import get_db
from app.core.logging import logger
from app.utils.logger_helpers import log_route

router = APIRouter(prefix="/webhooks/pos", tags=["POS Webhooks"])


@router.post("/square")
@log_route("Square Webhook")
async def square_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
):
    """
    Receive webhook events from Square.

    Events: order.created, order.updated, payment.created, etc.
    """
    # Get raw body for signature verification
    raw_body = await request.body()

    # Get signature from header
    signature = request.headers.get("x-square-hmacsha256-signature", "")

    if not signature:
        raise HTTPException(status_code=401, detail="Missing signature header")

    # Parse JSON payload
    try:
        payload = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Webhook payload must be a JSON object")

    # Process webhook (can be backgrounded for heavy operations)
    try:
        result = await POSWebhookService.dispatch(db, "square", payload, signature, raw_body)
        logger.info(f"[Square Webhook] Processed: {result}")
        return {"status": "success", "result": result}
    except HTTPException:
        raise
    except ValueError as e:
        logger.error(f"[Square Webhook] Validation error: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"[Square Webhook] Processing error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Webhook processing failed")


@router.post("/toast")
@log_route("Toast Webhook")
async def toast_webhook(request: Request):
    """Toast webhook endpoint (Phase 2)."""
    return {"status": "not_implemented", "provider": "toast"}


@router.post("/clover")
@log_route("Clover Webhook")
async def clover_webhook(request: Request):
    """Clover webhook endpoint (Phase 3)."""
    return {"status": "not_implemented", "provider": "clover"}
