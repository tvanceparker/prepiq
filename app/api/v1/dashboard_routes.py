from app.services.sales.import_service import SalesImportService
from app.services.sales.query_service import SalesQueryService
from app.api.dependencies import get_sales_import_service, get_sales_query_service
from app.services.catalog.menu_service import MenuService
from app.services.catalog.menu_import_service import MenuImportService
from app.api.dependencies import get_menu_service, get_menu_import_service
from fastapi import APIRouter, Depends, Query, UploadFile, HTTPException, File, Form
from fastapi.responses import StreamingResponse
from app.schemas.catalog.dashboard_menu_dto import MenuItemCreate, MenuItemOut, MenuItemUpdate
from app.schemas.sales.sales_dto import EodSalesEntriesIn, SalesConflictOut, SalesUploadResponse
from app.schemas.reporting.dashboard_dto import DailyOverviewOut, LiveOperationsOut, QuickAnalyticsOut, ProDailyOverviewOut
from app.services.reporting.dashboard_query_service import DashboardQueryService
from app.services.reporting.quick_analytics_service import QuickAnalyticsService
from app.services.reporting.live_operations_query_service import LiveOperationsQueryService
from app.api.dependencies import get_dashboard_query_service, get_quick_analytics_service, get_live_operations_query_service, check_permissions
from typing import List, Optional
from fastapi import status
from app.utils.logger_helpers import log_route
from datetime import datetime


router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/daily_overview", response_model=DailyOverviewOut)
@log_route("Get daily overview data")
async def get_daily_overview(
    dashboard_service: DashboardQueryService = Depends(get_dashboard_query_service),
):
    """Fetch daily sales and forecast overview data."""
    return await dashboard_service.get_daily_overview_data()


@router.get("/list_menu_items", response_model=List[MenuItemOut])
@log_route("List all menu items")
async def list_menu_items(
    menu_service: MenuService = Depends(get_menu_service),
):
    """Retrieve all active menu items."""
    return await menu_service.list_menu_items()


@router.post("/create_menu_item", response_model=MenuItemOut, status_code=status.HTTP_201_CREATED,
             dependencies=[Depends(check_permissions(["edit_menu"]))])
@log_route("Create a new menu item")
async def create_menu_item(
    data: MenuItemCreate,
    menu_service: MenuService = Depends(get_menu_service)):
    """Create a new menu item with provided details."""
    return await menu_service.create_menu_item(data)


@router.put("/update/{menu_item_id}", response_model=MenuItemOut,
            dependencies=[Depends(check_permissions(["edit_menu"]))])
@log_route("Update existing menu item")
async def update_menu_item(
    menu_item_id: int,
    data: MenuItemUpdate,
    menu_service: MenuService = Depends(get_menu_service)):
    """
    Update a menu item by its ID.
    Raises 404 if item not found.
    """
    item = await menu_service.update_menu_item(menu_item_id, data.dict(exclude_unset=True))
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return item


@router.delete("/delete/{menu_item_id}", status_code=status.HTTP_200_OK,
               dependencies=[Depends(check_permissions(["edit_menu"]))])
@log_route("Deactivate a menu item")
async def deactivate_menu_item(
    menu_item_id: int,
    menu_service: MenuService = Depends(get_menu_service)
    ):
    """
    Deactivate a menu item by ID.
    Raises 404 if item not found.
    """
    item = await menu_service.deactivate_menu_item(menu_item_id)
    if not item:
        raise HTTPException(status_code=404, detail="Menu item not found")
    return {"detail": "Menu item deactivated"}


@router.post("/upload-csv", response_model=List[MenuItemOut],
             dependencies=[Depends(check_permissions(["edit_menu"]))])
@log_route("Upload menu items CSV or XLSX")
async def upload_menu_items_csv(
    file: UploadFile = File(...),
    menu_import_service: MenuImportService = Depends(get_menu_import_service)):
    """Upload menu items data from CSV or XLSX file."""
    try:
        created_items = await menu_import_service.upload_menu_items_csv(file)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal server error")
    return created_items


