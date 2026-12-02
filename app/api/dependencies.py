from fastapi import Request, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import selectinload
from sqlalchemy import select
from typing import List, Optional
from app.core.logging import logger
from jose import JWTError, jwt
from app.utils.security import SECRET_KEY, ALGORITHM
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.session import get_db
from app.db.models.role_permissions_orm import RolePermission
from app.db.models.permissions_orm import Permission
from app.utils.subscription_tiers import normalize_subscription_tier

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

class CurrentUser:
    def __init__(self, username, restaurant_id, subscription_tier, employee_id, name, role_id: Optional[int]):
        self.username = username
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.name = name
        self.role_id = role_id
        logger.info(f"[Dependency] Constructing CurrentUser: {self.username}, {self.restaurant_id},\
                    {self.subscription_tier}, {self.employee_id}, {self.name}, {self.role_id}")

async def get_current_user(token: str = Depends(oauth2_scheme), request: Request = None):

    credentials_exception = HTTPException(status_code=401, detail="Invalid credentials")

    logger.info("[Dependency]Decoding JWT token in get_current_user dependency")
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        restaurant_id = payload.get("restaurant_id")
        subscription_tier = normalize_subscription_tier(payload.get("subscription_tier"))
        employee_id = payload.get("employee_id")
        name = payload.get("name")
        role_id = payload.get("role_id")
        if None in (username, restaurant_id, employee_id, name):
            logger.warning("[Dependency]Missing claims in JWT token: "
                           f"username={username}, restaurant_id={restaurant_id}, "
                           f"employee_id={employee_id}, name={name}, role_id={role_id}")
            raise credentials_exception
    except JWTError as e:
        logger.error(f"[Dependency]JWT decode error in get_current_user: {e}")
        raise credentials_exception
    logger.info(f"[Dependency]JWT Payload: {payload}")
    logger.info(f"[Dependency]Authenticated user '{username}' for restaurant_id {restaurant_id}")
    if payload.get("demo_visitor") is True and request is not None:
        protected = ("/api/v1/admin", "/api/v1/settings", "/api/v1/pos")
        if request.url.path == "/api/v1/settings/pos/oauth-url":
            raise HTTPException(403, "Shared demo visitors cannot connect integrations")
        if request.method not in {"GET", "HEAD", "OPTIONS"} and any(
            request.url.path == prefix or request.url.path.startswith(prefix + "/")
            for prefix in protected
        ):
            raise HTTPException(403, "Shared demo visitors cannot change accounts, integrations, or restaurant configuration")
    return CurrentUser(username, restaurant_id, subscription_tier, employee_id, name, role_id)






def check_permissions(required_permissions: List[str]):
    async def _check_permissions(
        current_user: CurrentUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ):
        if current_user.role_id is None:
            logger.info(
                f"[Dependency]Skipping permission check for user {current_user.username} "
                "because role_id is not present under the shared-access v1 model"
            )
            return

        logger.info(f"[Dependency]Checking permissions for user {current_user.username} "
                     f"(role_id={current_user.role_id}, restaurant_id={current_user.restaurant_id})")

        stmt = (
            select(RolePermission)
            .options(selectinload(RolePermission.permission))  # 👈 Eager load Permission
            .join(Permission)
            .filter(
                RolePermission.role_id == current_user.role_id,
                RolePermission.restaurant_id == current_user.restaurant_id,
                Permission.name.in_(required_permissions),
            )
        )
        result = await db.execute(stmt)
        role_perms = result.scalars().all()

        granted_permissions = [p.permission.name for p in role_perms]
        logger.info(f"[Dependency]User '{current_user.username}' role_id={current_user.role_id} "
                    f"restaurant_id={current_user.restaurant_id} has permissions {granted_permissions} "
                    f"required={required_permissions}")

        if not role_perms or len(granted_permissions) < len(required_permissions):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permissions: {', '.join(required_permissions)}",
            )

    return _check_permissions

def build_service(service_class):
    async def _get_service(
        db: AsyncSession = Depends(get_db),
        current_user: CurrentUser = Depends(get_current_user),
    ):
        logger.info(f"[Dependency]Building service instance for {service_class.__name__} "
                     f"for user {current_user.username}")
        return service_class(
            db=db,
            restaurant_id=current_user.restaurant_id,
            subscription_tier=current_user.subscription_tier,
            employee_id=current_user.employee_id,
        )
    return _get_service


def get_auth_service(db: AsyncSession = Depends(get_db)):
    from app.services.identity.auth_service import AuthService
    logger.info("[Dependency]Providing AuthService instance")
    return AuthService(db=db)

# Dependency injections for services
from app.services.catalog.menu_service import MenuService
from app.services.replenishment.preview_service import ReplenishmentPreviewService
from app.services.replenishment.stock_watch_service import StockWatchService
from app.services.replenishment.material_forecast import MaterialForecastReader
from app.services.purchasing.suggestion_order_service import SuggestionOrderService
from app.services.purchasing.order_service import PurchaseOrderService
from app.services.reporting.dashboard_query_service import DashboardQueryService
from app.services.reporting.quick_analytics_service import QuickAnalyticsService
from app.services.reporting.live_operations_query_service import LiveOperationsQueryService
from app.services.reporting.waste_analytics_service import WasteAnalyticsService
from app.services.reporting.profit_analytics_service import ProfitAnalyticsService
from app.services.eod.query_service import EODQueryService
from app.services.alerts.state_service import AlertStateService
from app.services.alerts.recovery_service import AlertRecoveryService


