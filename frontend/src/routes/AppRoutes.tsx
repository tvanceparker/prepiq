// src/routes/AppRoutes.tsx
import React from 'react';
import { Routes, Route, Navigate, Link } from 'react-router-dom';
import ProtectedRoute from '../components/ProtectedRoute';
import { Workspace, WorkspaceHeader, Panel } from '../ui/workspace';
import { Notice } from '../ui/controls';
import TierGatedRoute from '../components/TierGatedRoute';

//Login
const Login = React.lazy(() => import('../pages/auth/Login'));
const DemoEntry = React.lazy(() => import('../pages/auth/DemoEntry'));

// Dashboard
const DailyOverview = React.lazy(() => import('../pages/dashboard/DailyOverview'));
const AlertsFeed = React.lazy(() => import('../pages/dashboard/AlertsFeed'));
const EodSummary = React.lazy(() => import('../pages/dashboard/EodSummary'));
const QuickAnalytics = React.lazy(() => import('../pages/dashboard/QuickAnalytics'));
const MenuItemQuickEntry = React.lazy(() => import('../pages/dashboard/MenuItemQuickEntry'));

// Sales
const ForecastAccuracy = React.lazy(() => import('../pages/sales/ForecastAccuracy'));
const MenuMixInsights = React.lazy(() => import('../pages/sales/MenuMixInsights'));
const SalesPatterns = React.lazy(() => import('../pages/sales/SalesPatterns'));
const SalesExplorer = React.lazy(() => import('../pages/sales/SalesExplorer'));
const UpcomingForecast = React.lazy(() => import('../pages/sales/UpcomingForecast'));

// Menu
const MenuBuilder = React.lazy(() => import('../pages/menu/MenuBuilder'));
const RecipeEditor = React.lazy(() => import('../pages/menu/RecipeEditor'));
const PrepBatches = React.lazy(() => import('../pages/menu/PrepBatches'));

// Inventory
const InventoryTable = React.lazy(() => import('../pages/inventory/InventoryTable'));
const StockMovements = React.lazy(() => import('../pages/inventory/StockMovements'));
const POs = React.lazy(() => import('../pages/inventory/PurchaseOrders'));
const IngredientCatalog = React.lazy(() => import('../pages/inventory/IngredientCatalog'));
const Suppliers = React.lazy(() => import('../pages/inventory/Suppliers'));

// Analytics
const IngredientTrends = React.lazy(() => import('../pages/analytics/IngredientTrends'));
const DishProfitability = React.lazy(() => import('../pages/analytics/DishProfitability'));
const WasteDashboard = React.lazy(() => import('../pages/analytics/WasteDashboard'));
const InsightsOptimization = React.lazy(() => import('../pages/analytics/InsightsOptimization'));

// Prep
const PrepSchedule = React.lazy(() => import('../pages/prep/PrepSchedule'));
const BatchRecipes = React.lazy(() => import('../pages/prep/BatchRecipes'));
const PrepLogs = React.lazy(() => import('../pages/prep/PrepLogs'));
const PrepWasteLogs = React.lazy(() => import('../pages/prep/PrepWasteLogs'));

// Admin
const TenantInfo = React.lazy(() => import('../pages/admin/TenantInfo'));
const UserManagement = React.lazy(() => import('../pages/admin/UserManagement'));

// Settings
const RestaurantSettings = React.lazy(() => import('../pages/settings/RestaurantSettings'));
const IntegrationSettings = React.lazy(() => import('../pages/settings/IntegrationSettings'));
const POSCallback = React.lazy(() => import('../pages/settings/POSCallback'));
const AccountSettings = React.lazy(() => import('../pages/settings/AccountSettings'));

export default function AppRoutes(): JSX.Element {
  return (
    <React.Suspense
      fallback={
        <Workspace>
          <Notice>Loading page…</Notice>
        </Workspace>
      }
    >
      <Routes>
        {/* Public Routes */}
        <Route path="/login" element={<Login />} />
        <Route path="/demo" element={<DemoEntry />} />

        {/* Protected Routes */}
        <Route element={<ProtectedRoute />}>
          <Route path="/" element={<Navigate to="/dashboard/daily-overview" replace />} />
          <Route
            path="*"
            element={
              <Workspace>
                <WorkspaceHeader title="404 - Page Not Found" />
                <Panel>
                  <p>This page is not available.</p>
                  <Link to="/dashboard/daily-overview">Return to daily overview</Link>
                </Panel>
              </Workspace>
            }
          />

          {/* Dashboard */}
          <Route path="/dashboard/daily-overview" element={<DailyOverview />} />
          <Route path="/dashboard/alerts" element={<AlertsFeed />} />
          <Route path="/dashboard/eod-summary" element={<EodSummary />} />
          <Route path="/dashboard/quick-analytics" element={<QuickAnalytics />} />
          <Route path="/dashboard/menu-item-entry" element={<MenuItemQuickEntry />} />

          {/* Sales */}
          <Route path="/sales/forecast-accuracy" element={<ForecastAccuracy />} />
          <Route path="/sales/menu-mix" element={<MenuMixInsights />} />
          <Route path="/sales/patterns" element={<SalesPatterns />} />
          <Route path="/sales/explorer" element={<SalesExplorer />} />
          <Route path="/sales/upcoming" element={<UpcomingForecast />} />

          {/* Menu */}
          <Route path="/menu/builder" element={<MenuBuilder />} />
          <Route path="/menu/recipe-editor" element={<RecipeEditor />} />

          <Route path="/menu/prep-batches" element={<PrepBatches />} />

          {/* Inventory */}
          <Route path="/inventory/table" element={<InventoryTable />} />

          {/* Stock Movements - Full Tier Only */}
          <Route element={<TierGatedRoute requiredTiers={['full']} />}>
            <Route path="/inventory/stock-movements" element={<StockMovements />} />
          </Route>

          <Route
            path="/inventory/pos"
            element={<Navigate to="/inventory/purchase-orders" replace />}
          />
          <Route path="/inventory/purchase-orders" element={<POs />} />
          <Route path="/menu/ingredient-costing" element={<IngredientCatalog />} />
          <Route path="/inventory/suppliers" element={<Suppliers />} />

          {/* Analytics */}
          <Route path="/analytics/ingredient-trends" element={<IngredientTrends />} />
          <Route path="/analytics/dish-profitability" element={<DishProfitability />} />
          <Route path="/analytics/waste" element={<WasteDashboard />} />
          <Route path="/analytics/insights" element={<InsightsOptimization />} />

          {/* Prep */}
          <Route path="/prep/schedule" element={<PrepSchedule />} />
          <Route path="/prep/batch-recipes" element={<BatchRecipes />} />
          <Route path="/prep/logs" element={<PrepLogs />} />
          <Route path="/prep/waste-logs" element={<PrepWasteLogs />} />

          {/* Admin */}
          <Route path="/admin/tenant-info" element={<TenantInfo />} />
          <Route path="/admin/users" element={<UserManagement />} />

          {/* Settings */}
          <Route path="/settings/restaurant" element={<RestaurantSettings />} />
          <Route path="/settings/integrations" element={<IntegrationSettings />} />
          <Route path="/settings/pos-callback" element={<POSCallback />} />
          <Route path="/settings/account-settings" element={<AccountSettings />} />
        </Route>
      </Routes>
    </React.Suspense>
  );
}
