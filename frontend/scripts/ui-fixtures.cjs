// Deterministic display fixtures, used only by the production-browser review.
function additionalFixture(endpoint, url, today, tier = 'full') {
  const yesterday = new Date(`${today}T12:00:00`);
  yesterday.setDate(yesterday.getDate() - 1);
  const previous = yesterday.toISOString().slice(0, 10);
  const ingredient = {
    ingredient_id: 101,
    name: 'Tomatoes',
    unit: 'kg',
    category: 'Produce',
    is_active: true,
    policy_type: 'continuous-review',
    policy_assignment_mode: 'automatic',
    target_service_level: 0.95,
    suppliers: [],
  };
  const offer = {
    ingredient_supplier_id: 401,
    ingredient_id: 101,
    supplier_id: 301,
    supplier_name: 'Northside Produce',
    ingredient_name: 'Tomatoes',
    unit: 'kg',
    cost_per_unit: 2.5,
    lead_time_days: 1,
    review_period_days: 7,
    spoilage_rate: 0.02,
    shelf_life_days: 7,
    preferred: true,
    pack_size: 2,
    quantity_per_pack_item: 3,
    min_order_quantity: 6,
  };
  ingredient.suppliers = [offer];
  const batch = {
    batch_recipe_id: 1,
    name: 'House tomato sauce',
    description: 'Daily sauce preparation',
    yield_quantity: 4,
    yield_unit: 'kg',
    estimated_prep_time_minutes: 30,
    shelf_life_days: 3,
    is_active: true,
    ingredients: [
      {
        ingredient_id: 101,
        ingredient_type: 'ingredient',
        reference_id: 101,
        ingredient_name: 'Tomatoes',
        quantity_used: 4.5,
        unit: 'kg',
      },
    ],
    used_in_recipes: [{ recipe_id: 1, recipe_name: 'House burger build', is_active: true }],
  };
  const recipe = {
    recipe_id: 1,
    name: 'House burger build',
    recipe_name: 'House burger build',
    description: 'Build to order',
    is_active: true,
    ingredients: [
      {
        reference_id: 101,
        ingredient_id: 101,
        name: 'Tomatoes',
        type: 'ingredient',
        ingredient_type: 'ingredient',
        quantity: 0.1,
        unit: 'kg',
      },
    ],
  };
  const menu = {
    menu_item_id: 1,
    name: 'House burger',
    menu_item_name: 'House burger',
    price: 15,
    category: 'Mains',
    is_active: true,
    recipes: [
      {
        recipe_id: 1,
        recipe_name: recipe.name,
        ingredients: [
          { ingredient_id: 101, ingredient_name: 'Tomatoes', quantity: 0.1, unit: 'kg' },
        ],
      },
    ],
  };
  const sale = {
    sale_id: 42,
    menu_item_id: 1,
    menu_item_name: 'House burger',
    quantity_sold: 12,
    sales_channel: 'Dine-in',
    sale_timestamp: `${today}T12:00:00`,
    business_date: today,
    revenue: 180,
  };
  const forecast = {
    forecast_source: 'cached',
    forecast_source_type: 'eod',
    forecast_run_date: today,
    forecast_generated_at: `${today}T06:00:00`,
    forecast_reused: true,
    forecast_stale: false,
    forecast_status: 'ready',
    forecast_status_message: 'Finalized forecast is ready for planning.',
    forecast_authority: 'finalized_eod',
    forecast_usage_action: 'allow',
    forecast_usage_message: 'Use the finalized forecast.',
    forecast_version: 1,
    forecast_confidence_score: 0.91,
  };
  const notification = {
    alert_id: 71,
    alert_type: 'Inventory:DeductionFailed',
    title: 'Review tomato count',
    message: 'Reconcile tomato stock after a sales deduction shortfall.',
    description: 'Check the physical inventory count.',
    severity: 'urgent',
    status: 'Active',
    date_created: `${today}T12:00:00`,
    is_acknowledged: false,
    employee_id: null,
    role: 'system',
    meta: { ingredient_id: 101, required_quantity: 2, available_quantity: 1, unit: 'kg' },
  };
  const waste = {
    usage_id: 1,
    waste_date: today,
    ingredient_id: 101,
    ingredient_name: 'Tomatoes',
    batch_recipe_id: null,
    batch_recipe_name: null,
    quantity_wasted: 0.5,
    unit: 'kg',
    waste_type: 'spoilage',
    reason: 'quality_review',
    cost_impact: 1.25,
    lot_id: 10,
    notes: 'Damaged tomatoes',
  };
  const wasteReport = {
    start_date: previous,
    end_date: today,
    total_waste_quantity: 0.5,
    total_waste_cost: 1.25,
    average_daily_cost: 0.625,
    trend: [
      { bucket_start: previous, total_quantity: 0, total_cost: 0 },
      { bucket_start: today, total_quantity: 0.5, total_cost: 1.25 },
    ],
    by_type: [
      {
        key: 'spoilage',
        label: 'Spoilage',
        usage_type: 'spoilage',
        total_cost: 1.25,
        total_quantity: 0.5,
      },
    ],
    top_ingredients: [{ key: '101', label: 'Tomatoes', total_cost: 1.25, total_quantity: 0.5 }],
    top_reasons: [
      { key: 'quality_review', label: 'Quality review', total_cost: 1.25, total_quantity: 0.5 },
    ],
    insights: [
      {
        title: 'Review tomato handling',
        detail: 'Tomatoes account for the recorded spoilage in this window.',
        action: 'Check storage temperature and rotate lots.',
        severity: 'warning',
      },
    ],
  };
  const pattern = {
    date: today,
    menu_item_id: 1,
    menu_item_name: 'House burger',
    category: 'Mains',
    value: 12,
  };
  if (endpoint === '/auth/me')
    return {
      employee_id: 1,
      restaurant_id: 1,
      name: 'Alex Morgan',
      subscription_tier: tier,
      role_id: null,
      permissions: [],
      preferences: { theme: 'dark', auto_logout_minutes: 30 },
    };
  if (['/dashboard/list_menu_items', '/menu/get_menu_items'].includes(endpoint)) return [menu];
  if (endpoint === '/menu/categories') return ['Mains'];
  if (
    [
      '/menu/ingredients/with-suppliers',
      '/menu/ingredients/get_all_ingredients',
      '/prep/get_ingredients',
    ].includes(endpoint)
  )
    return [ingredient];
  if (['/menu/recipes/get_recipes', '/menu/recipes_with_ingredients'].includes(endpoint))
    return [recipe];
  if (/^\/menu\/recipes\/\d+\/usage$/.test(endpoint))
    return {
      recipe_id: 1,
      recipe_name: recipe.name,
      is_active: true,
      usage: {
        menu_items: [menu],
        nested_in_recipes: [],
        menu_item_count: 1,
        nested_recipe_count: 0,
      },
    };
  if (['/menu/batch_recipes/get_all_batch_recipes', '/prep/view_batch_recipes'].includes(endpoint))
    return [batch];
  if (/^\/prep\/batch_recipes\/\d+\/usage$/.test(endpoint))
    return {
      batch_recipe_id: 1,
      batch_recipe_name: batch.name,
      is_active: true,
      usage: {
        recipes: [recipe],
        batches: [],
        prep_schedule_count: 1,
        inventory_lot_count: 1,
        recipe_count: 1,
        batch_count: 0,
      },
    };
  if (endpoint === '/inventory/suppliers')
    return {
      success: true,
      data: [
        {
          supplier_id: 301,
          name: 'Northside Produce',
          type: 'Produce',
          region: 'Local',
          contact_info: 'orders@example.test',
          rating: 4.5,
          is_active: true,
          ingredients: [offer],
        },
      ],
      message: 'Suppliers loaded',
    };
  if (endpoint === '/inventory/stock_movements')
    return [
      {
        date: today,
        type: 'receipt',
        ingredient_id: 101,
        ingredient_name: 'Tomatoes',
        quantity: 12,
        unit: 'kg',
        source: 'Purchase order #52',
        reference_id: 52,
        notes: 'Delivered produce',
        cost_impact: 30,
      },
    ];
  if (endpoint === '/inventory/deduction-discrepancies') return [];
  if (endpoint === '/inventory/discrepancy-history') return [];
  if (endpoint === '/prep/schedule')
    return [
      {
        prep_id: 55,
        batch_recipe_id: 1,
        batch_recipe_name: batch.name,
        prep_date: today,
        quantity_needed: 4,
        quantity_prepped: 0,
        prep_batch_count: 1,
        estimated_time: 30,
        actual_time: null,
        status: 'scheduled',
      },
    ];
  if (endpoint === '/prep/logs')
    return [
      {
        prep_id: 54,
        batch_recipe_id: 1,
        batch_recipe_name: batch.name,
        prep_date: previous,
        quantity_needed: 4,
        quantity_prepped: 4,
        prep_batch_count: 1,
        prep_time_minutes_estimated: 30,
        prep_time_minutes_actual: 28,
        assigned_employee_id: 1,
        assigned_employee_name: 'Alex Morgan',
        status: 'completed',
        created_at: `${previous}T11:00:00`,
        expiry_date: today,
      },
    ];
  if (endpoint === '/prep/recommendations')
    return {
      run_date: today,
      as_of_date: today,
      status: 'ready',
      review_required: false,
      warnings: [],
      incomplete_preps: [],
      batches: [
        {
          forecast_date: today,
          batch_recipe_id: 1,
          gross_quantity: 8,
          usable_stock: 2,
          scheduled_quantity: 4,
          additional_quantity: 2,
          additional_batch_count: 0.5,
          unit: 'kg',
          review_required: false,
        },
      ],
    };
  if (endpoint === '/prep/waste-logs') return [waste];
  if (['/alerts/active', '/alerts/get_all'].includes(endpoint)) return [notification];
  if (endpoint === '/alerts/71/resolve') return { ...notification, status: 'Resolved' };
  if (endpoint === '/alerts/71/acknowledge')
    return { ...notification, status: 'Acknowledged', is_acknowledged: true };
  if (endpoint === '/alerts/71/fix') return { status: 'success', alert_id: '71' };
  if (endpoint === '/eod/summary')
    return {
      run_date: today,
      is_historical: false,
      status: 'partial',
      status_message: 'EOD finalized with one inventory item requiring review.',
      finalized: true,
      running: false,
      started_at: `${today}T05:00:00`,
      finished_at: `${today}T05:02:00`,
      stages: [
        { stage: 'sales_deduction', completed: true, duration_ms: 450 },
        { stage: 'forecast', completed: true, duration_ms: 520 },
      ],
      errors: [
        { stage: 'sales_deduction', message: notification.message, ts: `${today}T05:01:00` },
      ],
      forecast,
      downstream: {
        forecast_action: 'allow',
        reorder_action: 'review',
        purchase_orders_action: 'review',
        message: 'Review tomato stock before confirming replenishment.',
      },
      counts: {
        sales_usage_log_count: 12,
        forecast_menu_items_processed: 1,
        purchase_order_suggestion_count: 1,
        purchase_orders_created: 1,
        open_discrepancy_count: 1,
      },
      repair_targets: [
        {
          alert_id: 71,
          ingredient_id: 101,
          batch_recipe_id: null,
          item_name: 'Tomatoes',
          message: notification.message,
          shortfall_quantity: 1,
          unit: 'kg',
        },
      ],
      guidance: {
        headline: 'Reconcile tomato stock',
        steps: [
          'Count tomatoes.',
          'Review the linked discrepancy.',
          'Confirm purchase quantities.',
        ],
      },
    };
  if (endpoint === '/dashboard/quick-analytics')
    return {
      summary: {
        total_sales: 180,
        total_orders: 12,
        avg_order_value: 15,
        total_customers: 12,
        wow_sales_change: 5,
        wow_orders_change: 3,
        wow_avg_change: 2,
        wow_customers_change: 3,
      },
      daily_sales: [
        { date: previous, sales: 150, orders: 10, customers: 10 },
        { date: today, sales: 180, orders: 12, customers: 12 },
      ],
      top_items: [{ name: menu.name, units: 12, revenue: 180, trend: 'neutral', change: 0 }],
      bottom_items: [{ name: menu.name, units: 12, revenue: 180, trend: 'neutral', change: 0 }],
      hourly_pattern: Array(24).fill(0),
    };
  if (endpoint === '/sales_forecast/forecast_state') return forecast;
  if (endpoint === '/sales_forecast/date_range') return { min_date: '2026-01-01', max_date: today };
  if (endpoint === '/sales_forecast/upcoming_forecast/table')
    return [
      {
        date: url.searchParams.get('start_date') || today,
        menu_item_id: 1,
        menu_item_name: menu.name,
        forecasted_quantity: 24,
      },
    ];
  if (endpoint === '/sales_forecast/upcoming_forecast/totals')
    return url.searchParams.get('mode') === 'total'
      ? { forecasted_quantity: 24, forecasted_revenue: 360 }
      : [
          {
            date: url.searchParams.get('start_date') || today,
            forecasted_quantity: 24,
            forecasted_revenue: 360,
          },
        ];
  if (endpoint === '/sales_forecast/upcoming_forecast/top_items')
    return [{ menu_item_id: 1, name: menu.name, forecasted_quantity: 24 }];
  if (
    [
      '/sales_forecast/accuracy-chart',
      '/sales_forecast/accuracy-table',
      '/sales_forecast/accuracy-computation',
    ].includes(endpoint)
  )
    return [
      {
        date: today,
        menu_item_id: 1,
        menu_item_name: menu.name,
        forecasted: 13,
        actual: 12,
        forecast_error: 1,
        error: 1,
        error_percentage: 8.33,
        source: 'daily',
      },
    ];
  if (endpoint === '/sales_forecast/sales_explorer/table') return [sale];
  if (/^\/sales_forecast\/sales_breakdown/.test(endpoint))
    return [
      {
        ...pattern,
        metric: url.searchParams.get('by_revenue') === 'true' ? 180 : 12,
        percent_of_total: 100,
        quantity_sold: 12,
        sales_channel: 'Dine-in',
        recipe_cost: 5,
        total_cost: 60,
        revenue: 180,
        contribution_margin: 120,
        gross_margin_pct: 66.67,
        food_cost_pct: 33.33,
      },
    ];
  if (/^\/sales_forecast\/sales_over_time/.test(endpoint))
    return [
      {
        ...pattern,
        sale_date: today,
        metric: url.searchParams.get('by_revenue') === 'true' ? 180 : 12,
        revenue: 180,
        quantity: 12,
        quantity_sold: 12,
        cost: 60,
        contribution_margin: 120,
      },
    ];
  if (/^\/sales_forecast\/top_bottom_items/.test(endpoint))
    return [
      {
        ...pattern,
        sale_date: today,
        metric: url.searchParams.get('by_revenue') === 'true' ? 180 : 12,
        revenue: 180,
        quantity: 12,
        quantity_sold: 12,
        cost: 60,
        contribution_margin: 120,
      },
    ];
  if (endpoint === '/sales_forecast/patterns/sales_over_time_by_item') return [pattern];
  if (endpoint === '/sales_forecast/patterns/heatmap_data')
    return { by_menu_item: [pattern], by_category: [pattern] };
  if (endpoint === '/sales_forecast/patterns/weekday_avg')
    return [{ weekday: 3, average_value: 12 }];
  if (endpoint === '/sales_forecast/patterns/channel_breakdown')
    return [{ sales_channel: 'Dine-in', value: 12 }];
  if (endpoint === '/profit_analytics/dish_profitability')
    return {
      start_date: previous,
      end_date: today,
      average_margin: 10,
      average_food_cost_pct: 33.33,
      total_items: 1,
      items: [
        {
          menu_item_id: 1,
          name: menu.name,
          category: 'Mains',
          price: 15,
          ingredient_cost: 4,
          batch_cost: 1,
          total_food_cost: 5,
          gross_margin: 10,
          food_cost_pct: 33.33,
          sales_count: 12,
          revenue: 180,
          contribution_pct: 66.67,
        },
      ],
    };
  if (endpoint === '/profit_analytics/ingredient_cost_trends')
    return {
      granularity: url.searchParams.get('granularity') || 'weekly',
      start_date: previous,
      end_date: today,
      total_cost: 55,
      series: [
        {
          ingredient_id: 101,
          ingredient_name: 'Tomatoes',
          supplier_id: 301,
          supplier_name: 'Northside Produce',
          unit: 'kg',
          points: [
            { bucket_start: previous, total_cost: 25, total_quantity: 10, avg_unit_price: 2.5 },
            { bucket_start: today, total_cost: 30, total_quantity: 12, avg_unit_price: 2.5 },
          ],
          total_cost: 55,
          total_quantity: 22,
          avg_unit_price: 2.5,
        },
      ],
    };
  if (endpoint === '/waste_analytics/summary') return wasteReport;
  if (endpoint === '/admin/tenant_info')
    return {
      restaurant_id: 1,
      name: 'PrepIQ Review Kitchen',
      email: 'operator@example.test',
      phone: '2085550100',
      address: '10 Market St',
      city: 'Boise',
      state: 'ID',
      zip_code: '83702',
      subscription_tier: tier,
      subscription_status: 'active',
      expiry_date: '2027-12-31',
      hours_of_operation: [
        'Monday',
        'Tuesday',
        'Wednesday',
        'Thursday',
        'Friday',
        'Saturday',
        'Sunday',
      ].map(day => ({ day, open_time: '09:00', close_time: '22:00', is_closed: false })),
    };
  if (endpoint === '/admin/employees')
    return [
      {
        employee_id: 1,
        name: 'Alex Morgan',
        username: 'operator',
        email: 'operator@example.test',
        phone: '2085550100',
        role_id: 1,
        is_active: true,
        employment_type: 'hourly',
        pay_rate: 18,
      },
    ];
  if (endpoint === '/admin/roles')
    return [{ role_id: 1, name: 'Manager', description: 'Restaurant operator' }];
  if (endpoint === '/settings/account-info')
    return {
      name: 'Alex Morgan',
      role: 'Manager',
      email: 'operator@example.test',
      phone: '2085550100',
      restaurant_name: 'PrepIQ Review Kitchen',
      preferences: { theme: 'dark', auto_logout_minutes: 30 },
    };
  if (endpoint === '/settings/restaurant_settings')
    return {
      forecast_length: 7,
      timezone: 'America/Boise',
      eod_run_when_closed: false,
      eod_run_after_close_mins: 30,
      sales_channels: ['Dine-in', 'Delivery'],
      latitude: 43.615,
      longitude: -116.202,
      inventory_deduction_mode: 'eod',
      settings: {},
    };
  if (endpoint === '/settings/pos/mode') return { pos_mode: 'external', pos_provider: 'square' };
  if (endpoint === '/settings/pos/sync-status')
    return {
      connected: false,
      provider: 'square',
      location_id: null,
      merchant_id: null,
      last_sync: null,
      sync_enabled: false,
      sync_orders: true,
      sync_payments: false,
      sync_menu: false,
    };
  return undefined;
}
function emptyFixture(body) {
  if (Array.isArray(body)) return [];
  if (!body || typeof body !== 'object') return body;
  const result = { ...body };
  for (const key of Object.keys(result)) {
    if (Array.isArray(result[key])) result[key] = [];
    else if (result[key] && typeof result[key] === 'object' && /summary|counts|metrics/.test(key)) {
      result[key] = Object.fromEntries(
        Object.entries(result[key]).map(([name, value]) => [
          name,
          typeof value === 'number' ? 0 : emptyFixture(value),
        ])
      );
    }
    if (typeof result[key] === 'number' && /total|average|count/.test(key)) result[key] = 0;
  }
  return result;
}
module.exports = { additionalFixture, emptyFixture };
