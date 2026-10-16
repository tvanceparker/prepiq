# app/api/v1/eod_routes.py
from fastapi import APIRouter, Depends, HTTPException, Query, BackgroundTasks
from app.services.eod.query_service import EODQueryService
from app.services.eod.runner import run_manual_eod
from app.api.dependencies import get_eod_query_service, get_current_user, CurrentUser
from datetime import date
from app.core.logging import logger
from app.schemas.eod.eod_dto import EODLaunchSummaryDTO, EODRunSummaryDTO

router = APIRouter(prefix="/eod", tags=["End of Day"])


@router.get("/summary", response_model=EODRunSummaryDTO)
async def get_eod_summary(
    run_date: date | None = Query(None),
    eod_service: EODQueryService = Depends(get_eod_query_service),
):
    summary = await eod_service.get_eod_run_summary(run_date=run_date)
    if not summary:
        raise HTTPException(status_code=404, detail="No EOD run summary found.")
    return summary


@router.get("/finalize", response_model=EODLaunchSummaryDTO)
async def finalize_eod(
    background_tasks: BackgroundTasks,
    eod_date: date = Query(...),
    force: bool = Query(False, description="Manual rerun only. Resets the EOD ledger for the requested date before rerunning."),
    current_user: CurrentUser = Depends(get_current_user),
):
    logger.info(f"[ROUTE] Called /finalize with eod_date={eod_date} force={force}")
    
    background_tasks.add_task(
        run_manual_eod,
        restaurant_id=current_user.restaurant_id,
        subscription_tier=current_user.subscription_tier,
        employee_id=current_user.employee_id,
        run_date=eod_date,
        force=force,
    )

    return {
        "status": "processing",
        "detail": "EOD finalization started in background.",
        "run_date": eod_date,
        "trigger_source": "manual",
        "run_mode": "force_rerun" if force else "idempotent_run",
        "protections": [
            "sales_deduction_idempotent",
            "po_write_idempotent",
            "po_receipt_replay_protected",
        ],
    }
