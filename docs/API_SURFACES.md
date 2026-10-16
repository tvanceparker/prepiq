# API Surfaces

## Purpose

This document provides a route-level map of the backend API surfaces currently registered in the application.

It is a practical catalog, not a generated OpenAPI replacement.

## Registration Model

Supported HTTP routers are mounted from `main.py` under `/api/v1`. Native order-entry, workforce/team and bulk-permission HTTP modules are retired; no native POS/kitchen/waiter or websocket surface is mounted.

Current route modules include:

- `pos_webhooks`
- `pos_mappings_routes`
- `dashboard_routes`
- `profit_analytic_routes`
- `waste_analytics_routes`
- `prep_routes`
- `eod_routes`
- `admin_routes`
- `menu_routes`
- `sales_forecast_routes`
- `inventory_routes`
- `purchasing_routes` (order lifecycle, supplier management and receiving under `/inventory`)
- `settings_routes`
- `alert_routes`
- `auth_routes`

The 138 registered OpenAPI paths and their request/response schemas are unchanged by stage 9. Removed unmounted modules do not remove a supported endpoint. See [the retirement record](BACKEND_RETIREMENT_ORGANIZATION.md).

## Core Route Groups

### `/dashboard`

Primary capabilities:

- daily overview
- live operations
- quick analytics
- menu item management helpers
- sales upload flows and template download
- extended overview data

### `/sales_forecast`

Primary capabilities:

- upcoming forecast table, totals, and top items
- `forecast_state`
- sales breakdown and trends
- top/bottom items
- forecast accuracy chart and table
- pattern endpoints such as weekday averages and channel breakdowns
- sales editing and creation endpoints

This is one of the highest-value operator data surfaces in the system.

### `/inventory`

Primary capabilities:

- inventory table and details
- stock adjustments and set-current-stock flows
- stock movement views
- lot-level information
- supplier management
- ingredient supplier management
- purchase order create, review, update, receive, and item mutation flows
- PO suggestion generation and order creation from suggestions
- discrepancy and deduction history endpoints

Stock handlers inject inventory query, adjustment and discrepancy services. Purchasing handlers inject order, supplier and receiving services; no client URL rename is required. `/prep/waste-logs` injects `InventoryWasteService`. Routes import purchasing, inventory and replenishment DTOs directly from their canonical domain packages; JSON fields remain unchanged.

### `/menu`

Primary capabilities:

- menu items and categories
- ingredients and suppliers
- recipes and recipe usage
- batch recipe access
- recipe and menu item create/update/delete flows

### `/prep`

Primary capabilities:

- prep logs
- waste logs
- prep schedule CRUD
- batch recipe create, update, delete, and usage endpoints

### `/analytics` Surface By Routes

There is no single `/analytics` route prefix in the backend. Analytics is currently split across:

- `/profit_analytics`
- `/waste_analytics`
- `/sales_forecast`
- `/dashboard`

### `/profit_analytics`

Primary capabilities:

- sales-oriented profitability outputs
- ingredient cost trends
- dish profitability views

### `/waste_analytics`

Primary capabilities:

- waste summary and waste-oriented analysis outputs

### `/alerts`

Primary capabilities:

- create alert
- get all alerts
- get active alerts
- acknowledge alert
- resolve alert
- fix flow endpoint
- active count

### `/settings`

Primary capabilities:

- restaurant settings
- account info and preferences
- change password, email, phone
- POS integration OAuth and sync flows
- POS mode get/update

### `/admin`

Primary capabilities:

- tenant info
- activity logs
- sales data checks
- EOD write validation
- role and permission views

### `/pos/mappings`

Primary capabilities:

- item mappings list, create, update, delete
- auto-match helper
- unmapped view

### Webhooks and compatibility

POS webhooks remain under `/api/v1/webhooks/pos/*`. Square uses `POSWebhookService` and canonical sales ingestion. The existing Toast/Clover compatibility URLs still return `not_implemented`; their unused adapter classes are retired. `/auth/register-device` retains its current compatibility contract. There is no registered websocket API.

## Contract Alignment

The backend contract should stay aligned with:

- `app/schemas/<domain>/*_dto.py`
- `frontend/src/interfaces/`
- `mobile/src/interfaces/`

When changing backend response shapes, update corresponding client contracts in the same task unless a staged rollout is deliberate.

## Assistant Implications

For a future operator assistant, the most useful existing API-backed surfaces are:

- `/sales_forecast`
- `/inventory`
- `/menu`
- `/prep`
- `/alerts`
- `/settings`

These already expose the majority of structured operational questions an operator is likely to ask.
