const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createRequire } = require('node:module');

const root = path.resolve(__dirname, '..');
const nativeRequire = createRequire(path.join(root, 'package.json'));
const ts = nativeRequire('typescript');
const axios = nativeRequire('axios');

// Execute production TypeScript directly; mock only native storage/config or HTTP boundaries.
function loader(overrides = {}) {
  const cache = new Map();
  function load(relative) {
    const file = path.resolve(root, relative);
    if (Object.hasOwn(overrides, file)) return overrides[file];
    if (cache.has(file)) return cache.get(file).exports;
    const module = { exports: {} };
    cache.set(file, module);
    const output = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
      },
      fileName: file,
    }).outputText;
    const requireModule = specifier => {
      if (Object.hasOwn(overrides, specifier)) return overrides[specifier];
      if (specifier === 'react-native') return { useColorScheme: () => 'dark' };
      if (!specifier.startsWith('.')) return nativeRequire(specifier);
      const base = path.resolve(path.dirname(file), specifier);
      const target = ['.ts', '.tsx', '/index.ts'].map(suffix => base + suffix).find(fs.existsSync);
      if (!target) throw new Error(`Unresolved import ${specifier} in ${file}`);
      return load(target);
    };
    vm.runInThisContext(`(function(require,module,exports){${output}\n})`, { filename: file })(
      requireModule,
      module,
      module.exports
    );
    return module.exports;
  }
  return load;
}

function deferred() {
  let resolve;
  let reject;
  const promise = new Promise((done, fail) => {
    resolve = done;
    reject = fail;
  });
  return { promise, resolve, reject };
}

function storage() {
  const values = new Map([
    ['token', 'old-token'],
    ['tier', 'full'],
    ['user', 'old-user'],
  ]);
  return {
    getItem: async key => values.get(key) ?? null,
    setItem: async (key, value) => {
      values.set(key, value);
    },
    removeItem: async key => {
      values.delete(key);
    },
  };
}

function transport(t, adapter) {
  const store = storage();
  const load = loader({
    '@react-native-async-storage/async-storage': store,
    [path.join(root, 'src/api/config.ts')]: { BASE_URL: 'https://api.example.test/api/v1' },
  });
  const client = load('src/api/client.ts').default;
  const previous = axios.defaults.adapter;
  axios.defaults.adapter = adapter;
  client.defaults.adapter = adapter;
  t.after(() => {
    axios.defaults.adapter = previous;
  });
  return { client, store, load, session: load('src/api/authSession.ts') };
}

function response(config, data) {
  return { config, data, status: 200, statusText: 'OK', headers: {} };
}

function unauthorized(config) {
  return new axios.AxiosError('Expired', 'ERR_BAD_REQUEST', config, undefined, {
    config,
    data: {},
    status: 401,
    statusText: 'Unauthorized',
    headers: {},
  });
}

test('legacy tiers normalize, unknown tiers do not unlock Full, supported repair/upload routes remain', () => {
  const load = loader();
  const { normalizeSubscriptionTier } = load('src/utils/subscriptionTier.ts');
  const { availableScreenNames } = load('src/navigation/routePolicy.ts');
  for (const value of ['full', 'pro', 'master', ' Full '])
    assert.equal(normalizeSubscriptionTier(value), 'full');
  for (const value of ['', 'enterprise', null, undefined])
    assert.equal(normalizeSubscriptionTier(value), null);
  const basic = availableScreenNames('basic');
  assert.ok(basic.has('sales_upload-wizard') && basic.has('inventory_table'));
  assert.ok(!basic.has('inventory_purchase-orders'));
  assert.ok(!availableScreenNames('unknown').has('analytics_waste'));
  assert.ok(availableScreenNames('master').has('inventory_purchase-orders'));
});

