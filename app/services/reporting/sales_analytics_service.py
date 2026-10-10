"""Existing sales reports and current supplier-cost valuation; pricing policy preserved."""

from app.utils.business_date import sales_day
from app.repositories.sales_repo import SalesRepository
from app.repositories.menu_items_repo import MenuItemRepository
from app.repositories.menu_item_recipes_repo import MenuItemRecipeRepository
from app.repositories.recipe_ingredients_repo import RecipeIngredientRepository
from app.repositories.ingredient_supplier_repo import IngredientSupplierRepository
from typing import List, Dict, Any
from datetime import date
from decimal import Decimal
from collections import defaultdict
from app.utils.logger_helpers import log_method


class SalesAnalyticsService:
    def __init__(self, db, restaurant_id, subscription_tier=None, employee_id=None):
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier
        self.employee_id = employee_id
        self.sale_repo = SalesRepository(db, restaurant_id)
        self.menu_repo = MenuItemRepository(db, restaurant_id)
        self.menu_item_recipes_repo = MenuItemRecipeRepository(db, restaurant_id)
        self.recipe_ingredients_repo = RecipeIngredientRepository(db, restaurant_id)
        self.ingredient_supplier_repo = IngredientSupplierRepository(db, restaurant_id)

    @log_method("Get Sales Breakdown(Basic)")
    async def get_sales_breakdown(
        self, start_date: date, end_date: date, by_revenue=False
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        # Group by item+channel
        grouped = defaultdict(
            lambda: defaultdict(float)
        )  # [menu_item_id][channel] = quantity/revenue

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue
            metric = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            metric = round(metric, 2)
            grouped[sale.menu_item_id][sale.sales_channel] += metric

        # Total for percent calc
        total_metric = sum(sum(channels.values()) for channels in grouped.values()) or 1

        results = []
        for menu_item_id, channels in grouped.items():
            item = menu_lookup[menu_item_id]
            for channel, metric in channels.items():
                results.append(
                    {
                        "menu_item_id": menu_item_id,
                        "menu_item_name": item.name,
                        "category": item.category,
                        "sales_channel": channel,
                        "metric": metric,
                        "percent_of_total": round(metric / total_metric * 100, 2),
                    }
                )
        return results

    @log_method("Get Sales over Time(Basic)")
    async def get_sales_over_time(
        self, start_date: date, end_date: date, by_revenue=False
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        grouped = defaultdict(
            lambda: defaultdict(float)
        )  # [sale_date][menu_item_id] = metric

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue
            metric = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            metric = round(metric, 2)

            date_key = sales_day(sale)
            grouped[date_key][sale.menu_item_id] += metric

        results = []
        for sale_date, items in grouped.items():
            for menu_item_id, metric in items.items():
                item = menu_lookup[menu_item_id]
                results.append(
                    {
                        "sale_date": sale_date.isoformat(),
                        "menu_item_id": menu_item_id,
                        "menu_item_name": item.name,
                        "metric": metric,
                    }
                )
        return results

    @log_method("Get Top Bottom Items(Basic)")
    async def get_top_bottom_items(
        self, start_date: date, end_date: date, by_revenue=False, top=True, count=3
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        metrics = defaultdict(float)
        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue
            metric = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            metric = round(metric, 2)
            metrics[sale.menu_item_id] += metric

        sorted_items = sorted(metrics.items(), key=lambda x: x[1], reverse=top)[:count]

        results = []
        for menu_item_id, metric in sorted_items:
            item = menu_lookup[menu_item_id]
            results.append(
                {
                    "menu_item_id": menu_item_id,
                    "menu_item_name": item.name,
                    "metric": metric,
                }
            )
        return results

    @log_method("Get Sales Over Time")
    async def get_sales_over_time_by_item(
        self, start_date: date, end_date: date, by_revenue: bool = False
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        grouped = defaultdict(
            lambda: defaultdict(float)
        )  # [sale_date][menu_item_id] = value

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            date_key = sales_day(sale)
            value = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            grouped[date_key][item.menu_item_id] += value

        result = []
        for sale_date, items in grouped.items():
            for menu_item_id, value in items.items():
                result.append(
                    {
                        "date": sale_date,
                        "menu_item_id": menu_item_id,
                        "menu_item_name": menu_lookup[menu_item_id].name,
                        "value": round(value, 2),
                    }
                )

        return result

    @log_method("Get Sales Heatmap")
    async def get_sales_heatmap_data(
        self,
        start_date: date,
        end_date: date,
        by_revenue: bool = False,
        normalize: bool = False,  # NEW
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = {s.menu_item_id for s in sales}
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            m.menu_item_id: m for m in menu_items if getattr(m, "is_active", True)
        }

        per_day_total = defaultdict(float)
        per_item = defaultdict(lambda: defaultdict(float))  # [menu_item_id][date]
        per_category = defaultdict(lambda: defaultdict(float))  # [category][date]

        for s in sales:
            item = menu_lookup.get(s.menu_item_id)
            if not item:
                continue

            sale_date = sales_day(s)
            value = (
                float(s.quantity_sold) * float(item.price)
                if by_revenue
                else float(s.quantity_sold)
            )

            per_day_total[sale_date] += value
            per_item[item.menu_item_id][sale_date] += value
            per_category[item.category or "Uncategorized"][sale_date] += value

        # --- Normalize by_menu_item values ---
        normalized_per_item = defaultdict(dict)
        if normalize:
            for menu_item_id, date_map in per_item.items():
                values = list(date_map.values())
                min_val, max_val = min(values), max(values)
                range_val = max_val - min_val
                for date, val in date_map.items():
                    norm_val = (val - min_val) / range_val if range_val > 0 else 0.0
                    normalized_per_item[menu_item_id][date] = norm_val

        # --- Normalize by_category values ---
        normalized_per_category = defaultdict(dict)
        if normalize:
            for category, date_map in per_category.items():
                values = list(date_map.values())
                min_val, max_val = min(values), max(values)
                range_val = max_val - min_val
                for date, val in date_map.items():
                    norm_val = (val - min_val) / range_val if range_val > 0 else 0.0
                    normalized_per_category[category][date] = norm_val

        result = {
            "overall": [
                {"date": date, "value": round(value, 2)}
                for date, value in sorted(per_day_total.items())
            ],
            "by_menu_item": [],
            "by_category": [],
        }

        for menu_item_id, date_map in per_item.items():
            item = menu_lookup[menu_item_id]
            for date, value in date_map.items():
                entry = {
                    "menu_item_id": item.menu_item_id,
                    "menu_item_name": item.name,
                    "date": date,
                    "value": round(value, 2),
                }
                if normalize:
                    entry["normalized_value"] = round(
                        normalized_per_item[menu_item_id][date], 4
                    )
                result["by_menu_item"].append(entry)

        for category, date_map in per_category.items():
            for date, value in date_map.items():
                entry = {
                    "category": category,
                    "date": date,
                    "value": round(value, 2),
                }
                if normalize:
                    entry["normalized_value"] = round(
                        normalized_per_category[category][date], 4
                    )
                result["by_category"].append(entry)

        return result

    @log_method("Get Weekday Sales")
    async def get_weekday_sales_avg(
        self, start_date: date, end_date: date, by_revenue: bool = False
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = {s.menu_item_id for s in sales}
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            m.menu_item_id: m for m in menu_items if getattr(m, "is_active", True)
        }

        daily_totals = defaultdict(float)  # [date] = value
        weekday_totals = defaultdict(list)  # [weekday] = [values]

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            date_key = sales_day(sale)
            value = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            daily_totals[date_key] += value

        for date_key, value in daily_totals.items():
            weekday = date_key.weekday()  # 0 = Monday
            weekday_totals[weekday].append(value)

        results = []
        for weekday in range(7):
            values = weekday_totals.get(weekday, [])
            avg = sum(values) / len(values) if values else 0.0

            # Convert Python wekday Mon=0 to JS weekday Sun=0
            js_weekday = (weekday + 1) % 7

            results.append({"weekday": js_weekday, "average_value": round(avg, 2)})

        return results

    @log_method("Get Sales Channel")
    async def get_sales_channel_breakdown(
        self, start_date: date, end_date: date, by_revenue: bool = False
    ):
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = {s.menu_item_id for s in sales}
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            m.menu_item_id: m for m in menu_items if getattr(m, "is_active", True)
        }

        channel_totals = defaultdict(float)
        total_value = 0.0

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            value = (
                float(sale.quantity_sold) * float(item.price)
                if by_revenue
                else float(sale.quantity_sold)
            )
            channel_totals[sale.sales_channel] += value
            total_value += value

        results = []
        for channel, value in channel_totals.items():
            percent = (value / total_value) * 100 if total_value > 0 else 0.0
            results.append(
                {
                    "sales_channel": channel,
                    "value": round(value, 2),
                    "percent_of_total": round(percent, 2),
                }
            )

        return results

    @log_method("Calculate Recipe Cost (Full)")
    async def calculate_recipe_cost(self, menu_item_id: int) -> Decimal:
        """
        Calculate total ingredient cost for a menu item by summing costs of all
        recipe ingredients. Uses current preferred supplier prices, falling back to the first offer.
        Includes direct ingredient components only; existing units/cost policy is preserved.
        """
        # Get all recipes linked to this menu item
        recipe_ids = await self.menu_item_recipes_repo.get_recipe_ids_for_menu_item(
            menu_item_id
        )

        if not recipe_ids:
            return Decimal("0.00")

        total_cost = Decimal("0.00")

        for recipe_id in recipe_ids:
            # Get all ingredients in this recipe
            recipe_ingredients = await self.recipe_ingredients_repo.get_by_recipe_id(
                recipe_id
            )

            for ri in recipe_ingredients:
                if ri.ingredient_type != "ingredient":
                    continue  # Skip batch recipes for now (Full tier)

                ingredient_id = ri.reference_id
                quantity_used = Decimal(str(ri.quantity_used))

                # Get most recent cost from ingredient_supplier (preferred supplier)
                ingredient_suppliers = (
                    await self.ingredient_supplier_repo.get_by_ingredient_id(
                        ingredient_id
                    )
                )

                # Prefer the preferred supplier, else use first
                ingredient_cost_per_unit = Decimal("0.00")
                for ing_supp in ingredient_suppliers:
                    if ing_supp.preferred:
                        ingredient_cost_per_unit = Decimal(str(ing_supp.cost_per_unit))
                        break

                if ingredient_cost_per_unit == Decimal("0.00") and ingredient_suppliers:
                    ingredient_cost_per_unit = Decimal(
                        str(ingredient_suppliers[0].cost_per_unit)
                    )

                total_cost += quantity_used * ingredient_cost_per_unit

        return total_cost

    @log_method("Get Sales Breakdown with Cost Analysis (Full)")
    async def get_sales_breakdown_pro(
        self, start_date: date, end_date: date, by_revenue=False
    ) -> List[Dict[str, Any]]:
        """
        Enhanced sales breakdown for Full tier including:
        - Recipe cost
        - Gross margin %
        - Contribution margin ($)
        - Food cost %
        """
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        # Calculate costs for all menu items (cache them)
        cost_cache = {}
        for menu_item_id in menu_item_ids:
            cost_cache[menu_item_id] = await self.calculate_recipe_cost(menu_item_id)

        # Group by item+channel
        grouped = defaultdict(
            lambda: defaultdict(
                lambda: {
                    "quantity": 0,
                    "revenue": Decimal("0.00"),
                    "cost": Decimal("0.00"),
                }
            )
        )

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            price = Decimal(str(item.price))
            recipe_cost = cost_cache.get(sale.menu_item_id, Decimal("0.00"))
            quantity = sale.quantity_sold

            grouped[sale.menu_item_id][sale.sales_channel]["quantity"] += quantity
            grouped[sale.menu_item_id][sale.sales_channel]["revenue"] += (
                quantity * price
            )
            grouped[sale.menu_item_id][sale.sales_channel]["cost"] += (
                quantity * recipe_cost
            )

        # Calculate total for percentage
        total_metric = sum(
            sum(
                channels[ch]["revenue" if by_revenue else "quantity"] for ch in channels
            )
            for channels in grouped.values()
        ) or (Decimal("1.00") if by_revenue else 1)
        total_metric = float(total_metric)

        results = []
        for menu_item_id, channels in grouped.items():
            item = menu_lookup[menu_item_id]
            item_price = Decimal(str(item.price))
            recipe_cost = cost_cache.get(menu_item_id, Decimal("0.00"))

            for channel, data in channels.items():
                quantity = data["quantity"]
                revenue = float(data["revenue"])
                total_cost = float(data["cost"])

                metric = float(revenue) if by_revenue else float(quantity)
                contribution_margin = revenue - total_cost
                gross_margin_pct = (
                    ((item_price - recipe_cost) / item_price * 100)
                    if item_price > 0
                    else 0
                )
                food_cost_pct = (
                    (recipe_cost / item_price * 100) if item_price > 0 else 0
                )

                results.append(
                    {
                        "menu_item_id": menu_item_id,
                        "menu_item_name": item.name,
                        "category": item.category,
                        "sales_channel": channel,
                        "quantity_sold": quantity,
                        "revenue": round(revenue, 2),
                        "recipe_cost": round(float(recipe_cost), 2),
                        "total_cost": round(total_cost, 2),
                        "contribution_margin": round(contribution_margin, 2),
                        "gross_margin_pct": round(float(gross_margin_pct), 2),
                        "food_cost_pct": round(float(food_cost_pct), 2),
                        "metric": round(metric, 2),
                        "percent_of_total": round(metric / total_metric * 100, 2),
                    }
                )

        return results

    @log_method("Get Sales Over Time with Profitability (Full)")
    async def get_sales_over_time_pro(
        self, start_date: date, end_date: date, by_revenue=False
    ) -> List[Dict[str, Any]]:
        """
        Sales over time with cost and profitability metrics for Full tier.
        """
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        # Calculate costs
        cost_cache = {}
        for menu_item_id in menu_item_ids:
            cost_cache[menu_item_id] = await self.calculate_recipe_cost(menu_item_id)

        grouped = defaultdict(
            lambda: defaultdict(
                lambda: {
                    "quantity": 0,
                    "revenue": Decimal("0.00"),
                    "cost": Decimal("0.00"),
                }
            )
        )

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            price = Decimal(str(item.price))
            recipe_cost = cost_cache.get(sale.menu_item_id, Decimal("0.00"))
            quantity = sale.quantity_sold
            date_key = sales_day(sale)

            grouped[date_key][sale.menu_item_id]["quantity"] += quantity
            grouped[date_key][sale.menu_item_id]["revenue"] += quantity * price
            grouped[date_key][sale.menu_item_id]["cost"] += quantity * recipe_cost

        results = []
        for sale_date, items in grouped.items():
            for menu_item_id, data in items.items():
                item = menu_lookup[menu_item_id]
                quantity = data["quantity"]
                revenue = float(data["revenue"])
                total_cost = float(data["cost"])
                contribution_margin = revenue - total_cost

                results.append(
                    {
                        "sale_date": sale_date,
                        "menu_item_id": menu_item_id,
                        "menu_item_name": item.name,
                        "quantity": quantity,
                        "revenue": round(revenue, 2),
                        "cost": round(total_cost, 2),
                        "contribution_margin": round(contribution_margin, 2),
                        "metric": round(revenue if by_revenue else quantity, 2),
                    }
                )

        return results

    @log_method("Get Top/Bottom Items with Profitability (Full)")
    async def get_top_bottom_items_pro(
        self, start_date: date, end_date: date, by_revenue=False, top=True, count=10
    ) -> List[Dict[str, Any]]:
        """
        Top/bottom performers with profitability analysis for Full tier.
        """
        sales = await self.sale_repo.get_sales_between_dates(start_date, end_date)

        menu_item_ids = list({s.menu_item_id for s in sales})
        menu_items = await self.menu_repo.get_by_ids(menu_item_ids)
        menu_lookup = {
            item.menu_item_id: item
            for item in menu_items
            if getattr(item, "is_active", True)
        }

        # Calculate costs
        cost_cache = {}
        for menu_item_id in menu_item_ids:
            cost_cache[menu_item_id] = await self.calculate_recipe_cost(menu_item_id)

        metrics = defaultdict(
            lambda: {"quantity": 0, "revenue": Decimal("0.00"), "cost": Decimal("0.00")}
        )

        for sale in sales:
            item = menu_lookup.get(sale.menu_item_id)
            if not item:
                continue

            price = Decimal(str(item.price))
            recipe_cost = cost_cache.get(sale.menu_item_id, Decimal("0.00"))
            quantity = sale.quantity_sold

            metrics[sale.menu_item_id]["quantity"] += quantity
            metrics[sale.menu_item_id]["revenue"] += quantity * price
            metrics[sale.menu_item_id]["cost"] += quantity * recipe_cost

        # Sort by chosen metric
        sorted_items = sorted(
            metrics.items(),
            key=lambda x: float(x[1]["revenue" if by_revenue else "quantity"]),
            reverse=top,
        )[:count]

        results = []
        for menu_item_id, data in sorted_items:
            item = menu_lookup[menu_item_id]
            recipe_cost = cost_cache.get(menu_item_id, Decimal("0.00"))
            item_price = Decimal(str(item.price))

            quantity = data["quantity"]
            revenue = float(data["revenue"])
            total_cost = float(data["cost"])
            contribution_margin = revenue - total_cost

            gross_margin_pct = (
                ((item_price - recipe_cost) / item_price * 100) if item_price > 0 else 0
            )
            food_cost_pct = (recipe_cost / item_price * 100) if item_price > 0 else 0

            results.append(
                {
                    "menu_item_id": menu_item_id,
                    "menu_item_name": item.name,
                    "quantity_sold": quantity,
                    "revenue": round(revenue, 2),
                    "recipe_cost": round(float(recipe_cost), 2),
                    "total_cost": round(total_cost, 2),
                    "contribution_margin": round(contribution_margin, 2),
                    "gross_margin_pct": round(float(gross_margin_pct), 2),
                    "food_cost_pct": round(float(food_cost_pct), 2),
                    "metric": round(revenue if by_revenue else quantity, 2),
                }
            )

        return results
