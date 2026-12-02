from app.core.runtime import enabled
from app.services.forecasting.strategies import (
    prepare_sales_dataframe,
    summarize_sales_history,
    select_non_gbm_strategy,
    generate_zero_forecast,
    generate_baseline_forecast,
    generate_intermittent_forecast,
)
from app.services.forecasting.persistence_service import ForecastPersistenceService
from app.services.forecasting.serialization import build_persisted_forecast_strategy
from app.services.forecasting.training import train_calendar_model
from app.services.forecasting.features import (
    FEATURE_VERSION,
    calendar_features,
    compatible_predictors,
)
from app.utils.business_date import sales_day
from app.services.sales.observations import DemandObservations
from app.services.forecasting.snapshot import encode, restore
from app.utils.job_lock import serialized_job
from app.services.catalog.material_demand_service import MaterialDemandService
from typing import Any, Dict, List, Optional, Tuple

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

import pandas as pd

from sqlalchemy.ext.asyncio import AsyncSession

import h2o

from app.core.logging import logger
from app.services.alerts.state_service import AlertStateService
from app.repositories.forecasting.forecast_breakdown_repo import ForecastBreakdownRepository
from app.repositories.forecasting.forecast_run_ledger_repo import ForecastRunLedgerRepository
from app.repositories.forecasting.forecasts_repo import ForecastRepository
from app.repositories.catalog.ingredients_repo import IngredientRepository
from app.repositories.catalog.menu_items_repo import MenuItemRepository
from app.repositories.restaurant.restaurants_repo import RestaurantRepository
from app.repositories.sales.sales_repo import SalesRepository
from app.services.forecasting.metrics import derive_confidence_score
from app.services.forecasting.accuracy_service import ForecastAccuracyService
from app.services.forecasting.model_store import load_model
from app.utils.logger_helpers import log_method