test('concurrent expired requests share one refresh and retry with the replacement token', async t => {
  const started = deferred(),
    release = deferred();
  let refreshes = 0;
  const { client, store } = transport(t, async config => {
    if (config.url.endsWith('/auth/refresh')) {
      refreshes += 1;
      started.resolve();
      await release.promise;
      return response(config, { access_token: 'next-token' });
    }
    if (config.headers.Authorization === 'Bearer old-token') throw unauthorized(config);
    return response(config, config.headers.Authorization);
  });
  const pending = Promise.all([
    client.get('/inventory/view'),
    client.get('/dashboard/daily_overview'),
  ]);
  await started.promise;
  release.resolve();
  const results = await pending;
  assert.equal(refreshes, 1);
  assert.deepEqual(
    results.map(result => result.data),
    ['Bearer next-token', 'Bearer next-token']
  );
  assert.equal(await store.getItem('token'), 'next-token');
});

test('refresh finishing after logout/account replacement cannot restore the old identity', async t => {
  const started = deferred(),
    release = deferred();
  const { client, store, session } = transport(t, async config => {
    if (config.url.endsWith('/auth/refresh')) {
      started.resolve();
      await release.promise;
      return response(config, { access_token: 'resurrected-old-token' });
    }
    throw unauthorized(config);
  });
  let cleared = 0;
  session.registerUnauthorizedHandler(() => {
    cleared += 1;
  });
  const pending = assert.rejects(client.get('/inventory/view'));
  await started.promise;
  await session.clearStoredAuthSession();
  await store.setItem('token', 'new-account-token');
  release.resolve();
  await pending;
  assert.equal(await store.getItem('token'), 'new-account-token');
  assert.equal(cleared, 0);
});

test('a replacement token that is rejected clears the session instead of leaving a broken login', async t => {
  const { client, store, session } = transport(t, async config => {
    if (config.url.endsWith('/auth/refresh'))
      return response(config, { access_token: 'also-invalid-token' });
    throw unauthorized(config);
  });
  let cleared = 0;
  session.registerUnauthorizedHandler(() => {
    cleared += 1;
  });
  await assert.rejects(client.get('/inventory/view'));
  assert.equal(await store.getItem('token'), null);
  assert.equal(cleared, 1);
});

test('an old successful response cannot invoke data callbacks after the session changes', async t => {
  const started = deferred(),
    release = deferred();
  const { client, session } = transport(t, async config => {
    started.resolve();
    await release.promise;
    return response(config, { restaurant_id: 1, secret: 'old tenant' });
  });
  const pending = assert.rejects(client.get('/admin/tenant_info'), error => axios.isCancel(error));
  await started.promise;
  await session.clearStoredAuthSession();
  release.resolve();
  await pending;
});

test('login and logout cancel pending queries and clear previous tenant data before reuse', async t => {
  const react = nativeRequire('react');
  const { QueryClient } = nativeRequire('@tanstack/react-query');
  for (const action of ['login', 'logout']) {
    await t.test(action, async () => {
      const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      const store = storage();
      let aborted = false;
      const request = queryClient
        .fetchQuery({
          queryKey: ['pending-old-tenant'],
          queryFn: ({ signal }) =>
            new Promise(() => {
              signal.addEventListener('abort', () => {
                aborted = true;
              });
            }),
        })
        .catch(() => {});
      queryClient.setQueryData(['accountInfo'], { restaurant_id: 1 });
      const load = loader({
        '@react-native-async-storage/async-storage': store,
        '@tanstack/react-query': { useQueryClient: () => queryClient },
        react: {
          ...react,
          useState: initial => [initial, () => {}],
          useCallback: callback => callback,
          useMemo: factory => factory(),
          useEffect: () => {},
        },
        [path.join(root, 'src/api/auth.ts')]: { logout: async () => {} },
      });
      const { AuthProvider } = load('src/contexts/AuthContext.tsx');
      const context = AuthProvider({ children: null }).props.value;
      if (action === 'login') {
        await context.login({ token: 'tenant-2-token', tier: 'full', user: { restaurant_id: 2 } });
        assert.equal(await store.getItem('token'), 'tenant-2-token');
      } else {
        await context.logout();
        assert.equal(await store.getItem('token'), null);
      }
      await request;
      assert.equal(aborted, true);
      assert.equal(queryClient.getQueryCache().getAll().length, 0);
    });
  }
});

