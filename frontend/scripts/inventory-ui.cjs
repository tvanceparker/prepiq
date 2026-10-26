// Source inventory is a migration checklist, not proof of runtime accessibility.
const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '../src');
const walk = directory =>
  fs
    .readdirSync(directory, { withFileTypes: true })
    .flatMap(entry =>
      entry.isDirectory()
        ? walk(path.join(directory, entry.name))
        : [path.join(directory, entry.name)]
    );
const files = walk(root).filter(
  file =>
    /\.[jt]sx?$/.test(file) &&
    !/\.(test|spec)\.|\.d\.ts$/.test(file) &&
    !file.endsWith('setupTests.js')
);
const routeSource = fs.readFileSync(path.join(root, 'routes/AppRoutes.tsx'), 'utf8');
const componentPaths = new Map(
  [
    ...routeSource.matchAll(/const\s+(\w+)\s*=\s*React\.lazy\(\(\)\s*=>\s*import\('([^']+)'\)/g),
  ].map(match => [match[1], path.resolve(root, 'routes', match[2]) + '.tsx'])
);
const routes = new Map();
for (const match of routeSource.matchAll(/<Route\s+path="([^"]+)"\s+element=\{<(\w+)/g)) {
  const file = componentPaths.get(match[2]);
  if (file) routes.set(file, [...(routes.get(file) || []), match[1]]);
}
const pilots = new Set([
  'pages/dashboard/DailyOverview.tsx',
  'pages/inventory/InventoryTable.tsx',
  'pages/inventory/PurchaseOrders.tsx',
]);
const records = [
  [
    'module',
    'routes',
    'category',
    'component_elements',
    'loading_signals',
    'error_signals',
    'empty_signals',
    'access_signals',
    'migration_status',
  ],
];
for (const file of files.sort()) {
  const relative = path.relative(root, file),
    text = fs.readFileSync(file, 'utf8');
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  const elements = new Set();
  function visit(node) {
    if (ts.isJsxOpeningElement(node) || ts.isJsxSelfClosingElement(node)) {
      const name = node.tagName.getText(source);
      if (/^[A-Z]/.test(name)) elements.add(name);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  const mui = /(?:@mui\/|material-react-table)/.test(text);
  const status = pilots.has(relative)
    ? 'pilot: review pending'
    : mui
      ? 'legacy UI: migration pending'
      : relative.startsWith('ui/') ||
          [
            'components/Layout.tsx',
            'components/Sidebar.tsx',
            'components/GlobalSnackbar.tsx',
          ].includes(relative)
        ? 'new shared foundation'
        : 'retained: inspect with owning page';
  records.push([
    relative,
    (routes.get(file) || []).join(' | '),
    routes.has(file)
      ? 'page'
      : relative.includes('/hooks/') || relative.startsWith('hooks/')
        ? 'hook'
        : relative.startsWith('api/')
          ? 'transport'
          : elements.size
            ? 'UI component'
            : 'support',
    [...elements].sort().join(' | '),
    /loading|isPending|isFetching/.test(text) ? 'present' : 'inspect owning page',
    /error|Error|catch\s*\(/.test(text) ? 'present' : 'inspect owning page',
    /EmptyState|\.length|No .*available/.test(text) ? 'present' : 'inspect owning page',
    /tier|permission|ProtectedRoute|aria-disabled/.test(text) ? 'present' : 'inspect route/owner',
    status,
  ]);
}
const output = path.resolve(root, '../../docs/WEB_UI_INVENTORY.csv');
fs.writeFileSync(
  output,
  records
    .map(record => record.map(value => '"' + value.replaceAll('"', '""') + '"').join(','))
    .join('\n') + '\n'
);
console.log(
  `Recorded ${records.length - 1} source modules and ${routes.size} routed pages in docs/WEB_UI_INVENTORY.csv.`
);
