const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { createRequire } = require('node:module');
const root = path.resolve(__dirname, '..');
const nativeRequire = createRequire(path.join(root, 'package.json'));
const ts = nativeRequire('typescript');
function loader(overrides = {}) {
  const cache = new Map();
  function load(relative) {
    const file = path.resolve(root, relative);
    if (Object.hasOwn(overrides, file)) return overrides[file];
    if (cache.has(file)) return cache.get(file).exports;
    const module = { exports: {} };
    cache.set(file, module);
    const code = ts.transpileModule(fs.readFileSync(file, 'utf8'), {
      fileName: file,
      compilerOptions: {
        target: ts.ScriptTarget.ES2022,
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
      },
    }).outputText;
    function requireModule(name) {
      if (Object.hasOwn(overrides, name)) return overrides[name];
      if (!name.startsWith('.')) return nativeRequire(name);
      const base = path.resolve(path.dirname(file), name);
      const target = ['.ts', '.tsx', '/index.ts', '/index.tsx']
        .map(s => base + s)
        .find(fs.existsSync);
      if (!target) throw new Error(`Unresolved ${name}`);
      return load(target);
    }
    vm.runInThisContext(`(function(require,module,exports){${code}\n})`, { filename: file })(
      requireModule,
      module,
      module.exports
    );
    return module.exports;
  }
  return load;
}
const load = loader();
const { palettes } = load('src/ui/tokens.ts');
function contrast(a, b) {
  const luminance = color => {
    const [r, g, b] = color
      .slice(1)
      .match(/../g)
      .map(hex => parseInt(hex, 16) / 255)
      .map(v => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  };
  const x = luminance(a),
    y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
test('native graphite/amber text, controls, status and chart colors meet contrast requirements in both appearances', () => {
  for (const [name, p] of Object.entries(palettes)) {
    for (const surface of ['background', 'surface', 'raised']) {
      for (const text of ['text', 'muted', 'accent'])
        assert.ok(contrast(p[text], p[surface]) >= 4.5, `${name} ${text}/${surface}`);
    }
    assert.ok(contrast(p.onAccent, p.accent) >= 4.5, `${name} action text`);
    assert.ok(contrast(p.controlBorder, p.surface) >= 3, `${name} field boundary`);
    for (const status of ['success', 'warning', 'error', 'info'])
      assert.ok(contrast(p[status], p[status + 'Container']) >= 4.5, `${name} ${status}`);
    for (const color of p.chart) {
      assert.ok(contrast(color, p.surface) >= 3, `${name} chart mark`);
      assert.ok(contrast(p.onAccent, color) >= 4.5, `${name} treemap label`);
    }
  }
});
test('appearance falls back to dark while preserving explicit light, live system choice and zero auto logout', () => {
  const { normalizePreferences, resolveAppearance } = load('src/utils/appearance.ts');
  assert.equal(normalizePreferences(null).theme, 'dark');
  assert.deepEqual(normalizePreferences({ theme: 'system', auto_logout_minutes: 0 }), {
    theme: 'system',
    auto_logout_minutes: 0,
  });
  assert.equal(normalizePreferences({ theme: 'bogus', auto_logout_minutes: NaN }).theme, 'dark');
  assert.equal(
    normalizePreferences({}, { theme: 'light', auto_logout_minutes: 60 }).theme,
    'light'
  );
  assert.equal(resolveAppearance('light', 'dark'), 'light');
  assert.equal(resolveAppearance('dark', 'light'), 'dark');
  assert.equal(resolveAppearance('system', 'light'), 'light');
  assert.equal(resolveAppearance('system', 'dark'), 'dark');
  assert.equal(resolveAppearance('system', null), 'dark');
});
test('treemap tiles retain real values, proportional area, bounded geometry and non-overlapping coverage', () => {
  const { layoutTreemap, chartSummary } = load('src/ui/chartData.ts');
  const values = [
    { label: 'Soup', value: 50 },
    { label: 'Salad', value: 30 },
    { label: 'Rice', value: 20 },
    { label: 'Invalid', value: NaN },
    { label: 'Empty', value: 0 },
  ];
  const cells = layoutTreemap(values, 400, 240);
  assert.equal(cells.length, 3);
  for (const c of cells) {
    assert.ok(c.x >= 0 && c.y >= 0 && c.x + c.width <= 400.00001 && c.y + c.height <= 240.00001);
    assert.ok(Math.abs(c.width * c.height - (400 * 240 * c.value) / 100) < 0.0001);
    for (const other of cells.filter(o => o !== c))
      assert.ok(
        Math.min(c.x + c.width, other.x + other.width) - Math.max(c.x, other.x) < 0.00001 ||
          Math.min(c.y + c.height, other.y + other.height) - Math.max(c.y, other.y) < 0.00001
      );
  }
  assert.match(chartSummary(values), /Range 0 to 50/);
  assert.doesNotMatch(chartSummary(values), /NaN|Invalid/);
  assert.equal(chartSummary([]), 'No plotted values available.');
  assert.deepEqual(layoutTreemap(values, 0, 100), []);
});
test('native controls preserve callbacks, nested APIs and touch targets while appearance changes invalidate styles', () => {
  const react = nativeRequire('react');
  let theme = { colors: palettes.dark };
  const card = Object.assign(() => {}, {
    Content: () => {},
    Title: () => {},
    Cover: () => {},
    Actions: () => {},
  });
  const input = Object.assign(() => {}, { Icon: () => {}, Affix: () => {} });
  const paper = {
    useTheme: () => theme,
    Card: card,
    TextInput: input,
    Dialog: Object.assign(() => {}, {
      Title: () => {},
      Content: () => {},
      ScrollArea: () => {},
      Actions: () => {},
      Icon: () => {},
    }),
    Avatar: {},
  };
  const local = loader({
    react: { ...react, useMemo: factory => factory() },
    'react-native-paper': paper,
    'react-native': { StyleSheet: { create: value => value } },
  });
  const ui = local('src/ui/index.tsx');
  const onPress = () => 'receive';
  const button = ui.Button({ onPress, contentStyle: { minHeight: 20 } });
  assert.equal(button.props.onPress, onPress);
  assert.equal(button.props.contentStyle.at(-1).minHeight, 44);
  assert.equal(ui.IconButton({ onPress }).props.style.at(-1).width, 44);
  assert.equal(ui.Card.Content, card.Content);
  assert.equal(ui.TextInput.Icon, input.Icon);
  const styles = ui.createStyles(value => ({ row: { color: value.colors.text } }));
  assert.equal(styles().row.color, palettes.dark.text);
  theme = { colors: palettes.light };
  assert.equal(styles().row.color, palettes.light.text);
});
test('daily overview chooses the Full report and keeps Basic requests separate in the query cache', async () => {
  let tier = 'full';
  let query;
  const full = async () => ({ inventory_summary: { total_items: 12 } });
  const basic = async () => ({ forecasted_sales_today: 0 });
  const local = loader({
    react: { useContext: () => ({ tier }) },
    '@tanstack/react-query': {
      useQuery: options => {
        query = options;
        return { data: null, isLoading: false };
      },
    },
    [path.join(root, 'src/contexts/AuthContext.tsx')]: { AuthContext: {} },
    [path.join(root, 'src/api/dashboard.ts')]: {
      getFullDailyOverview: full,
      getDailyOverview: basic,
    },
  });
  const { useDailyOverview } = local('src/pages/dashboard/hooks/useDailyOverview.ts');
  useDailyOverview('refresh');
  assert.equal(query.queryFn, full);
  assert.equal(query.queryKey[1], 'full');
  assert.equal((await query.queryFn()).inventory_summary.total_items, 12);
  tier = 'basic';
  useDailyOverview('refresh');
  assert.equal(query.queryFn, basic);
  assert.equal(query.queryKey[1], 'basic');
});
test('spreadsheet bytes survive native Blob fallback and private files remain until sharing completes', async () => {
  let done, file, bytes, options;
  const shared = new Promise(resolve => {
    done = resolve;
  });
  const oldReader = global.FileReader;
  global.FileReader = class {
    readAsArrayBuffer() {
      this.result = Uint8Array.of(80, 75, 3, 4).buffer;
      this.onload();
    }
  };
  try {
    const local = loader({
      'expo-file-system': {
        Paths: { cache: 'file:///private/cache' },
        File: class {
          constructor(base, name) {
            file = this;
            this.uri = base + '/' + name;
            this.exists = false;
          }
          write(value) {
            bytes = value;
            this.exists = true;
          }
          delete() {
            this.exists = false;
          }
        },
      },
      'expo-sharing': {
        isAvailableAsync: async () => true,
        shareAsync: async (uri, value) => {
          assert.equal(uri, file.uri);
          options = value;
          await shared;
        },
      },
    });
    const task = local('src/utils/shareDownload.ts').shareDownload({
      blob: { type: '' },
      filename: '../../sales.xlsx',
    });
    await new Promise(resolve => setImmediate(resolve));
    assert.deepEqual([...bytes], [80, 75, 3, 4]);
    assert.ok(file.exists);
    assert.ok(file.uri.endsWith('sales.xlsx'));
    assert.ok(!file.uri.includes('..'));
    assert.match(options.mimeType, /spreadsheetml/);
    done();
    await task;
    assert.equal(file.exists, false);
  } finally {
    global.FileReader = oldReader;
  }
});
test('share failure cleans the private file and unsupported sharing reports an honest failure', async () => {
  let deleted = false;
  const local = loader({
    'expo-file-system': {
      Paths: { cache: 'file:///cache' },
      File: class {
        exists = true;
        write() {}
        delete() {
          deleted = true;
        }
      },
    },
    'expo-sharing': {
      isAvailableAsync: async () => true,
      shareAsync: async () => {
        throw new Error('Share failed');
      },
    },
  });
  await assert.rejects(
    local('src/utils/shareDownload.ts').shareDownload({
      blob: { arrayBuffer: async () => new ArrayBuffer(0) },
      filename: 'sales.xlsx',
    }),
    /Share failed/
  );
  assert.ok(deleted);
  const unavailable = loader({
    'expo-file-system': {},
    'expo-sharing': { isAvailableAsync: async () => false },
  });
  await assert.rejects(
    unavailable('src/utils/shareDownload.ts').shareDownload({ filename: 'sales.xlsx' }),
    /unavailable/
  );
});
test('native source uses semantic tokens and themed primitives rather than scattered literal colors', () => {
  function visit(dir) {
    return fs
      .readdirSync(dir, { withFileTypes: true })
      .flatMap(entry =>
        entry.isDirectory() ? visit(path.join(dir, entry.name)) : [path.join(dir, entry.name)]
      );
  }
  for (const file of visit(path.join(root, 'src')).filter(file => /\.tsx?$/.test(file))) {
    const source = fs.readFileSync(file, 'utf8');
    if (!file.endsWith('/ui/tokens.ts'))
      assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b|rgba?\(|hsla?\(/, path.relative(root, file));
    if (!file.includes('/ui/') && !file.endsWith('/theme.ts'))
      assert.doesNotMatch(source, /from ['"]react-native-paper['"]/, path.relative(root, file));
    assert.doesNotMatch(
      source,
      /VictoryTheme\.material|Template download requested|estimatedProgress|Weather OK|Data Synced/
    );
  }
});

test('demo notice is enabled only by the authenticated restaurant metadata boolean', () => {
  let data;
  let options;
  const local = loader({
    '@tanstack/react-query': {
      useQuery: value => {
        options = value;
        return { data };
      },
    },
    [path.join(root, 'src/api/settings.ts')]: { getRestaurantSettings: () => {} },
  });
  const { useDemoMode } = local('src/hooks/useDemoMode.ts');
  for (const value of [
    undefined,
    {},
    { settings: {} },
    { settings: { prepiq_rolling_demo: { enabled: false } } },
    { settings: { prepiq_rolling_demo: { enabled: 'true' } } },
  ]) {
    data = value;
    assert.equal(useDemoMode(), false);
  }
  data = { settings: { prepiq_rolling_demo: { enabled: true } } };
  assert.equal(useDemoMode(), true);
  assert.deepEqual(options.queryKey, ['restaurantSettings']);
  assert.equal(options.staleTime, 300000);
});

test('unobserved forecast accuracy stays missing and equal item names preserve distinct identities', () => {
  const { accuracyPercent, forecastAccuracySeries } = load('src/utils/forecastAccuracy.ts');
  for (const missing of [null, undefined, '', NaN, Infinity])
    assert.equal(accuracyPercent(missing), null);
  assert.equal(accuracyPercent(0), 100);
  assert.equal(accuracyPercent(25), 75);
  const series = forecastAccuracySeries([
    { menu_item_id: 7, menu_item_name: 'Soup', date: '2026-10-26', error_percentage: 20 },
    { menu_item_id: 7, menu_item_name: 'Soup', date: '2026-10-27', error_percentage: null },
    { menu_item_id: 8, menu_item_name: 'Soup', date: '2026-10-27', error_percentage: 10 },
  ]);
  assert.deepEqual(
    series.map(row => row.key),
    [7, 8]
  );
  assert.deepEqual(
    series[0].points.map(point => point.y),
    [80, null]
  );
  assert.deepEqual(
    series[1].points.map(point => point.y),
    [null, 90]
  );
});

test('waste type selection keeps actual daily totals instead of estimating fabricated per-type days', () => {
  let state = 0;
  const trend = [{ bucket_start: '2026-10-27', total_cost: 100, total_quantity: 10 }];
  const types = [
    { key: 'expired', usage_type: 'expired', total_cost: 80 },
    { key: 'prep', usage_type: 'prep', total_cost: 20 },
  ];
  const local = loader({
    react: { useState: initial => [state++ === 2 ? 'expired' : initial, () => {}] },
    '@tanstack/react-query': {
      useQuery: () => ({ data: { trend, by_type: types, total_waste_cost: 100 } }),
    },
    [path.join(root, 'src/api/analytics.ts')]: {},
  });
  const result = local('src/pages/analytics/hooks/useWasteDashboard.ts').useWasteDashboard();
  assert.equal(result.filteredTrend, trend);
  assert.equal(result.filteredTrend[0].total_cost, 100);
  assert.deepEqual(result.filteredTypes, [types[0]]);
});

test('theme hooks are never called inside plain calculation helpers or render callbacks', () => {
  function visit(dir) {
    return fs
      .readdirSync(dir, { withFileTypes: true })
      .flatMap(entry =>
        entry.isDirectory() ? visit(path.join(dir, entry.name)) : [path.join(dir, entry.name)]
      );
  }
  for (const file of visit(path.join(root, 'src')).filter(file => /\.tsx?$/.test(file))) {
    const source = ts.createSourceFile(
      file,
      fs.readFileSync(file, 'utf8'),
      ts.ScriptTarget.Latest,
      true
    );
    function walk(node) {
      if (
        ts.isCallExpression(node) &&
        ts.isIdentifier(node.expression) &&
        /^use[A-Z]/.test(node.expression.text)
      ) {
        let owner = node.parent;
        while (owner && !ts.isFunctionLike(owner)) owner = owner.parent;
        if (owner) {
          const name =
            owner.name?.getText(source) ||
            owner.parent?.name?.getText(source) ||
            (ts.isCallExpression(owner.parent) &&
            ['forwardRef', 'memo'].includes(owner.parent.expression.getText(source))
              ? owner.parent.parent?.name?.getText(source)
              : '') ||
            '';
          assert.match(
            name,
            /^(use[A-Z]|[A-Z])/,
            `${path.relative(root, file)} hook ${node.expression.text} in ${name || 'anonymous callback'}`
          );
        }
      }
      ts.forEachChild(node, walk);
    }
    walk(source);
  }
});

test('a malformed stored identity clears sign-in without discarding the explicit local appearance', async () => {
  const react = nativeRequire('react');
  const effects = [];
  const values = new Map([
    ['token', 'stale'],
    ['user', '{invalid'],
    ['tier', 'full'],
    ['preferences', JSON.stringify({ theme: 'light', auto_logout_minutes: 0 })],
  ]);
  const updates = [];
  const local = loader({
    react: {
      ...react,
      useState: initial => [initial, value => updates.push(value)],
      useCallback: value => value,
      useMemo: factory => factory(),
      useEffect: callback => effects.push(callback),
    },
    'react-native': { useColorScheme: () => 'dark' },
    '@tanstack/react-query': {
      useQueryClient: () => ({ cancelQueries: async () => {}, clear: () => {} }),
    },
    '@react-native-async-storage/async-storage': {
      getItem: async key => values.get(key) ?? null,
      setItem: async (key, value) => values.set(key, value),
      removeItem: async key => values.delete(key),
    },
    [path.join(root, 'src/api/auth.ts')]: {},
  });
  local('src/contexts/AuthContext.tsx').AuthProvider({ children: null });
  effects[0]();
  await new Promise(resolve => setImmediate(resolve));
  assert.ok(updates.some(value => value?.theme === 'light' && value.auto_logout_minutes === 0));
  assert.equal(values.has('token'), false);
});

function hookState() {
  const React = nativeRequire('react');
  const slots = [];
  let cursor = 0;
  return {
    react: {
      ...React,
      useState(initial) {
        const index = cursor++;
        if (!(index in slots)) slots[index] = typeof initial === 'function' ? initial() : initial;
        return [
          slots[index],
          next => {
            slots[index] = typeof next === 'function' ? next(slots[index]) : next;
          },
        ];
      },
      useRef(initial) {
        const index = cursor++;
        if (!(index in slots)) slots[index] = { current: initial };
        return slots[index];
      },
      useMemo: calculate => calculate(),
      useCallback: callback => callback,
      useEffect: () => {},
    },
    render(callback) {
      cursor = 0;
      return callback();
    },
  };
}
function findElement(element, predicate) {
  if (Array.isArray(element)) {
    for (const child of element) {
      const found = findElement(child, predicate);
      if (found) return found;
    }
    return null;
  }
  if (!element?.props) return null;
  return predicate(element) ? element : findElement(element.props.children, predicate);
}
const employeeRoles = [
  { role_id: 1, name: 'Admin' },
  { role_id: 2, name: 'Manager' },
];
const existingEmployee = {
  employee_id: 7,
  name: 'Morgan',
  username: 'morgan',
  email: 'morgan@example.test',
  phone: null,
  pay_rate: '0.00',
  employment_type: 'salary',
  role_id: 2,
  is_active: true,
};

test('employee creation sends every required backend field, explicitly nullable values and the selected role', async () => {
  const { employeeDraft, employeePayload } = load('src/pages/admin/employeeForm.ts');
  const blank = employeeDraft(null);
  assert.equal(blank.role_id, null);
  const form = {
    ...blank,
    name: ' Morgan ',
    username: ' morgan ',
    email: 'morgan@example.test',
    password: 'test-only-password',
  };
  assert.throws(() => employeePayload(form, employeeRoles, true), /Choose a role/);
  const payload = employeePayload({ ...form, role_id: 2 }, employeeRoles, true);
  assert.deepEqual(payload, {
    name: 'Morgan',
    email: 'morgan@example.test',
    username: 'morgan',
    phone: null,
    pay_rate: null,
    employment_type: 'hourly',
    role_id: 2,
    password: 'test-only-password',
  });
  let request;
  const local = loader({
    [path.join(root, 'src/api/index.ts')]: {
      post: async (url, body) => {
        request = { url, body };
        return existingEmployee;
      },
    },
  });
  await local('src/api/admin.ts').createEmployee(payload);
  assert.equal(request.url, '/admin/employees');
  assert.deepEqual(request.body, payload);
  assert.throws(
    () => employeePayload({ ...form, role_id: 2, password: '' }, employeeRoles, true),
    /password is required/
  );
});

test('employee editing preserves zero pay, existing role and activity while an empty password leaves the hash unchanged', () => {
  const { employeeDraft, employeePayload } = load('src/pages/admin/employeeForm.ts');
  const draft = employeeDraft(existingEmployee);
  const payload = employeePayload(draft, employeeRoles, false);
  assert.equal(payload.pay_rate, 0);
  assert.equal(payload.phone, null);
  assert.equal(payload.role_id, 2);
  assert.equal(payload.employment_type, 'salary');
  assert.equal(payload.is_active, true);
  assert.equal(Object.hasOwn(payload, 'password'), false);
  assert.equal(
    employeePayload(
      { ...draft, password: 'new-test-password', is_active: false },
      employeeRoles,
      false
    ).password,
    'new-test-password'
  );
  for (const invalid of ['NaN', 'Infinity', '-1'])
    assert.throws(
      () => employeePayload({ ...draft, pay_rate: invalid }, employeeRoles, false),
      /Pay rate/
    );
  assert.throws(
    () => employeePayload({ ...draft, role_id: 99 }, employeeRoles, false),
    /Choose a role/
  );
});

test('employee editor prevents concurrent saves and pending dismissal, retains a rejected draft and can retry', async () => {
  const state = hookState();
  let reject;
  let requests = 0,
    closed = 0,
    saved = 0;
  const first = new Promise((resolve, fail) => {
    reject = fail;
  });
  const options = {
    employee: null,
    roles: employeeRoles,
    addEmployee: async () => {
      requests++;
      return requests === 1 ? first : existingEmployee;
    },
    editEmployee: async () => {
      throw Error('wrong operation');
    },
    onClose: () => closed++,
    onSaved: () => saved++,
  };
  const local = loader({ react: state.react });
  const useEditor = local('src/pages/admin/hooks/useEmployeeEditor.ts').useEmployeeEditor;
  const render = () => state.render(() => useEditor(options));
  let h = render();
  for (const [field, value] of Object.entries({
    name: 'Morgan',
    username: 'morgan',
    email: 'morgan@example.test',
    password: 'test-only-password',
    role_id: 2,
  }))
    h.change(field, value);
  h = render();
  const original = { ...h.form };
  const request = h.save();
  await h.save();
  h.close();
  h.change('name', 'Overwritten while pending');
  h = render();
  assert.equal(h.pending, true);
  assert.equal(requests, 1);
  assert.equal(closed, 0);
  assert.deepEqual(h.form, original);
  reject({ response: { data: { detail: 'Username is already in use' } } });
  await request;
  h = render();
  assert.equal(h.pending, false);
  assert.equal(h.error, 'Username is already in use');
  assert.deepEqual(h.form, original);
  assert.equal(saved, 0);
  await h.save();
  h = render();
  assert.equal(saved, 1);
  assert.equal(h.pending, false);
  assert.equal(h.error, '');
  h.close();
  assert.equal(closed, 1);
});

test('tenant hours allow next-day closing and require valid times only on open days', async () => {
  const { tenantInfoSchema } = load('src/pages/admin/tenantForm.ts');
  const profile = {
    name: 'Evening cafe',
    email: 'cafe@example.test',
    hours_of_operation: [
      { day: 'Monday', is_closed: false, open_time: '18:00', close_time: '02:00' },
      { day: 'Tuesday', is_closed: true, open_time: '', close_time: '' },
    ],
  };
  assert.deepEqual(
    (await tenantInfoSchema.validate(profile)).hours_of_operation,
    profile.hours_of_operation
  );
  await assert.rejects(
    tenantInfoSchema.validate({
      ...profile,
      hours_of_operation: [{ day: 'Monday', is_closed: false, open_time: '', close_time: '02:00' }],
    }),
    /times are required/
  );
  await assert.rejects(
    tenantInfoSchema.validate({
      ...profile,
      hours_of_operation: [
        { day: 'Monday', is_closed: false, open_time: '25:00', close_time: '02:00' },
      ],
    }),
    /HH:MM/
  );
});

test('tenant save failures remain rejected at the screen boundary instead of closing the dialog', async () => {
  const state = hookState();
  let updates = 0;
  const profile = {
    name: 'Cafe',
    email: 'cafe@example.test',
    subscription_tier: 'full',
    subscription_status: 'active',
    hours_of_operation: [],
  };
  const TenantModal = () => null;
  const Card = Object.assign(() => null, {
    Title: () => null,
    Content: () => null,
    Actions: () => null,
  });
  const ui = {
    useTheme: () => ({ colors: { elevation: {} } }),
    createStyles: () => () => ({}),
    Card,
    Avatar: { Icon: () => null },
    List: { Item: () => null, Icon: () => null },
  };
  const local = loader({
    react: state.react,
    'react-native': {},
    [path.join(root, 'src/ui/index.tsx')]: ui,
    [path.join(root, 'src/pages/admin/hooks/useTenantInfo.ts')]: {
      __esModule: true,
      default: () => ({
        info: profile,
        saveTenantInfo: async () => {
          updates++;
          throw new Error('Profile save failed');
        },
      }),
    },
    [path.join(root, 'src/pages/admin/components/TenantModal.tsx')]: {
      __esModule: true,
      default: TenantModal,
    },
  });
  const Screen = local('src/pages/admin/components/TenantInfoBasic.tsx').default;
  let element = state.render(() => Screen());
  // Open the real screen's editor action; the real callback must propagate its rejection.
  findElement(element, item => item.props.children === 'Edit Info').props.onPress();
  element = state.render(() => Screen());
  const dialog = findElement(element, item => item.type === TenantModal);
  await assert.rejects(dialog.props.onSave(profile), /Profile save failed/);
  assert.equal(updates, 1);
  element = state.render(() => Screen());
  assert.ok(findElement(element, item => item.type === TenantModal));
});

test('tenant dialog blocks pending back/dismissal and preserves its draft with an inline server error', async () => {
  const state = hookState();
  let reject,
    calls = 0,
    closed = 0;
  const request = new Promise((resolve, fail) => {
    reject = fail;
  });
  const profile = {
    name: 'Evening cafe',
    email: 'cafe@example.test',
    hours_of_operation: [
      { day: 'Monday', is_closed: false, open_time: '18:00', close_time: '02:00' },
    ],
  };
  const Formik = () => null;
  const ui = new Proxy(
    {
      useTheme: () => ({ colors: palettes.dark }),
      createStyles: () => () => ({}),
      List: { Subheader: 'subheader' },
    },
    { get: (target, key) => target[key] || 'control' }
  );
  const local = loader({
    react: state.react,
    'react-native': { Modal: 'modal', ScrollView: 'scroll', View: 'view' },
    formik: { Formik, getIn: nativeRequire('formik').getIn },
    [path.join(root, 'src/ui/index.tsx')]: ui,
  });
  const Dialog = local('src/pages/admin/components/TenantModal.tsx').default;
  const props = {
    visible: true,
    initialData: profile,
    onClose: () => closed++,
    onSave: async values => {
      calls++;
      assert.equal(values, profile);
      await request;
    },
  };
  let element = state.render(() => Dialog(props));
  let formik = findElement(element, item => item.type === Formik);
  const save = formik.props.onSubmit(profile, { setSubmitting() {} });
  await formik.props.onSubmit(profile, { setSubmitting() {} });
  element.props.onRequestClose();
  assert.equal(calls, 1);
  assert.equal(closed, 0);
  element = state.render(() => Dialog(props));
  formik = findElement(element, item => item.type === Formik);
  const bodyProps = {
    values: profile,
    handleChange: () => () => {},
    handleBlur: () => () => {},
    handleSubmit() {},
    errors: {},
    touched: {},
    isSubmitting: false,
    setFieldValue() {},
  };
  let body = formik.props.children(bodyProps);
  assert.equal(findElement(body, item => item.props.children === 'Cancel').props.disabled, true);
  reject(new Error('Profile could not be saved'));
  await save;
  element = state.render(() => Dialog(props));
  formik = findElement(element, item => item.type === Formik);
  assert.equal(formik.props.initialValues, profile);
  body = formik.props.children(bodyProps);
  assert.equal(
    findElement(body, item => item.props.accessibilityRole === 'alert').props.children,
    'Profile could not be saved'
  );
  assert.equal(findElement(body, item => item.props.label === 'Name').props.value, 'Evening cafe');
  element.props.onRequestClose();
  assert.equal(closed, 1);
});

test('asynchronous SDK58 file writes finish before sharing or cache cleanup begins', async () => {
  let finishWrite,
    finishShare,
    file,
    shares = 0,
    deletes = 0;
  const writing = new Promise(resolve => {
    finishWrite = resolve;
  });
  const sharing = new Promise(resolve => {
    finishShare = resolve;
  });
  const local = loader({
    'expo-file-system': {
      Paths: { cache: 'file:///cache' },
      File: class {
        constructor() {
          file = this;
          this.uri = 'file:///cache/sales.xlsx';
          this.exists = false;
        }
        async write(bytes) {
          assert.deepEqual([...bytes], [80, 75]);
          await writing;
          this.exists = true;
        }
        delete() {
          deletes++;
          this.exists = false;
        }
      },
    },
    'expo-sharing': {
      isAvailableAsync: async () => true,
      shareAsync: async () => {
        shares++;
        assert.ok(file.exists);
        await sharing;
      },
    },
  });
  const download = local('src/utils/shareDownload.ts').shareDownload({
    blob: { arrayBuffer: async () => Uint8Array.of(80, 75).buffer },
    filename: 'sales.xlsx',
  });
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(shares, 0);
  assert.equal(deletes, 0);
  finishWrite();
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(shares, 1);
  assert.equal(deletes, 0);
  finishShare();
  await download;
  assert.equal(deletes, 1);
  assert.equal(file.exists, false);
});

test('a rejected asynchronous native file write prevents sharing and cleans a partial file', async () => {
  let failWrite,
    file,
    shares = 0,
    deletes = 0;
  const writing = new Promise((resolve, reject) => {
    failWrite = reject;
  });
  const local = loader({
    'expo-file-system': {
      Paths: { cache: 'file:///cache' },
      File: class {
        constructor() {
          file = this;
          this.exists = false;
        }
        async write() {
          this.exists = true;
          await writing;
        }
        delete() {
          deletes++;
          this.exists = false;
        }
      },
    },
    'expo-sharing': {
      isAvailableAsync: async () => true,
      shareAsync: async () => {
        shares++;
      },
    },
  });
  const download = local('src/utils/shareDownload.ts').shareDownload({
    blob: { arrayBuffer: async () => new ArrayBuffer(0) },
    filename: 'sales.xlsx',
  });
  const rejected = assert.rejects(download, /Disk write failed/);
  await new Promise(resolve => setImmediate(resolve));
  assert.equal(shares, 0);
  assert.equal(deletes, 0);
  failWrite(new Error('Disk write failed'));
  await rejected;
  assert.equal(shares, 0);
  assert.equal(deletes, 1);
  assert.equal(file.exists, false);
});