test('local logout registers the cookie barrier before asynchronous cache clearing exposes sign-in', async t => {
  const react = nativeRequire('react');
  const { QueryClient } = nativeRequire('@tanstack/react-query');
  const queryClient = new QueryClient();
  queryClient.setQueryData(['accountInfo'], { restaurant_id: 1 });
  const clear = deferred();
  const cacheCleared = deferred();
  const clearCache = queryClient.clear.bind(queryClient);
  queryClient.clear = () => {
    clearCache();
    cacheCleared.resolve();
  };
  queryClient.cancelQueries = () => clear.promise;
  const remoteLogout = deferred();
  const calls = [];
  const previousFetch = global.fetch;
  global.fetch = (url, options) => {
    calls.push({ url, options });
    if (url.endsWith('/auth/logout')) return remoteLogout.promise;
    return Promise.resolve({ ok: true, json: async () => ({ access_token: 'new-login-token' }) });
  };
  t.after(() => {
    global.fetch = previousFetch;
  });
  let stateIndex = 0;
  const tokenUpdates = [];
  const load = loader({
    '@react-native-async-storage/async-storage': storage(),
    '@tanstack/react-query': { useQueryClient: () => queryClient },
    react: {
      ...react,
      useState: initial => {
        const index = stateIndex++;
        return [
          index === 1 ? 'old-login-token' : initial,
          value => {
            if (index === 1) tokenUpdates.push(value);
          },
        ];
      },
      useCallback: callback => callback,
      useMemo: factory => factory(),
      useEffect: () => {},
    },
    [path.join(root, 'src/api/config.ts')]: { BASE_URL: 'https://api.example.test/api/v1' },
  });
  const context = load('src/contexts/AuthContext.tsx').AuthProvider({ children: null }).props.value;
  const logout = context.logout();
  const login = load('src/api/auth.ts').login('next-user', 'password');
  assert.deepEqual(tokenUpdates, [null]);
  assert.equal(calls.length, 1);
  assert.ok(calls[0].url.endsWith('/auth/logout'));
  clear.resolve();
  await cacheCleared.promise;
  assert.equal(queryClient.getQueryCache().getAll().length, 0);
  assert.equal(calls.length, 1);
  remoteLogout.resolve({ ok: true });
  await logout;
  assert.equal((await login).access_token, 'new-login-token');
  assert.ok(calls[1].url.endsWith('/auth/login'));
});

test('sign-in waits for every pending logout, including failures and later registrations', async t => {
  const first = deferred(),
    second = deferred(),
    third = deferred();
  const responses = [first, second, third];
  let loginCalls = 0;
  const previousFetch = global.fetch;
  const previousWarn = console.warn;
  console.warn = () => {};
  global.fetch = url => {
    if (url.endsWith('/auth/logout')) return responses.shift().promise;
    loginCalls += 1;
    return Promise.resolve({ ok: true, json: async () => ({ access_token: 'next-token' }) });
  };
  t.after(() => {
    global.fetch = previousFetch;
    console.warn = previousWarn;
  });
  const auth = loader({
    [path.join(root, 'src/api/config.ts')]: { BASE_URL: 'https://api.example.test/api/v1' },
  })('src/api/auth.ts');
  const firstLogout = auth.logout('one');
  const secondLogout = auth.logout('two');
  const login = auth.login('next', 'password');
  first.resolve({ ok: true });
  await firstLogout;
  assert.equal(loginCalls, 0);
  const thirdLogout = auth.logout('three');
  second.reject(new Error('Offline'));
  await secondLogout;
  await Promise.resolve();
  assert.equal(loginCalls, 0);
  third.resolve({ ok: false, status: 503 });
  await thirdLogout;
  assert.equal((await login).access_token, 'next-token');
  assert.equal(loginCalls, 1);
});

