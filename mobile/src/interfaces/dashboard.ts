// Frontend interfaces mirroring backend Pydantic DTOs (app/schemas/dashboard_dto.py)
// Frontend interfaces mirroring backend Pydantic DTOs (app/schemas/dashboard_dto.py)
export interface MenuItemDTO {
  menu_item_id: number;
  name: string;
  category?: string | null;
  price: number;
  is_active: boolean;
}
export interface SalesEntryInDTO {
  menu_item_id: number;
  quantity_sold: number;
  sales_channel?: string | null;
}
export interface EodSalesEntriesInDTO {
  sale_date: string; // YYYY-MM-DD
  entries: SalesEntryInDTO[];
  overwrite?: boolean;
}
export interface SalesConflictOutDTO {
  sale_date: string;
  // conflicts map: channel -> count. The backend may use `null` for unspecified channel
  // serialized as the string 'null' in JSON keys; we model keys as strings here.
  conflicts: Record<string, number>;
}
export interface ForecastedSalesBasicDTO {
  forecasted_quantity: number;
  forecasted_revenue: number;
}
export interface TopForecastedItemDTO {
  menu_item_id: number;
  name: string;
  forecasted_quantity: number;
}
export interface AccuracyBasicOutDTO {
  accuracy_percent?: number | null;
  note: string;
}
export interface SaleOutDTO {
  sale_id: number;
  menu_item_id: number;
  quantity_sold: number;
  sales_channel?: string | null;
  sale_timestamp?: string | null;
}
export interface SalesUploadRowErrorDTO {
  row_number: number;
  code: string;
  message: string;
  row_data: Record<string, unknown>;
}
export interface SalesUploadResponseDTO {
  import_id: string;
  source: string;
  overwrite: boolean;
  attempted_rows: number;
  inserted_rows: number;
  skipped_rows: number;
  duplicate_rows: number;
  overwritten_rows: number;
  sale_dates: string[];
  channels: Array<string | null>;
  row_errors: SalesUploadRowErrorDTO[];
  message: string;
  data: SaleOutDTO[];
}
export interface DailyOverviewDTO {
  forecasted_sales_today?: ForecastedSalesBasicDTO | null;
  top_5_items_today: TopForecastedItemDTO[];
  accuracy_yesterday?: AccuracyBasicOutDTO | null;
}
// Alerts UI interfaces (used by AlertsFeed components/hooks)
export interface AlertMeta {
  [key: string]: any;
}
export interface AlertItem {
  alert_id: number | string;
  alert_type: string;
  severity: string;
  message: string;
  employee_id?: number | null;
  role?: string | null;
  status?: string;
  is_acknowledged?: boolean;
  meta?: AlertMeta | null;
}
// no default export; import named interfaces where needed

export interface FullDailyOverviewDTO extends DailyOverviewDTO {
  inventory_summary: {
    total_ingredients: number;
    critical_stock: number;
    low_stock: number;
    healthy_stock: number;
    total_value: number;
  };
  inventory_alerts: {
    ingredient_id: number;
    ingredient_name: string;
    current_quantity: number;
    unit: string;
    reorder_point: number;
    status: string;
  }[];
  prep_tasks_today: {
    batch_recipe_id: number;
    batch_recipe_name: string;
    scheduled_quantity: number;
    completed_quantity: number;
    prep_date: string;
    status: string;
  }[];
  batch_recipe_summary: {
    total_batches: number;
    completed_today: number;
    pending_today: number;
    avg_completion_rate: number;
  };
  menu_performance_today: {
    menu_item_id: number;
    name: string;
    category: string | null;
    sales_today: number;
    revenue_today: number;
    forecast_today: number;
    variance: number;
  }[];
  expected_deliveries_today: {
    order_id: number;
    supplier_name: string;
    expected_delivery_date: string;
    status: string;
    total_items: number;
    total_order_price: number;
  }[];
  total_recipes: number;
  active_menu_items: number;
  staff_scheduled_today: number;
}
export interface QuickAnalyticsDTO {
  summary: {
    total_sales: number;
    total_orders: number;
    avg_order_value: number;
    total_customers: number;
    wow_sales_change: number;
    wow_orders_change: number;
    wow_avg_change: number;
    wow_customers_change: number;
  };
  daily_sales: { date: string; sales: number; orders: number; customers: number }[];
  top_items: { name: string; units: number; revenue: number; trend: string; change: number }[];
  bottom_items: QuickAnalyticsDTO['top_items'];
  hourly_pattern: number[];
}
