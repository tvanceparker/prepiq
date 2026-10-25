import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
import { sidebarDataByTier } from './sidebarData';

export type AppStackParamList = {
  'dashboard_daily-overview': { refresh?: boolean; toast?: string } | undefined;
  dashboard_alerts: undefined;
  'dashboard_eod-summary': undefined;
  'dashboard_menu-item-entry': undefined;
  'dashboard_quick-analytics': undefined;
  sales_upcoming: undefined;
  'sales_forecast-accuracy': undefined;
  sales_patterns: undefined;
  sales_explorer: undefined;
  'sales_menu-mix': undefined;
  'sales_upload-wizard': undefined;
  inventory_table:
    | {
        focusReview?: {
          alertId?: number | null;
          ingredientId?: number | null;
          batchRecipeId?: number | null;
        };
      }
    | undefined;
  'inventory_stock-movements': undefined;
  inventory_pos: undefined;
  'inventory_purchase-orders': undefined;
  inventory_suppliers: undefined;
  menu_builder: undefined;
  'menu_recipe-editor': undefined;
  'menu_prep-batches': undefined;
  'menu_ingredient-costing': undefined;
  prep_schedule: undefined;
  'prep_waste-logs': undefined;
  prep_logs: undefined;
  'prep_batch-recipes': undefined;
  'admin_tenant-info': undefined;
  admin_users: undefined;
  'analytics_ingredient-trends': undefined;
  'analytics_dish-profitability': undefined;
  analytics_waste: undefined;
  analytics_insights: undefined;
  settings_restaurant: undefined;
  'settings_account-settings': undefined;
  settings_integrations: undefined;
};

export type AppRouteName = keyof AppStackParamList;

export function screenNameFromPath(path: string) {
  return path.replace(/^\//, '').replace(/\//g, '_');
}

export function availableScreenNames(tier: unknown): Set<string> {
  const normalized = normalizeSubscriptionTier(tier) || 'basic';
  const names = new Set(
    sidebarDataByTier[normalized].flatMap(section =>
      section.children.map(child => screenNameFromPath(child.path))
    )
  );
  names.add('sales_upload-wizard');
  // Alerts and EOD link here for count repairs on both tiers.
  names.add('inventory_table');
  if (normalized === 'full') names.add('inventory_pos');
  return names;
}