test('a stalled logout is aborted after its bounded timeout and releases sign-in', async t => {
  let fireTimeout;
  let clearedTimeout = false;
  let signal;
  let loginCalls = 0;
  const previous = {
    fetch: global.fetch,
    setTimeout: global.setTimeout,
    clearTimeout: global.clearTimeout,
    warn: console.warn,
  };
  global.setTimeout = (callback, milliseconds) => {
    assert.equal(milliseconds, 15_000);
    fireTimeout = callback;
    return 123;
  };
  global.clearTimeout = id => {
    assert.equal(id, 123);
    clearedTimeout = true;
  };
  console.warn = () => {};
  global.fetch = (url, options) => {
    if (url.endsWith('/auth/logout')) {
      signal = options.signal;
      return new Promise((resolve, reject) => {
        signal.addEventListener('abort', () => reject(new Error('Aborted')));
      });
    }
    loginCalls += 1;
    return Promise.resolve({ ok: true, json: async () => ({ access_token: 'after-timeout' }) });
  };
  t.after(() => {
    global.fetch = previous.fetch;
    global.setTimeout = previous.setTimeout;
    global.clearTimeout = previous.clearTimeout;
    console.warn = previous.warn;
  });
  const auth = loader({
    [path.join(root, 'src/api/config.ts')]: { BASE_URL: 'https://api.example.test/api/v1' },
  })('src/api/auth.ts');
  const logout = auth.logout('old');
  const login = auth.login('new', 'password');
  assert.equal(loginCalls, 0);
  fireTimeout();
  await logout;
  assert.equal((await login).access_token, 'after-timeout');
  assert.equal(signal.aborted, true);
  assert.equal(clearedTimeout, true);
});

test('upload and export API calls use the configured authenticated transport', async t => {
  const calls = [];
  const { load } = transport(t, async config => {
    calls.push({
      url: config.url,
      baseURL: config.baseURL,
      authorization: config.headers.Authorization,
    });
    return {
      ...response(config, { message: 'ok' }),
      headers: { 'content-disposition': 'attachment; filename="sales.xlsx"' },
    };
  });
  const dashboard = load('src/api/dashboard.ts');
  await dashboard.uploadSalesData(new Blob(['sales']), false);
  await dashboard.uploadMenuCSV(new Blob(['menu']));
  const report = await load('src/api/forecast.ts').downloadSalesExplorerExcel(
    '2026-10-01',
    '2026-10-22'
  );
  assert.equal(report.filename, 'sales.xlsx');
  assert.deepEqual(
    calls.map(call => call.url),
    [
      '/dashboard/upload-sales-data',
      '/dashboard/upload-csv',
      '/sales_forecast/sales_explorer/download_excel?start_date=2026-10-01&end_date=2026-10-22',
    ]
  );
  for (const call of calls) {
    assert.equal(call.baseURL, 'https://api.example.test/api/v1');
    assert.equal(call.authorization, 'Bearer old-token');
  }
});

test('prep transport maps schedule aliases and sends only backend-supported patch fields', async () => {
  const calls = [];
  const row = {
    prep_id: 7,
    batch_recipe_id: 9,
    prep_date: '2026-10-22',
    quantity_needed: 2.5,
    status: 'scheduled',
  };
  const api = loader({
    [path.join(root, 'src/api/index.ts')]: {
      get: async () => [row],
      post: async (url, data) => {
        calls.push({ url, data });
        return row;
      },
      patch: async (url, data) => {
        calls.push({ url, data });
        return { prep_id: 7, status: data.status };
      },
    },
  })('src/api/prep.ts');
  const created = await api.createPrepSchedule({
    batch_recipe_id: 9,
    scheduled_date: '2026-10-22',
    quantity_to_prep: 2.5,
  });
  assert.equal(created.scheduled_date, '2026-10-22');
  assert.equal(created.quantity_to_prep, 2.5);
  assert.equal((await api.getPrepSchedule())[0].quantity_to_prep, 2.5);
  assert.equal(calls[0].data.prep_date, '2026-10-22');
  assert.ok(!Object.hasOwn(calls[0].data, 'scheduled_date'));
  await api.updatePrepSchedule({
    prep_id: 7,
    status: 'completed',
    prep_batch_count: 1.5,
    quantity_prepped: 999,
  });
  assert.deepEqual(calls[1].data, {
    status: 'completed',
    prep_time_minutes_actual: undefined,
    prep_batch_count: 1.5,
  });
});