class ForecastingEngine:
    """Coordinate one canonical forecast run for Basic and Full.

    Owns run locking, recovery and frozen outputs. Composes accuracy, model
    training, persistence and catalog/prep owners; calculators receive values.
    """

    def __init__(
        self,
        db: AsyncSession,
        restaurant_id: int,
        subscription_tier: Optional[str] = None,
    ) -> None:
        self.db = db
        self.restaurant_id = restaurant_id
        self.subscription_tier = subscription_tier

        # Core repositories
        self.sales_repo = SalesRepository(db, restaurant_id)
        self.menu_item_repo = MenuItemRepository(db, restaurant_id)
        self.ingredient_repo = IngredientRepository(db, restaurant_id)
        self.material_demand = MaterialDemandService(db, restaurant_id)

        # Forecasting + accuracy repositories
        self.forecast_repo = ForecastRepository(db, restaurant_id)
        self.forecast_breakdown_repo = ForecastBreakdownRepository(db, restaurant_id)
        self.forecast_run_ledger_repo = ForecastRunLedgerRepository(db, restaurant_id)
        self.accuracy = ForecastAccuracyService(db, restaurant_id)
        self.persistence = ForecastPersistenceService(db, restaurant_id)

        # Meta + alerts
        self.restaurant_repo = RestaurantRepository(db, restaurant_id)
        self.alert_state = AlertStateService(db, restaurant_id, subscription_tier, None)

        # Advanced pipeline state
        self.accuracy_metrics: Dict[int, Dict[str, Optional[float]]] = {}
        self.forecast_origin = None
        self.observations = None
        self.history_quality = None
        self.latest_menu_item_forecasts: Dict[
            int, Dict[str, List[Tuple[date, float]]]
        ] = {}
        self.latest_batch_breakdown: List[Dict[str, Any]] = []
        self.latest_ingredient_breakdown: List[Dict[str, Any]] = []
        self.latest_aggregated_ingredient_demand: Dict[int, Dict[str, Any]] = {}
        self.menu_item_confidence: Dict[int, Optional[float]] = {}
        self.latest_forecast_model_metadata: Dict[int, Dict[str, Any]] = {}

    # ------------------------------------------------------------------
    # Alerting & Accuracy helpers (used by advanced pipeline)
    # ------------------------------------------------------------------
    async def _raise_alert(
        self,
        alert_type: str,
        message: str,
        severity: str = "warning",
        meta: Optional[Dict[str, Any]] = None,
        employee_id: Optional[int] = None,
    ) -> None:
        await self.alert_state.create_alert(
            alert_type=alert_type, message=message, severity=severity,
            employee_id=employee_id, role="system", meta=meta or {},
        )

    async def _get_menu_item_sales_history(
        self, menu_item_id: int, lookback_days: int = 90
    ) -> List[Any]:
        sales = await self.sales_repo.get_sales_between_dates(
            start_date=(self.forecast_origin or date.today())
            - timedelta(days=lookback_days),
            end_date=(self.forecast_origin or date.today()),
        )
        return [sale for sale in sales if sale.menu_item_id == menu_item_id]

    async def select_forecast_strategy(
        self,
        menu_item_id: int,
        horizon_days: int = 14,
        *,
        model: Any | None = None,
        model_source: Optional[str] = None,
        metrics: Optional[Dict[str, Optional[float]]] = None,
        sales_history: Optional[List[Any]] = None,
    ) -> Dict[str, Any]:
        del horizon_days

        sales_history = (
            sales_history
            if sales_history is not None
            else await self._get_menu_item_sales_history(menu_item_id)
        )
        history_summary = summarize_sales_history(
            prepare_sales_dataframe(sales_history, self.forecast_origin)
        )

        if model is not None:
            return {
                "model_type_used": "gbm_primary",
                "model_source": model_source or "loaded_h2o",
                "selection_reason": "A trained H2O GBM model is available and remains the primary forecast path.",
                "metrics": metrics or {},
                "history_summary": history_summary,
            }

        strategy = select_non_gbm_strategy(
            history_summary,
            model_source=model_source,
        )
        strategy["metrics"] = metrics or {}
        strategy["history_summary"] = history_summary
        return strategy

    def _build_future_dates(self, horizon_days: int) -> List[date]:
        return [
            (self.forecast_origin or date.today()) + timedelta(days=offset + 1)
            for offset in range(horizon_days)
        ]

    async def _generate_primary_gbm_forecast(
        self,
        menu_item_id: int,
        horizon_days: int,
        *,
        model: Any | None,
        future_dates: Optional[List[date]] = None,
    ) -> List[Dict[str, Any]]:
        if model is None:
            return []

        future_dates = future_dates or self._build_future_dates(horizon_days)
        features_df = calendar_features(future_dates)

        try:
            # Calendar predictors have identical information at training and
            # every inference horizon. Observed future sales/errors/weather are
            # excluded until origin-stamped external feature snapshots exist.
            if not compatible_predictors(model):
                logger.warning(
                    "[FORECAST] Legacy model feature contract rejected for menu_item %s",
                    menu_item_id,
                )
                return []
            h2o_frame = h2o.H2OFrame(features_df)
            predictions = model.predict(h2o_frame).as_data_frame().values.flatten()
            result = [
                {
                    "forecast_date": forecast_date,
                    "predicted_quantity": max(0.0, float(prediction)),
                }
                for forecast_date, prediction in zip(future_dates, predictions)
            ]
            logger.info(
                "[FORECAST] H2O forecast for menu_item %s: %s",
                menu_item_id,
                result,
            )
            return result
        except Exception as exc:
            logger.error(
                "Error generating forecast with H2O model for %s: %s",
                menu_item_id,
                exc,
            )
            return []

    async def generate_forecast_with_metadata(
        self,
        menu_item_id: int,
        horizon_days: int = 14,
        *,
        strategy_metadata: Optional[Dict[str, Any]] = None,
        model: Any | None = None,
        sales_history: Optional[List[Any]] = None,
    ) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
        sales_history = (
            sales_history
            if sales_history is not None
            else await self._get_menu_item_sales_history(menu_item_id)
        )
        strategy = (
            dict(strategy_metadata)
            if strategy_metadata is not None
            else await self.select_forecast_strategy(
                menu_item_id,
                horizon_days=horizon_days,
                model=model,
                sales_history=sales_history,
            )
        )
        future_dates = self._build_future_dates(horizon_days)

        model_type_used = strategy.get("model_type_used")
        if model_type_used == "gbm_primary":
            forecast_rows = await self._generate_primary_gbm_forecast(
                menu_item_id,
                horizon_days,
                model=model,
                future_dates=future_dates,
            )
            if forecast_rows:
                return forecast_rows, strategy

            fallback_strategy = select_non_gbm_strategy(
                strategy.get("history_summary")
                or summarize_sales_history(
                    prepare_sales_dataframe(sales_history, self.forecast_origin)
                ),
                model_source="gbm_error_fallback",
                selection_reason="Primary H2O GBM forecasting failed, so the engine fell back to a non-GBM path.",
            )
            fallback_strategy["metrics"] = strategy.get("metrics") or {}
            fallback_strategy["history_summary"] = strategy.get(
                "history_summary"
            ) or summarize_sales_history(
                prepare_sales_dataframe(sales_history, self.forecast_origin)
            )
            strategy = fallback_strategy
            model_type_used = strategy.get("model_type_used")

        if model_type_used == "baseline":
            return (
                generate_baseline_forecast(
                    prepare_sales_dataframe(sales_history, self.forecast_origin),
                    future_dates,
                ),
                strategy,
            )

        if model_type_used == "intermittent":
            return (
                generate_intermittent_forecast(
                    prepare_sales_dataframe(sales_history, self.forecast_origin),
                    future_dates,
                ),
                strategy,
            )

        return generate_zero_forecast(future_dates), strategy

    @log_method("Should Retrain Forecast Model")
    async def should_retrain_model(
        self, menu_item_id: int, threshold_mape: float, threshold_r2: float
    ) -> bool:
        if not enabled("ENABLE_ML_MODELS"):
            return False
        model = load_model(
            self.restaurant_id,
            menu_item_id,
            as_of_date=self.forecast_origin or date.today(),
            feature_version=FEATURE_VERSION,
        )
        if model is None:
            logger.info(
                "[FORECAST] No persisted model found for menu_item %s; checking H2O availability for retraining",
                menu_item_id,
            )
            try:
                if not h2o.connection():
                    h2o.init()
                logger.info(
                    "[FORECAST] H2O available for menu_item %s; retraining is required because no model exists",
                    menu_item_id,
                )
            except Exception as exc:
                logger.warning(
                    "[FORECAST] H2O unavailable for menu_item %s; using fallback forecast instead of retraining: %s",
                    menu_item_id,
                    exc,
                )
                return False
            return True

        metrics = await self.accuracy.compute_metrics(
            menu_item_id, as_of_date=self.forecast_origin
        )
        if not metrics:
            logger.info(
                "[FORECAST] No accuracy metrics available for menu_item %s; retraining is required",
                menu_item_id,
            )
            return True

        current_mape = metrics.get("mape")
        current_r2 = metrics.get("r2")

        retrain_needed = bool(
            (current_mape is None or current_mape > threshold_mape)
            or (current_r2 is None or current_r2 < threshold_r2)
        )

        if not retrain_needed:
            logger.info(
                "[FORECAST] Reusing persisted model for menu_item %s mape=%s r2=%s thresholds=(%s,%s)",
                menu_item_id,
                current_mape,
                current_r2,
                threshold_mape,
                threshold_r2,
            )
            return False

        try:
            if not h2o.connection():
                h2o.init()
            logger.info(
                "[FORECAST] H2O available for menu_item %s; retraining triggered mape=%s r2=%s thresholds=(%s,%s)",
                menu_item_id,
                current_mape,
                current_r2,
                threshold_mape,
                threshold_r2,
            )
        except Exception as exc:
            logger.warning(
                "[FORECAST] H2O unavailable for menu_item %s; skipping retrain and reusing existing model/fallback: %s",
                menu_item_id,
                exc,
            )
            return False

        return True

    @log_method("Train Forecast Model")
    async def train_menu_item_model(self, menu_item_id, lookback_days=90):
        if not enabled("ENABLE_ML_MODELS"):
            return None, {"mape": None, "r2": None}
        feature_df = await self._build_feature_matrix(menu_item_id, lookback_days)
        if feature_df is None or feature_df.empty:
            return None, {"mape": None, "r2": None}
        return train_calendar_model(
            feature_df,
            restaurant_id=self.restaurant_id,
            menu_item_id=menu_item_id,
            as_of_date=self.forecast_origin or date.today(),
        )

    @log_method("Build Feature Matrix (Advanced)")
    async def _build_feature_matrix(
        self, menu_item_id: int, lookback_days: int = 90
    ) -> pd.DataFrame:
        sales = await self.sales_repo.get_sales_between_dates(
            start_date=(self.forecast_origin or date.today())
            - timedelta(days=lookback_days),
            end_date=(self.forecast_origin or date.today()),
        )
        item_sales = [s for s in sales if s.menu_item_id == menu_item_id]
        if not item_sales:
            return pd.DataFrame()

        frame = prepare_sales_dataframe(item_sales, self.forecast_origin)
        daily = frame.reset_index().rename(columns={"index": "date"})
        if self.observations is not None:
            daily = daily[
                daily["date"].apply(
                    lambda day: self.observations.status(day.date())
                    in {"complete", "closed"}
                )
            ]
        return daily

    # ------------------------------------------------------------------
    # Material aggregation and persisted-run recovery
    # ------------------------------------------------------------------

    async def aggregate_ingredient_demand_for_reorder(
        self, forecast_breakdown: List[Dict[str, Any]], days: int
    ) -> Dict[int, Dict[str, Any]]:
        today = self.forecast_origin or date.today()
        cutoff_date = today + timedelta(days=days)

        aggregated: Dict[int, Dict[str, Any]] = defaultdict(
            lambda: {"total_quantity": Decimal(0), "unit": None, "daily_breakdown": []}
        )

        for entry in forecast_breakdown:
            forecast_date = entry["forecast_date"]
            if forecast_date > cutoff_date:
                continue

            ingredient_id = entry["ingredient_id"]
            qty = Decimal(entry["quantity"])

            aggregated[ingredient_id]["total_quantity"] += qty
            aggregated[ingredient_id]["daily_breakdown"].append((forecast_date, qty))

        for payload in aggregated.values():
            daily = defaultdict(Decimal)
            for day, quantity in payload["daily_breakdown"]:
                daily[day] += quantity
            payload["daily_breakdown"] = sorted(daily.items())

        for ingredient_id in aggregated:
            ingredient = await self.ingredient_repo.get_by_id(ingredient_id)
            aggregated[ingredient_id]["unit"] = ingredient.unit or "count"

        return aggregated

    async def _recover_persisted_aggregated_forecast(
        self,
        forecast_date: date,
        horizon_days: int,
        reorder_horizon_days: int,
    ) -> Dict[int, Dict[str, Any]]:
        end_date = forecast_date + timedelta(days=max(horizon_days - 1, 0))
        rows = await self.forecast_breakdown_repo.get_latest_by_date_range(
            start_date=forecast_date,
            end_date=end_date,
        )
        if not rows:
            return {}

        menu_item_forecast: Dict[int, Dict[str, Any]] = defaultdict(
            lambda: {"daily_breakdown": []}
        )
        for row in rows:
            menu_item_forecast[row.menu_item_id]["daily_breakdown"].append(
                (row.forecast_date, row.forecasted_quantity)
            )

        for data in menu_item_forecast.values():
            data["daily_breakdown"].sort(key=lambda item: item[0])

        for menu_item_id, data in menu_item_forecast.items():
            latest_forecast = await self.forecast_repo.get_latest_forecast_for_item(
                menu_item_id
            )
            if not latest_forecast:
                continue

            confidence_score = getattr(latest_forecast, "confidence_score", None)
            if confidence_score is not None:
                data["confidence_score"] = float(confidence_score)
                self.menu_item_confidence[menu_item_id] = float(confidence_score)

            strategy_metadata = build_persisted_forecast_strategy(latest_forecast)
            if strategy_metadata:
                data["forecast_strategy"] = strategy_metadata
                self.latest_forecast_model_metadata[menu_item_id] = strategy_metadata

        batch_data = await self.material_demand.generate_batch_recipe_breakdown(
            menu_item_forecast
        )
        ingredient_data = await self.material_demand.generate_ingredient_breakdown(
            convert_forecast_dict_to_list(menu_item_forecast),
            batch_data,
        )
        aggregated = await self.aggregate_ingredient_demand_for_reorder(
            ingredient_data,
            reorder_horizon_days,
        )

        self.latest_menu_item_forecasts = dict(menu_item_forecast)
        self.latest_batch_breakdown = batch_data
        self.latest_ingredient_breakdown = ingredient_data
        self.latest_aggregated_ingredient_demand = aggregated
        return aggregated

    async def _reset_ledger_for_rerun(self, ledger: Any) -> None:
        ledger.running = False
        ledger.finalized = False
        ledger.accuracy_evaluated = False
        ledger.daily_accuracy_evaluated = False
        ledger.forecasts_generated = False
        ledger.batch_breakdown_calculated = False
        ledger.ingredient_breakdown_calculated = False
        ledger.menu_items_processed = 0
        ledger.menu_items_total = 0
        ledger.current_step = None
        ledger.started_at = None
        ledger.finished_at = None
        ledger.durations = {}
        ledger.errors = []
        await self.db.flush()

    @log_method("Run Forecasting Pipeline (Advanced)")
    @serialized_job("forecast")
    async def run_forecasting_pipeline(
        self,
        forecast_date: Optional[date] = None,
        horizon_days: int = 30,
        reorder_horizon_days: int = 30,
        threshold_mape: float = 0.20,
        threshold_r2: float = 0.70,
        commit: bool = True,
    ) -> Dict[int, Dict[str, Any]]:
        forecast_date = forecast_date or date.today()
        horizon_days = max(horizon_days, reorder_horizon_days)
        self.forecast_origin = forecast_date
        stage_start_time = datetime.utcnow()

        # Get or create ledger for this run
        ledger = await self.forecast_run_ledger_repo.get_or_create(forecast_date)

        # Holding the connection-owned lock proves any prior running flag is stale.
        ledger.running = False
        ledger.errors = []
        snapshot = getattr(ledger, "result_snapshot", None)
        if (
            ledger.finalized
            and isinstance(snapshot, dict)
            and snapshot.get("version") == 1
        ):
            restored = restore(snapshot)
            if (
                restored.get("horizon_days") != horizon_days
                or restored.get("reorder_horizon_days") != reorder_horizon_days
            ):
                raise ValueError(
                    "Forecast snapshot horizon differs; explicitly regenerate this run"
                )
            self.latest_menu_item_forecasts = restored["menus"]
            self.latest_batch_breakdown = restored["batches"]
            self.latest_ingredient_breakdown = restored["ingredients"]
            self.latest_material_plan = restored.get("material_plan", {})
            self.latest_aggregated_ingredient_demand = restored["aggregated"]
            return restored["aggregated"]

        if ledger.finalized or ledger.forecasts_generated:
            await self._reset_ledger_for_rerun(ledger)

        try:
            # Mark as running
            await self.forecast_run_ledger_repo.mark_running(ledger)
            logger.info(
                "[FORECAST] Starting pipeline for restaurant %s on %s",
                self.restaurant_id,
                forecast_date,
            )

            self.observations = await DemandObservations.load(
                self.db, self.restaurant_id
            )
            # Validate sales data exists
            sales_exist = await self.sales_repo.sales_exist_for_dates([forecast_date])
            if not sales_exist and self.observations.status(forecast_date) not in {
                "complete",
                "closed",
            }:
                message = f"No sales data found for {forecast_date} for restaurant {self.restaurant_id}"
                await self._raise_alert(
                    alert_type="MissingSalesData",
                    message=message,
                    severity="urgent",
                )
                logger.error("[FORECAST] %s", message)
                await self.forecast_run_ledger_repo.record_error(
                    ledger, "validation", message
                )
                ledger.running = False
                if commit:
                    await self.db.commit()
                raise ValueError(message)

            # Stage 1: Evaluate accuracy (skip if already done)
            if not ledger.accuracy_evaluated:
                stage_start = datetime.utcnow()
                await self.accuracy.evaluate_and_record_accuracy(forecast_date)
                duration_ms = int(
                    (datetime.utcnow() - stage_start).total_seconds() * 1000
                )
                await self.forecast_run_ledger_repo.mark_stage_complete(
                    ledger, "accuracy_evaluated", duration_ms
                )
                await self.db.flush()
                logger.info(
                    "[FORECAST] Accuracy evaluation completed in %dms", duration_ms
                )

            # Stage 2: Evaluate daily accuracy (skip if already done)
            if not ledger.daily_accuracy_evaluated:
                stage_start = datetime.utcnow()
                await self.accuracy.evaluate_and_record_daily_forecast_accuracy(
                    forecast_date
                )
                duration_ms = int(
                    (datetime.utcnow() - stage_start).total_seconds() * 1000
                )
                await self.forecast_run_ledger_repo.mark_stage_complete(
                    ledger, "daily_accuracy_evaluated", duration_ms
                )
                await self.db.flush()
                logger.info(
                    "[FORECAST] Daily accuracy evaluation completed in %dms",
                    duration_ms,
                )

            # Stage 3: Generate forecasts (skip if already done)
            menu_item_forecast: Dict[int, Dict[str, Any]] = {}

            stage_start = datetime.utcnow()

            menu_items = await self.menu_item_repo.get_active_menu_items()
            if not menu_items:
                logger.warning(
                    "[FORECAST] No active menu items found for restaurant %s",
                    self.restaurant_id,
                )
                raise ValueError("No active menu items found")

            # Update total count
            await self.forecast_run_ledger_repo.update_progress(
                ledger, 0, len(menu_items)
            )
            await self.db.flush()

            for idx, item in enumerate(menu_items):
                menu_item_id = item.menu_item_id
                retrain = await self.should_retrain_model(
                    menu_item_id, threshold_mape, threshold_r2
                )
                logger.info(
                    "[FORECAST] Menu item %s retrain_decision=%s",
                    menu_item_id,
                    retrain,
                )

                if retrain:
                    model, metrics = await self.train_menu_item_model(menu_item_id)
                    self.accuracy_metrics[menu_item_id] = metrics or {}
                    model_source = (
                        "trained_h2o"
                        if model is not None
                        else "fallback_after_failed_train"
                    )
                    logger.info(
                        "[FORECAST] Menu item %s model_source=%s metrics=%s",
                        menu_item_id,
                        model_source,
                        self.accuracy_metrics[menu_item_id],
                    )
                else:
                    model = load_model(
                        self.restaurant_id,
                        menu_item_id,
                        as_of_date=self.forecast_origin or date.today(),
                        feature_version=FEATURE_VERSION,
                    )
                    metrics = await self.accuracy.compute_metrics(
                        menu_item_id, as_of_date=self.forecast_origin
                    )
                    self.accuracy_metrics[menu_item_id] = metrics or {}
                    model_source = (
                        "loaded_h2o" if model is not None else "fallback_without_model"
                    )
                    logger.info(
                        "[FORECAST] Menu item %s model_source=%s metrics=%s",
                        menu_item_id,
                        model_source,
                        self.accuracy_metrics[menu_item_id],
                    )

                sales_history = await self._get_menu_item_sales_history(menu_item_id)
                strategy_metadata = await self.select_forecast_strategy(
                    menu_item_id,
                    horizon_days=horizon_days,
                    model=model,
                    model_source=model_source,
                    metrics=self.accuracy_metrics.get(menu_item_id),
                    sales_history=sales_history,
                )
                forecast_rows, strategy_metadata = (
                    await self.generate_forecast_with_metadata(
                        menu_item_id,
                        horizon_days=horizon_days,
                        strategy_metadata=strategy_metadata,
                        model=model,
                        sales_history=sales_history,
                    )
                )
                if not forecast_rows:
                    raise ValueError(
                        f"No usable forecast for active menu item {menu_item_id}"
                    )

                confidence_score = derive_confidence_score(
                    self.accuracy_metrics.get(menu_item_id)
                )
                self.menu_item_confidence[menu_item_id] = confidence_score
                strategy_metadata = dict(strategy_metadata)
                strategy_metadata["confidence_score"] = confidence_score
                strategy_metadata["feature_contract"] = "calendar_v1"
                strategy_metadata["forecast_origin"] = forecast_date.isoformat()
                first_observed = min(
                    (sales_day(sale) for sale in sales_history), default=forecast_date
                )
                quality = self.observations.quality(first_observed, forecast_date)
                strategy_metadata["history_quality"] = quality
                self.latest_forecast_model_metadata[menu_item_id] = strategy_metadata

                logger.info(
                    "[FORECAST] Menu item %s strategy=%s model_source=%s reason=%s",
                    menu_item_id,
                    strategy_metadata.get("model_type_used"),
                    strategy_metadata.get("model_source"),
                    strategy_metadata.get("selection_reason"),
                )

                persisted_header = await self.persistence.write_forecast_results(
                    menu_item_id,
                    forecast_rows,
                    confidence_score,
                    strategy_metadata,
                )

                menu_item_forecast[menu_item_id] = {
                    **(persisted_header or {}),
                    "daily_breakdown": [
                        (row["forecast_date"], row["predicted_quantity"])
                        for row in forecast_rows
                    ],
                    "confidence_score": confidence_score,
                    "forecast_strategy": strategy_metadata,
                }

                # Update progress
                await self.forecast_run_ledger_repo.update_progress(
                    ledger, idx + 1, len(menu_items)
                )
                await self.db.flush()

            duration_ms = int((datetime.utcnow() - stage_start).total_seconds() * 1000)
            await self.forecast_run_ledger_repo.mark_stage_complete(
                ledger, "forecasts_generated", duration_ms
            )
            await self.db.flush()
            logger.info("[FORECAST] Forecast generation completed in %dms", duration_ms)

            if not menu_item_forecast:
                logger.warning(
                    "[FORECAST] No forecasts generated for restaurant %s",
                    self.restaurant_id,
                )
                raise ValueError("No usable forecasts were generated")

            # Stage 4: Generate batch breakdown (skip if already done)
            batch_data = []
            stage_start = datetime.utcnow()
            batch_data = await self.material_demand.generate_batch_recipe_breakdown(
                menu_item_forecast
            )
            self.latest_batch_breakdown = batch_data
            duration_ms = int((datetime.utcnow() - stage_start).total_seconds() * 1000)
            await self.forecast_run_ledger_repo.mark_stage_complete(
                ledger, "batch_breakdown_calculated", duration_ms
            )
            await self.db.flush()
            logger.info("[FORECAST] Batch breakdown completed in %dms", duration_ms)

            # Stage 5: Generate ingredient breakdown (skip if already done)
            ingredient_data = []
            aggregated = {}
            stage_start = datetime.utcnow()
            flat_forecast_list = convert_forecast_dict_to_list(menu_item_forecast)
            direct_ingredients = (
                await self.material_demand.generate_ingredient_breakdown(
                    flat_forecast_list, []
                )
            )
            from app.services.prep.planning_service import PrepPlanningService

            material_plan = await PrepPlanningService(
                self.db, self.restaurant_id
            ).build(batch_data, direct_ingredients)
            self.latest_material_plan = material_plan
            ingredient_data = material_plan["ingredients"]
            aggregated = await self.aggregate_ingredient_demand_for_reorder(
                ingredient_data, reorder_horizon_days
            )
            self.latest_ingredient_breakdown = ingredient_data
            self.latest_aggregated_ingredient_demand = aggregated
            duration_ms = int((datetime.utcnow() - stage_start).total_seconds() * 1000)
            await self.forecast_run_ledger_repo.mark_stage_complete(
                ledger, "ingredient_breakdown_calculated", duration_ms
            )
            await self.db.flush()
            logger.info(
                "[FORECAST] Ingredient breakdown completed in %dms", duration_ms
            )

            if ledger.errors:
                raise ValueError(
                    "One or more forecast items failed; inspect the run errors before retrying"
                )

            # The persisted outputs freeze quantities, units, recipe expansion and model metadata.
            ledger.result_snapshot = encode(
                {
                    "version": 1,
                    "run_date": forecast_date,
                    "horizon_days": horizon_days,
                    "reorder_horizon_days": reorder_horizon_days,
                    "menus": menu_item_forecast,
                    "batches": batch_data,
                    "ingredients": ingredient_data,
                    "aggregated": aggregated,
                    "material_plan": material_plan,
                    "history_quality": {
                        "review_required": any(
                            data["forecast_strategy"]
                            .get("history_quality", {})
                            .get("review_required", False)
                            for data in menu_item_forecast.values()
                        ),
                        "items": {
                            item_id: data["forecast_strategy"].get("history_quality")
                            for item_id, data in menu_item_forecast.items()
                        },
                    },
                }
            )
            self.latest_menu_item_forecasts = menu_item_forecast
            await self.forecast_run_ledger_repo.finalize(ledger)
            if commit:
                await self.db.commit()

            total_duration_ms = int(
                (datetime.utcnow() - stage_start_time).total_seconds() * 1000
            )
            logger.info(
                "[FORECAST] Pipeline completed for %s on %s in %dms",
                self.restaurant_id,
                forecast_date,
                total_duration_ms,
            )

            return aggregated

        except Exception as e:
            # Rollback on error and record in ledger
            await self.db.rollback()
            error_message = f"Pipeline failed: {str(e)}"
            logger.exception("[FORECAST] %s", error_message)

            try:
                ledger = await self.forecast_run_ledger_repo.get_or_create(
                    forecast_date
                )
                await self.forecast_run_ledger_repo.record_error(
                    ledger, "pipeline_execution", error_message
                )
                ledger.running = False
                ledger.finalized = False
                if commit:
                    await self.db.commit()
            except Exception as ledger_error:
                logger.exception(
                    "[FORECAST] Failed to record error in ledger: %s", ledger_error
                )

            raise


def convert_forecast_dict_to_list(
    forecast_dict: Dict[int, Dict[str, Any]],
) -> List[Dict[str, Any]]:
    flat: List[Dict[str, Any]] = []
    for menu_item_id, data in forecast_dict.items():
        for forecast_date, qty in data.get("daily_breakdown", []):
            flat.append(
                {
                    "menu_item_id": menu_item_id,
                    "forecast_date": forecast_date,
                    "predicted_quantity": qty,
                }
            )
    return flat