get_menu_service = build_service(MenuService)
get_dashboard_query_service = build_service(DashboardQueryService)
get_quick_analytics_service = build_service(QuickAnalyticsService)
get_live_operations_query_service = build_service(LiveOperationsQueryService)
get_waste_analytics_service = build_service(WasteAnalyticsService)
get_replenishment_preview_service = build_service(ReplenishmentPreviewService)
get_stock_watch_service = build_service(StockWatchService)
get_material_forecast_reader = build_service(MaterialForecastReader)
get_suggestion_order_service = build_service(SuggestionOrderService)
get_purchase_order_service = build_service(PurchaseOrderService)
get_profit_analytics_service = build_service(ProfitAnalyticsService)
get_eod_query_service = build_service(EODQueryService)
get_alert_service = build_service(AlertStateService)
get_alert_recovery_service = build_service(AlertRecoveryService)

# Focused domain dependencies.
from app.services.purchasing.receiving_service import PurchaseOrderReceivingService
from app.services.purchasing.supplier_service import SupplierService
from app.services.inventory.query_service import InventoryQueryService
from app.services.inventory.adjustment_service import InventoryAdjustmentService
from app.services.inventory.discrepancy_service import InventoryDiscrepancyService
from app.services.inventory.receipt_service import InventoryReceiptService
from app.services.inventory.waste_service import InventoryWasteService

get_purchase_order_receiving_service = build_service(PurchaseOrderReceivingService)
get_supplier_service = build_service(SupplierService)
get_inventory_query_service = build_service(InventoryQueryService)
get_inventory_adjustment_service = build_service(InventoryAdjustmentService)
get_inventory_discrepancy_service = build_service(InventoryDiscrepancyService)
get_inventory_receipt_service = build_service(InventoryReceiptService)
get_inventory_waste_service = build_service(InventoryWasteService)

from app.services.catalog.ingredient_service import IngredientService
from app.services.catalog.recipe_service import RecipeService
from app.services.catalog.batch_recipe_service import BatchRecipeService
from app.services.catalog.menu_import_service import MenuImportService
from app.services.prep.schedule_service import PrepScheduleService
from app.services.prep.planning_service import PrepPlanningService

get_ingredient_service = build_service(IngredientService)
get_recipe_service = build_service(RecipeService)
get_batch_recipe_service = build_service(BatchRecipeService)
get_menu_import_service = build_service(MenuImportService)
get_prep_schedule_service = build_service(PrepScheduleService)
get_prep_planning_service = build_service(PrepPlanningService)


# Actual sales and POS workflows have focused domain owners.
from app.services.sales.import_service import SalesImportService
get_sales_import_service = build_service(SalesImportService)
from app.services.sales.query_service import SalesQueryService
get_sales_query_service = build_service(SalesQueryService)
from app.services.sales.mutation_service import SalesMutationService
get_sales_mutation_service = build_service(SalesMutationService)
from app.services.sales.quality_service import SalesQualityService
get_sales_quality_service = build_service(SalesQualityService)
from app.services.integrations.connection_service import POSConnectionService
get_pos_connection_service = build_service(POSConnectionService)
from app.services.integrations.mapping_service import POSMappingService
get_pos_mapping_service = build_service(POSMappingService)
from app.services.integrations.sync_service import POSSyncService
get_pos_sync_service = build_service(POSSyncService)

from app.services.forecasting.query_service import ForecastQueryService
from app.services.forecasting.accuracy_query_service import ForecastAccuracyQueryService
from app.services.reporting.sales_analytics_service import SalesAnalyticsService
get_forecast_query_service = build_service(ForecastQueryService)
get_forecast_accuracy_query_service = build_service(ForecastAccuracyQueryService)
get_sales_analytics_service = build_service(SalesAnalyticsService)

from app.services.identity.account_service import AccountService
from app.services.identity.role_administration_service import RoleAdministrationService
from app.services.identity.user_administration_service import UserAdministrationService
from app.services.restaurant.profile_service import RestaurantProfileService
from app.services.restaurant.settings_service import RestaurantSettingsService
from app.services.platform.activity_query_service import ActivityQueryService
from app.services.eod.diagnostics_service import EODDiagnosticsService

get_account_service = build_service(AccountService)
get_role_administration_service = build_service(RoleAdministrationService)
get_user_administration_service = build_service(UserAdministrationService)
get_restaurant_profile_service = build_service(RestaurantProfileService)
get_restaurant_settings_service = build_service(RestaurantSettingsService)
get_activity_query_service = build_service(ActivityQueryService)
get_eod_diagnostics_service = build_service(EODDiagnosticsService)