test('menu retirement and supplier archive use supported backend operations', async t => {
  const calls = [];
  const { load } = transport(t, async config => {
    calls.push({ method: config.method, url: config.url, data: config.data });
    return response(config, {});
  });
  await load('src/api/menu.ts').deleteMenuItem(19);
  await load('src/api/inventory.ts').archiveSupplier(23);
  assert.equal(calls[0].method, 'delete');
  assert.equal(calls[0].url, '/dashboard/delete/19');
  assert.equal(calls[1].method, 'patch');
  assert.equal(calls[1].url, '/inventory/update-supplier');
  assert.deepEqual(JSON.parse(calls[1].data), { supplier_id: 23, is_active: false });
});

test('batch editing preserves nested component identity and rejects fabricated quantities/yields', () => {
  const { batchRecipePayload } = loader()('src/pages/prep/batchRecipeForm.ts');
  const form = {
    name: 'Sauce',
    description: '',
    yield_quantity: '2',
    yield_unit: 'kg',
    estimated_prep_time_minutes: '',
    shelf_life_days: '3',
    ingredients: [
      { reference_id: 11, ingredient_type: 'ingredient', quantity_used: '0.5', unit: 'kg' },
      { reference_id: 11, ingredient_type: 'batch', quantity_used: '1.5', unit: 'kg' },
    ],
  };
  assert.deepEqual(
    batchRecipePayload(form).ingredients.map(item => [
      item.reference_id,
      item.ingredient_type,
      item.quantity_used,
    ]),
    [
      [11, 'ingredient', 0.5],
      [11, 'batch', 1.5],
    ]
  );
  for (const yield_quantity of ['', '0', '-1', 'Infinity', 'NaN'])
    assert.throws(() => batchRecipePayload({ ...form, yield_quantity }));
  assert.throws(() =>
    batchRecipePayload({ ...form, ingredients: [{ ...form.ingredients[0], quantity_used: '' }] })
  );
});

test('receiving uses real order-line IDs, actual receipt dates and finite positive quantities', () => {
  const { receiptDraftFor, receiptPayload, formatReceiptSummary } = loader()(
    'src/pages/inventory/receiving.ts'
  );
  const order = {
    order_id: 45,
    expected_delivery_date: '2026-11-01',
    items: [
      {
        order_item_id: 891,
        ingredient_name: 'Flour',
        quantity_ordered: 10,
        quantity_received: null,
        unit: 'kg',
      },
    ],
  };
  const draft = receiptDraftFor(order, '2026-10-22');
  assert.equal(draft.deliveryDate, '2026-10-22');
  assert.deepEqual(receiptPayload(draft), {
    actual_delivery_date: '2026-10-22',
    received_items: [{ order_item_id: 891, quantity_received: 10 }],
  });
  for (const quantity_received of ['', '0', '-1', 'Infinity', 'NaN']) {
    assert.throws(() =>
      receiptPayload({ ...draft, items: [{ ...draft.items[0], quantity_received }] })
    );
  }
  assert.throws(() => receiptPayload({ ...draft, items: [draft.items[0], draft.items[0]] }));
  const replay = receiptDraftFor({
    ...order,
    actual_delivery_date: '2026-10-20',
    items: [{ ...order.items[0], quantity_received: 8 }],
  });
  assert.equal(replay.deliveryDate, '2026-10-20');
  assert.equal(receiptPayload(replay).received_items[0].quantity_received, 8);
  assert.match(
    formatReceiptSummary({
      order_id: 45,
      receipt_mode: 'already_received',
      actual_delivery_date: '2026-10-20',
    }),
    /already received/
  );
});