@router.post("/upload-sales-data", response_model=SalesUploadResponse, summary="Upload end-of-day sales data CSV/XLSX",
             dependencies=[Depends(check_permissions(["upload_sales"]))])
@log_route("Upload sales data CSV or XLSX")
async def upload_sales_data(
    file: UploadFile = File(...),
    overwrite: bool = Form(False),
    dashboard_service: SalesImportService = Depends(get_sales_import_service)):
    """
    Upload sales data file (CSV or XLSX).
    If sales data exists for the dates and overwrite is False, raises 409 conflict.
    """
    try:
        return await dashboard_service.upload_sales_data(file, overwrite)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HTTPException:
        raise  # re-raise HTTPExceptions to not mask them
    except Exception as e:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/sales-upload-template", summary="Download sales upload template XLSX")
@log_route("Download sales upload template XLSX")
async def download_sales_upload_template(
    dashboard_service: SalesImportService = Depends(get_sales_import_service),
    default_date: Optional[str] = Query(
        None, description="Default sale timestamp in ISO format (e.g. 2025-06-11T00:00:00)"
    ),
):
    """Download an XLSX template file for sales data upload."""
    stream = await dashboard_service.generate_sales_upload_template_xlsx(default_date=default_date)

    # Build filename using provided default_date (first 10 chars) or UTC today
    if default_date:
        # default_date may be like '2025-06-11T00:00:00' — take date portion
        file_date = default_date.split("T")[0]
    else:
        file_date = datetime.utcnow().strftime("%Y-%m-%d")

    filename = f"sale_template_{file_date}.xlsx"
    headers = {"Content-Disposition": f'attachment; filename="{filename}"'}

    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers=headers,
    )


@router.get(
    "/sales-exist",
    summary="Check if sales exist for a date, optionally per channel",
    response_model=SalesConflictOut,
)
@log_route("Check existing sales by date/channels")
async def sales_exist(
    sale_date: str = Query(..., description="YYYY-MM-DD"),
    channels: Optional[List[str]] = Query(None, description="Filter by sales channels; include 'null' to check unspecified channel"),
    dashboard_service: SalesQueryService = Depends(get_sales_query_service),
):
    return await dashboard_service.check_sales_conflicts(sale_date, channels)


@router.post(
    "/upload-sales-manual",
    response_model=SalesUploadResponse,
    summary="Upload end-of-day sales entries for a specific date",
    dependencies=[Depends(check_permissions(["upload_sales"]))],
)
@log_route("Upload sales manual JSON")
async def upload_sales_manual(
    payload: EodSalesEntriesIn,
    dashboard_service: SalesImportService = Depends(get_sales_import_service),
):
    """Accept manual EOD sales entries for a single sale_date (YYYY-MM-DD).
    When overwrite=true, existing records on that date are deleted only for channels present in the submitted entries.
    """
    try:
        return await dashboard_service.upload_sales_entries(payload)
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception:
        raise HTTPException(status_code=500, detail="Internal server error")


@router.get("/live-operations", response_model=LiveOperationsOut)
@log_route("Get live operations data")
async def get_live_operations(
    dashboard_service: LiveOperationsQueryService = Depends(get_live_operations_query_service),
):
    """Fetch real-time operational data including staff, orders, and kitchen status."""
    return await dashboard_service.get_live_operations()


@router.get("/quick-analytics", response_model=QuickAnalyticsOut)
@log_route("Get quick analytics data")
async def get_quick_analytics(
    days: int = Query(7, ge=1, le=90, description="Number of days to analyze"),
    dashboard_service: QuickAnalyticsService = Depends(get_quick_analytics_service),
):
    """Fetch quick analytics summary for the last N days."""
    return await dashboard_service.get_quick_analytics(days)


@router.get("/pro-overview", response_model=ProDailyOverviewOut)
@log_route("Get Full daily overview")
async def get_pro_daily_overview(
    dashboard_service: DashboardQueryService = Depends(get_dashboard_query_service),
):
    """Fetch comprehensive daily overview for Full tier restaurants with inventory, prep, and menu insights."""
    return await dashboard_service.get_pro_daily_overview()
