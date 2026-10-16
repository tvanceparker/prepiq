"""Sales-quality diagnostics with the existing alert thresholds."""

from datetime import datetime, timedelta
from collections import defaultdict
from scipy.stats import zscore
from app.repositories.sales.sales_repo import SalesRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.alerts.alerts_repo import AlertRepository
from app.services.alerts.state_service import AlertStateService
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.utils.logger_helpers import log_method


class SalesQualityService:
    def __init__(self, db, restaurant_id, subscription_tier, employee_id):
        self.db = db
        self.restaurant_id = restaurant_id
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_item_repo = MenuItemRepository(db, restaurant_id)
        self.alert_repo = AlertRepository(db, restaurant_id)
        self.alert_state = AlertStateService(
            db, restaurant_id, subscription_tier, employee_id
        )

    @log_method("Checking Sales Data Quality")
    async def check_sales_data_quality(self):
        async with self.db.begin_nested():
            await self.restaurant_repo.lock_tenant()
            today = datetime.utcnow().date()
            sales = await self.sales_repo.get_sales_between_dates(
                start_date=today - timedelta(days=90), end_date=today
            )

            if not sales:
                return []

            alerts = []

            # 1. Pre-filter low-volume menu items
            recent_sales = await self.sales_repo.get_sales_grouped_by_day(
                start_date=today - timedelta(days=30), end_date=today
            )

            sales_count_by_item = defaultdict(int)
            for _, menu_item_id, quantity in recent_sales:
                sales_count_by_item[menu_item_id] += quantity

            # 2. Check for bad values
            for sale in sales:
                if sales_count_by_item[sale.menu_item_id] < 5:
                    continue  # skip low-volume items

                if sale.quantity_sold is None or sale.quantity_sold == 0:
                    alerts.append(
                        {
                            "alert_type": "DataQuality:NullOrZeroQuantity",
                            "message": f"Sale with ID {sale.sale_id} has invalid quantity_sold: {sale.quantity_sold}",
                            "meta": {
                                "sale_id": sale.sale_id,
                                "menu_item_id": sale.menu_item_id,
                                "quantity_sold": sale.quantity_sold,
                                "timestamp": sale.sale_timestamp.isoformat(),
                            },
                            "severity": "warning",
                        }
                    )

                if sale.sales_channel is None:
                    alerts.append(
                        {
                            "alert_type": "DataQuality:MissingChannel",
                            "message": f"Sale with ID {sale.sale_id} has missing sales_channel.",
                            "meta": {
                                "sale_id": sale.sale_id,
                                "timestamp": sale.sale_timestamp.isoformat(),
                            },
                            "severity": "info",
                        }
                    )

            # 3. Outlier detection
            grouped = defaultdict(list)
            indexed_sales = defaultdict(list)

            for sale in sales:
                if sales_count_by_item[sale.menu_item_id] < 5:
                    continue

                grouped[sale.menu_item_id].append(sale.quantity_sold)
                indexed_sales[sale.menu_item_id].append(sale)

            for menu_item_id, quantities in grouped.items():
                if len(quantities) < 5:
                    continue

                zscores = zscore(quantities)
                for i, z in enumerate(zscores):
                    if abs(z) > 2.5:
                        sale = indexed_sales[menu_item_id][i]
                        alerts.append(
                            {
                                "alert_type": "DataQuality:QuantityOutlier",
                                "message": f"Outlier detected for menu item {menu_item_id} with quantity {quantities[i]} (z-score: {z:.2f})",
                                "meta": {
                                    "sale_id": sale.sale_id,
                                    "menu_item_id": menu_item_id,
                                    "quantity_sold": quantities[i],
                                    "zscore": round(z, 2),
                                    "timestamp": sale.sale_timestamp.isoformat(),
                                },
                                "severity": "warning",
                            }
                        )

            # === NEW: Fetch item names once before saving ===
            menu_item_ids = {
                a["meta"]["menu_item_id"] for a in alerts if "menu_item_id" in a["meta"]
            }
            menu_items = {}
            for item_id in menu_item_ids:
                item = await self.menu_item_repo.get_by_id(item_id)
                if item:
                    menu_items[item_id] = item.name

            # 4. Save deduplicated alerts (and substitute names in messages)
            created_alerts = []
            for alert in alerts:
                sale_id = alert["meta"].get("sale_id")
                if sale_id and await self.alert_repo.alert_already_exists(
                    alert_type=alert["alert_type"],
                    meta_sale_id=sale_id,
                ):
                    continue

                # Replace menu_item_id with item name in the message
                message = alert["message"]
                menu_item_id = alert["meta"].get("menu_item_id")
                if menu_item_id and menu_item_id in menu_items:
                    item_name = menu_items[menu_item_id]
                    message = message.replace(str(menu_item_id), item_name)
                    # Optional: include name in meta too
                    alert["meta"]["menu_item_name"] = item_name

                created = await self.alert_state.record_alert(
                    alert_type=alert["alert_type"],
                    message=message,
                    meta=alert["meta"],
                    severity=alert.get("severity", "info"),
                    role="System Health",
                )
                created_alerts.append(created)

            return created_alerts
