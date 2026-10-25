import { createNativeStackNavigator } from '@react-navigation/native-stack';
import React, { useContext } from 'react';
import AppLayout from '../components/AppLayout';
// Dashboard
import AlertsFeed from '../pages/dashboard/AlertsFeed';
import DailyOverview from '../pages/dashboard/DailyOverview';
import EodSummary from '../pages/dashboard/EodSummary';
import MenuItemQuickEntry from '../pages/dashboard/MenuItemQuickEntry';
import QuickAnalytics from '../pages/dashboard/QuickAnalytics';
// Sales
import SalesUploadWizard from '../pages/dashboard/components/SalesUploadWizard';
import ForecastAccuracy from '../pages/sales/ForecastAccuracy';
import MenuMixInsights from '../pages/sales/MenuMixInsights';
import SalesExplorer from '../pages/sales/SalesExplorer';
import SalesPatterns from '../pages/sales/SalesPatterns';
import UpcomingForecast from '../pages/sales/UpcomingForecast';
// Settings
import AccountSettings from '../pages/settings/AccountSettings';
import RestaurantSettings from '../pages/settings/RestaurantSettings';
// Admin
import TenantInfo from '../pages/admin/TenantInfo';
import UserManagement from '../pages/admin/UserManagement';
// Analytics
import { AuthContext } from '../contexts/AuthContext';
import DishProfitability from '../pages/analytics/DishProfitability';
import IngredientTrends from '../pages/analytics/IngredientTrends';
import InsightsOptimization from '../pages/analytics/InsightsOptimization';
import WasteDashboard from '../pages/analytics/WasteDashboard';
import { normalizeSubscriptionTier } from '../utils/subscriptionTier';
import { AppRouteName, AppStackParamList, availableScreenNames } from './routePolicy';
// Inventory
import { InventoryList, PurchaseOrders, StockMovements, Suppliers } from '../pages/inventory';
// Menu
import { IngredientCatalog, MenuBuilder, PrepBatches, RecipeEditor } from '../pages/menu';
// Prep
import { BatchRecipes, PrepLogs, PrepSchedule, WasteLogs } from '../pages/prep';
// Settings extras
import IntegrationSettings from '../pages/settings/IntegrationSettings';

const Stack = createNativeStackNavigator<AppStackParamList>();

const routeComponents: Record<AppRouteName, React.ComponentType<any>> = {
  // Dashboard
  'dashboard_daily-overview': DailyOverview,
  dashboard_alerts: AlertsFeed,
  'dashboard_eod-summary': EodSummary,
  'dashboard_menu-item-entry': MenuItemQuickEntry,
  'dashboard_quick-analytics': QuickAnalytics,
  // Sales pages
  sales_upcoming: UpcomingForecast,
  'sales_forecast-accuracy': ForecastAccuracy,
  sales_patterns: SalesPatterns,
  sales_explorer: SalesExplorer,
  'sales_menu-mix': MenuMixInsights,
  'sales_upload-wizard': SalesUploadWizard,
  // Inventory pages
  inventory_table: InventoryList,
  'inventory_stock-movements': StockMovements,
  inventory_pos: PurchaseOrders,
  'inventory_purchase-orders': PurchaseOrders,
  inventory_suppliers: Suppliers,
  // Menu pages
  menu_builder: MenuBuilder,
  'menu_recipe-editor': RecipeEditor,
  'menu_prep-batches': PrepBatches,
  'menu_ingredient-costing': IngredientCatalog,
  // Prep pages
  prep_schedule: PrepSchedule,
  'prep_waste-logs': WasteLogs,
  prep_logs: PrepLogs,
  'prep_batch-recipes': BatchRecipes,
  // Admin pages
  'admin_tenant-info': TenantInfo,
  admin_users: UserManagement,
  // Analytics pages
  'analytics_ingredient-trends': IngredientTrends,
  'analytics_dish-profitability': DishProfitability,
  analytics_waste: WasteDashboard,
  analytics_insights: InsightsOptimization,
  // Settings pages
  settings_restaurant: RestaurantSettings,
  'settings_account-settings': AccountSettings,
  settings_integrations: IntegrationSettings,
};

function withAppLayout(Component: React.ComponentType<any>) {
  return function AppScreen(props: any) {
    return (
      <AppLayout>
        <Component {...props} />
      </AppLayout>
    );
  };
}

// Component identities remain stable across auth/context rerenders.
const screens = (Object.entries(routeComponents) as [AppRouteName, React.ComponentType<any>][]).map(
  ([name, Component]) => ({ name, component: withAppLayout(Component) })
);

export function AppRoutes() {
  const { tier } = useContext(AuthContext);
  const normalizedTier = normalizeSubscriptionTier(tier) || 'basic';
  const available = availableScreenNames(normalizedTier);
  return (
    <Stack.Navigator
      key={normalizedTier}
      initialRouteName="dashboard_daily-overview"
      screenOptions={{ headerShown: false }}
    >
      {screens
        .filter(screen => available.has(screen.name))
        .map(screen => (
          <Stack.Screen key={screen.name} name={screen.name} component={screen.component} />
        ))}
    </Stack.Navigator>
  );
}
