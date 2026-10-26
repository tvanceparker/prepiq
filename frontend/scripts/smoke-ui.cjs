// Production pilot checks with deterministic API fixtures. No live backend writes.
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const os = require('node:os');
const assert = require('node:assert/strict');
const { chromium, expect } = require('@playwright/test');
const AxeBuilder = require('@axe-core/playwright').default;

const build = path.resolve(process.argv[2] || path.join(__dirname, '../build'));
const output = process.env.UI_REVIEW_OUTPUT || path.join(os.tmpdir(), 'prepiq-ui-review');
fs.mkdirSync(output, { recursive: true });
const mime = {
  '.html': 'text/html',
  '.js': 'text/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};
const server = http.createServer((request, response) => {
  let file = path.resolve(build, '.' + new URL(request.url, 'http://localhost').pathname);
  if (!file.startsWith(build + path.sep) || !fs.existsSync(file) || fs.statSync(file).isDirectory())
    file = path.join(build, 'index.html');
  response.setHeader('Content-Type', mime[path.extname(file)] || 'application/octet-stream');
  response.end(fs.readFileSync(file));
});
const day = new Date();
const today = `${day.getFullYear()}-${String(day.getMonth() + 1).padStart(2, '0')}-${String(day.getDate()).padStart(2, '0')}`;
const names = [
  'Tomatoes',
  'Lemons',
  'Romaine lettuce',
  'Red onions',
  'Arborio rice',
  'Bread flour',
  'Olive oil',
  'Parmesan',
];
const inventory = names.map((name, index) => ({
  inventory_id: 7 + index,
  ingredient_id: 101 + index,
  batch_recipe_id: null,
  category: index < 4 ? 'Produce' : 'Dry goods',
  ingredient_name: name,
  unit: index === 6 ? 'L' : 'kg',
  quantity_on_hand: [12, 7, 5, 18, 24, 32, 9, 4][index],
  packaging_breakdown: index
    ? []
    : [
        {
          lot_id: 10,
          delivery_date: today,
          quantity: 15,
          used_quantity: 2,
          wasted_quantity: 1,
          added_quantity: 15,
          remaining_quantity: 12,
          unit: 'kg',
          approx_packages_remaining: 2,
          pack_size: 1,
          quantity_per_pack_item: 6,
        },
      ],
}));
const stock = inventory.map((row, index) => ({
  ingredient_id: row.ingredient_id,
  ingredient_name: row.ingredient_name,
  current_stock: row.quantity_on_hand,
  unit: row.unit,
  reorder_point: 15,
  safety_stock: 12,
  watch_threshold: 12,
  watch_threshold_label: 'Safety buffer',
  status: index < 2 ? 'low' : 'ok',
  supplier_count: 1,
  abc_class: 'A',
}));
const line = {
  order_item_id: 9,
  order_id: 52,
  ingredient_id: 101,
  ingredient_name: 'Tomatoes',
  quantity_ordered: 12,
  unit: 'kg',
  unit_price: 2.5,
  total_item_price: 30,
};
const pending = {
  order_id: 52,
  restaurant_id: 1,
  supplier_id: 301,
  supplier_name: 'Northside Produce',
  order_date: today,
  expected_delivery_date: '2099-12-31',
  status: 'pending',
  total_order_price: 30,
  items: [line],
};
const draft = {
  ...pending,
  order_id: 51,
  status: 'cart',
  items: [{ ...line, order_id: 51, order_item_id: 8 }],
};
const dashboard = {
  forecasted_sales_today: { forecasted_quantity: 284, forecasted_revenue: 4260 },
  top_5_items_today: [
    { menu_item_id: 1, name: 'House burger', forecasted_quantity: 84 },
    { menu_item_id: 2, name: 'Roasted chicken', forecasted_quantity: 68 },
    { menu_item_id: 3, name: 'Market salad', forecasted_quantity: 54 },
    { menu_item_id: 4, name: 'Mushroom risotto', forecasted_quantity: 46 },
    { menu_item_id: 5, name: 'Tomato soup', forecasted_quantity: 32 },
  ],
  accuracy_yesterday: { accuracy_percent: 91.4, note: 'Scored against recorded sales' },
  inventory_summary: {
    critical_stock: 0,
    low_stock: 2,
    total_ingredients: 8,
    healthy_stock: 6,
    total_value: 860,
  },
  inventory_alerts: [],
  prep_tasks_today: [
    {
      batch_recipe_id: 1,
      batch_recipe_name: 'House tomato sauce',
      scheduled_quantity: 4,
      completed_quantity: 2,
      prep_date: today,
      status: 'in_progress',
    },
  ],
  expected_deliveries_today: [{ ...pending, expected_delivery_date: today, total_items: 1 }],
  batch_recipe_summary: {},
  menu_performance_today: [],
  total_recipes: 12,
  active_menu_items: 18,
  staff_scheduled_today: 0,
};

(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const chrome =
    process.env.CHROME_EXECUTABLE_PATH ||
    (fs.existsSync('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
      ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
      : undefined);
  const browser = await chromium.launch({ headless: true, executablePath: chrome });
  const errors = [],
    mutations = [],
    checks = [],
    accessibility = [];
  let received = false,
    receiptAttempts = 0,
    uploadAttempts = 0;
  const extraDrafts = [];
  const context = await browser.newContext({ viewport: { width: 1440, height: 1100 } });
  const page = await context.newPage();
  page.on('pageerror', error => errors.push(error.message));
  const mockApi = async route => {
    const request = route.request(),
      url = new URL(request.url()),
      endpoint = url.pathname.replace('/api/v1', '');
    let body = [],
      status = 200;
    if (request.method() !== 'GET' && request.method() !== 'OPTIONS')
      mutations.push({
        method: request.method(),
        endpoint,
        body: request.headers()['content-type']?.includes('application/json')
          ? request.postDataJSON()
          : null,
        overwrite: /name="overwrite"[\s\S]*?\r\n\r\ntrue/.test(request.postData() || ''),
      });
    if (endpoint === '/auth/login')
      body = {
        access_token: 'ui-review-token',
        restaurant_id: 1,
        employee_id: 1,
        name: 'Alex Morgan',
        subscription_tier: 'full',
        role_id: null,
        preferences: { theme: 'dark', auto_logout_minutes: 30 },
        expires_in: 28800,
        token_type: 'bearer',
      };
    else if (endpoint === '/auth/logout') body = { message: 'Logged out' };
    else if (endpoint === '/dashboard/pro-overview' || endpoint === '/dashboard/daily_overview')
      body = dashboard;
    else if (endpoint === '/dashboard/upload-sales-data') {
      uploadAttempts++;
      if (uploadAttempts === 1) {
        status = 409;
        body = { detail: 'Sales exist for this date.' };
      } else
        body = {
          import_id: 'fixture-import',
          source: 'upload',
          overwrite: true,
          attempted_rows: 2,
          inserted_rows: 1,
          skipped_rows: 1,
          duplicate_rows: 0,
          overwritten_rows: 1,
          sale_dates: [today],
          channels: ['In-House'],
          row_errors: [
            {
              row_number: 3,
              code: 'missing_quantity',
              message: 'Quantity is blank.',
              row_data: { menu_item_name: 'Soup' },
            },
          ],
          message: 'Imported one sale; one row needs review.',
          data: [],
        };
    } else if (endpoint === '/alerts/active_count') body = { count: 2 };
    else if (endpoint === '/inventory/view') body = inventory;
    else if (endpoint === '/inventory/ingredients/stock-levels') body = stock;
    else if (endpoint === '/inventory/ingredient_names')
      body = names.map((name, index) => ({ ingredient_id: 101 + index, ingredient_name: name }));
    else if (endpoint === '/inventory/last-eod-date') body = { last_eod_run_date: today };
    else if (/ingredients\/\d+\/suppliers/.test(endpoint))
      body = [
        {
          ingredient_supplier_id: 401,
          supplier_id: 301,
          supplier_name: 'Northside Produce',
          ingredient_id: 101,
          ingredient_name: 'Tomatoes',
          unit: 'kg',
          unit_price: 2.5,
          pack_size: 2,
          quantity_per_pack_item: 3,
          pack_unit: 'kg',
          min_order_quantity: 6,
          lead_time_days: 1,
          is_preferred: true,
          supplier_priority: 1,
        },
      ];
    else if (endpoint === '/inventory/purchase_orders') {
      const queue = url.searchParams.get('status');
      if (request.method() === 'POST') {
        const payload = request.postDataJSON();
        const created = {
          ...draft,
          ...payload,
          order_id: 60,
          items: payload.items.map((item, index) => ({
            ...item,
            order_id: 60,
            order_item_id: 60 + index,
            ingredient_name: 'Tomatoes',
            total_item_price: item.quantity_ordered * item.unit_price,
          })),
          total_order_price: payload.items.reduce(
            (sum, item) => sum + item.quantity_ordered * item.unit_price,
            0
          ),
        };
        extraDrafts.push(created);
        body = { order_id: 60, status: 'cart', total_order_price: created.total_order_price };
      } else
        body =
          queue === 'cart'
            ? [draft, ...extraDrafts]
            : queue === 'pending'
              ? received
                ? []
                : [pending]
              : received
                ? [
                    {
                      ...pending,
                      status: 'delivered',
                      actual_delivery_date: today,
                      items: [
                        {
                          ...line,
                          quantity_received: 10.5,
                          variance_quantity: -1.5,
                          variance_status: 'short',
                        },
                      ],
                    },
                  ]
                : [];
    } else if (endpoint === '/inventory/purchase_orders/52/receive') {
      receiptAttempts++;
      if (receiptAttempts === 1) {
        status = 503;
        body = { detail: 'Supplier receipt temporarily unavailable. Retry your saved quantities.' };
      } else {
        received = true;
        body = {
          order_id: 52,
          status: 'delivered',
          actual_delivery_date: today,
          receipt_mode: 'received',
          requested_item_count: 1,
          newly_received_item_count: 1,
          already_received_item_count: 0,
          received_items: [],
        };
      }
    } else if (endpoint === '/inventory/lot-info/10')
      body = {
        lot_id: 10,
        delivery_date: today,
        status: 'active',
        supplier: { supplier_name: 'Northside Produce', cost_per_unit: 2.5 },
      };
    await route.fulfill({
      status,
      contentType: 'application/json',
      body: JSON.stringify(body),
      headers: {
        'Access-Control-Allow-Origin': request.headers().origin || '*',
        'Access-Control-Allow-Credentials': 'true',
        'Access-Control-Allow-Headers': 'authorization,content-type',
        'Access-Control-Allow-Methods': 'GET,POST,PATCH,PUT,DELETE,OPTIONS',
      },
    });
  };
  await context.route('**/api/v1/**', mockApi);
  const base = `http://127.0.0.1:${server.address().port}`;
  const scan = async name => {
    const result = await new AxeBuilder({ page })
      .withTags(['wcag2a', 'wcag2aa', 'wcag21aa', 'wcag22aa'])
      .analyze();
    const violations = result.violations.map(item => ({
      id: item.id,
      impact: item.impact,
      description: item.description,
      nodes: item.nodes.map(node => ({ target: node.target, failure: node.failureSummary })),
    }));
    accessibility.push({ name, violations });
    fs.writeFileSync(
      path.join(output, 'accessibility.json'),
      JSON.stringify(accessibility, null, 2)
    );
    assert.deepEqual(
      violations,
      [],
      `Accessibility issues in ${name}; see ${output}/accessibility.json`
    );
  };
  const theme = async value => {
    await page.getByRole('button', { name: /Appearance$/ }).click();
    await page.getByRole('option', { name: value, exact: true }).click();
    await expect(page.locator('html')).toHaveAttribute('data-theme', value.toLowerCase());
  };
  try {
    await page.goto(base + '/dashboard/daily-overview');
    await page.getByLabel('Username').fill('operator');
    await page.getByLabel('Password').fill('password');
    await page.getByRole('button', { name: 'Login', exact: true }).click();
    await page.getByRole('heading', { name: 'Daily overview', exact: true }).waitFor();
    await page.getByText('$4,260.00', { exact: true }).waitFor();
    checks.push('Protected route login and data-backed dashboard');
    await page.getByRole('button', { name: 'Upload sales data', exact: true }).click();
    const upload = page.getByRole('dialog', { name: 'Upload sales data', exact: true });
    await upload.getByLabel('Sales file').setInputFiles({
      name: 'sales.csv',
      mimeType: 'text/csv',
      buffer: Buffer.from(
        'sale_timestamp,menu_item_id,menu_item_name,quantity_sold,sales_channel\n2026-10-25,1,House burger,1,In-House'
      ),
    });
    await upload
      .getByRole('button', { name: 'Overwrite existing sales data', exact: true })
      .waitFor();
    await scan('sales-upload-conflict');
    await upload
      .getByRole('button', { name: 'Overwrite existing sales data', exact: true })
      .click();
    await upload.getByText('Imported one sale; one row needs review.', { exact: true }).waitFor();
    await upload.getByText('Quantity is blank.', { exact: true }).waitFor();
    assert.equal(
      mutations.filter(item => item.endpoint === '/dashboard/upload-sales-data')[1].overwrite,
      true
    );
    await scan('sales-upload-results');
    await upload.getByRole('button', { name: 'Close', exact: true }).click();
    checks.push('Sales upload conflict, explicit overwrite and visible row-level import results');
    for (const [route, title, name] of [
      ['/dashboard/daily-overview', 'Daily overview', 'dashboard'],
      ['/inventory/table', 'Inventory', 'inventory'],
      ['/inventory/purchase-orders', 'Purchase orders', 'purchasing'],
    ]) {
      await page.goto(base + route);
      await page.getByRole('heading', { name: title, exact: true }).waitFor();
      if (name === 'inventory') await page.getByText('Tomatoes', { exact: true }).first().waitFor();
      if (name === 'purchasing') await page.getByRole('button', { name: /PO #51/ }).click();
      for (const mode of ['Dark', 'Light']) {
        await theme(mode);
        await page.setViewportSize({ width: 1440, height: 1100 });
        await scan(`${name}-${mode.toLowerCase()}-desktop`);
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({
          path: path.join(output, `${name}-${mode.toLowerCase()}-desktop.png`),
          animations: 'disabled',
        });
        await page.setViewportSize({ width: 390, height: 844 });
        await expect
          .poll(() =>
            page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
          )
          .toBe(true);
        await scan(`${name}-${mode.toLowerCase()}-phone`);
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({
          path: path.join(output, `${name}-${mode.toLowerCase()}-phone.png`),
          animations: 'disabled',
        });
      }
      for (const width of [320, 768, 1024]) {
        await page.setViewportSize({ width, height: 1000 });
        await expect
          .poll(() =>
            page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)
          )
          .toBe(true);
      }
      checks.push(`${name}: dark/light, desktop/phone accessibility; 320–1440px page bounds`);
    }
    await page.setViewportSize({ width: 1440, height: 1100 });
    await theme('Dark');
    await page.getByRole('button', { name: 'New order', exact: true }).click();
    await page.getByRole('button', { name: 'By ingredient', exact: true }).click();
    await page.getByRole('button', { name: 'Continue', exact: true }).click();
    const wizard = page.getByRole('dialog', { name: 'Ingredient order workspace' });
    await wizard.getByRole('combobox', { name: 'Ingredient to order', exact: true }).fill('Tom');
    await page.getByRole('option', { name: /^Tomatoes/ }).click();
    await wizard.getByRole('button', { name: /^Select.*Supplier$/ }).click();
    await page.getByRole('option', { name: /^Northside Produce/ }).click();
    await wizard.getByRole('spinbutton', { name: 'Number of packs', exact: true }).fill('3');
    await wizard.getByRole('button', { name: 'Add to draft', exact: true }).click();
    await wizard.getByText('$45.00', { exact: true }).first().waitFor();
    await scan('ingredient-order-wizard');
    await wizard.getByRole('button', { name: 'Save draft orders', exact: true }).click();
    await expect(wizard).toBeHidden();
    const creation = mutations.find(
      item => item.endpoint === '/inventory/purchase_orders' && item.method === 'POST'
    );
    assert.equal(creation.body.items[0].quantity_ordered, 18);
    assert.equal(creation.body.items[0].pack_quantity, 6);
    assert.equal(creation.body.items[0].pack_count, 3);
    checks.push('Ingredient ordering converts three 2×3kg packs to 18kg exactly once');
    await page.getByRole('button', { name: /^Pending/ }).click();
    await page.getByRole('button', { name: /PO #52/ }).click();
    await page.getByRole('button', { name: 'Receive order', exact: true }).click();
    const receipt = page.getByRole('dialog', { name: 'Receive PO #52' });
    await expect(receipt.getByLabel('Actual delivery date')).toHaveValue(today);
    await expect
      .poll(() => receipt.evaluate(element => element.contains(document.activeElement)))
      .toBe(true);
    for (let index = 0; index < 12; index++) {
      await page.keyboard.press('Tab');
      assert(
        await receipt.evaluate(element => element.contains(document.activeElement)),
        'Dialog focus escaped'
      );
    }
    await page.keyboard.press('Escape');
    await expect(receipt).toBeHidden();
    await expect(page.getByRole('button', { name: 'Receive order', exact: true })).toBeFocused();
    await page.keyboard.press('Enter');
    await expect(receipt).toBeVisible();
    checks.push('Receiving keyboard focus containment, Escape dismissal and focus restoration');
    await receipt.getByRole('spinbutton', { name: 'Received Tomatoes (kg)' }).fill('10.5');
    await scan('receiving-dark');
    await page.screenshot({
      path: path.join(output, 'receiving-dark-desktop.png'),
      animations: 'disabled',
    });
    await receipt.getByRole('button', { name: 'Confirm receipt', exact: true }).click();
    await expect(receipt.getByRole('alert')).toHaveText(
      'Supplier receipt temporarily unavailable. Retry your saved quantities.'
    );
    await expect(receipt.getByRole('spinbutton')).toHaveValue('10.5');
    await receipt.getByRole('button', { name: 'Confirm receipt', exact: true }).click();
    await expect(receipt).toBeHidden();
    const submitted = mutations.filter(item => item.endpoint.endsWith('/52/receive'));
    assert.equal(submitted.length, 2);
    assert.deepEqual(
      submitted.map(item => item.body.received_items),
      [
        [{ order_item_id: 9, quantity_received: 10.5 }],
        [{ order_item_id: 9, quantity_received: 10.5 }],
      ]
    );
    checks.push('Receipt date, physical line IDs, failure retention and successful retry');
    await page.setViewportSize({ width: 390, height: 844 });
    await page.getByRole('button', { name: 'open drawer' }).click();
    const nav = page.getByRole('navigation', { name: 'Mobile navigation' });
    await nav.getByRole('link', { name: 'Inventory Table', exact: true }).click();
    await expect(page.getByRole('dialog', { name: 'Navigation' })).toBeHidden();
    await page.getByRole('heading', { name: 'Inventory', exact: true }).waitFor();
    checks.push('Touch navigation closes and returns to inventory');
    const touchContext = await browser.newContext({
      viewport: { width: 390, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    await touchContext.route('**/api/v1/**', mockApi);
    await touchContext.addInitScript(() => {
      localStorage.setItem(
        'prepiq.auth',
        JSON.stringify({
          id: 'ui-review-touch',
          token: 'fixture',
          tier: 'full',
          user: { restaurant_id: 1, employee_id: 1, name: 'Operator' },
        })
      );
      localStorage.setItem(
        'preferences',
        JSON.stringify({ theme: 'dark', auto_logout_minutes: 30 })
      );
    });
    const touch = await touchContext.newPage();
    await touch.goto(base + '/inventory/table');
    await touch.getByRole('heading', { name: 'Inventory', exact: true }).waitFor();
    assert(await touch.evaluate(() => matchMedia('(pointer: coarse)').matches));
    for (const name of ['open drawer', 'Logout']) {
      assert(
        (await touch.getByRole('button', { name, exact: true }).boundingBox()).height >= 44,
        name + ' touch target is too small'
      );
    }
    assert(
      (await touch.getByRole('button', { name: /Appearance$/ }).boundingBox()).height >= 44,
      'Theme touch target is too small'
    );
    await touch.getByRole('button', { name: 'open drawer' }).tap();
    await touch
      .getByRole('navigation', { name: 'Mobile navigation' })
      .getByRole('link', { name: 'Inventory Table', exact: true })
      .tap();
    await expect(touch.getByRole('dialog', { name: 'Navigation' })).toBeHidden();
    await touch.screenshot({
      path: path.join(output, 'inventory-dark-touch.png'),
      animations: 'disabled',
    });
    await touchContext.close();
    checks.push('Actual touch context: navigation and 44px header controls');
    await page.keyboard.press('Tab');
    await page.getByRole('button', { name: 'Logout', exact: true }).click();
    await page.getByRole('heading', { name: 'Login to PrepIQ' }).waitFor();
    assert.deepEqual(errors, []);
    checks.push('Logout and no uncaught browser errors');
    fs.writeFileSync(
      path.join(output, 'results.json'),
      JSON.stringify(
        {
          checks,
          errors,
          accessibilityScans: accessibility.length,
          apiFixtureScope: 'mocked, no live backend',
        },
        null,
        2
      )
    );
    console.log(
      JSON.stringify({ checks, accessibilityScans: accessibility.length, output }, null, 2)
    );
  } catch (error) {
    await page.screenshot({ path: path.join(output, 'failure.png'), fullPage: true });
    console.error(JSON.stringify({ errors, completedChecks: checks }));
    console.error(await page.locator('body').innerText());
    throw error;
  } finally {
    await browser.close();
    await new Promise(resolve => server.close(resolve));
  }
})().catch(error => {
  console.error(error);
  server.close();
  process.exitCode = 1;
});
