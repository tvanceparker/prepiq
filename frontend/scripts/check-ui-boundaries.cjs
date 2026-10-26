const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '../src');
const entries = [
  'ui/controls.tsx',
  'ui/workspace.tsx',
  'ui/DataTable.tsx',
  'components/Layout.tsx',
  'components/Sidebar.tsx',
  'components/GlobalSnackbar.tsx',
  'pages/dashboard/DailyOverview.tsx',
  'pages/inventory/InventoryTable.tsx',
  'pages/inventory/PurchaseOrders.tsx',
];
const visited = new Set(),
  errors = [];
function visit(file) {
  if (visited.has(file) || !/\.[jt]sx?$/.test(file)) return;
  visited.add(file);
  const text = fs.readFileSync(file, 'utf8');
  const source = ts.createSourceFile(file, text, ts.ScriptTarget.Latest, true);
  function inspect(node) {
    if (
      (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) &&
      node.moduleSpecifier &&
      ts.isStringLiteral(node.moduleSpecifier)
    ) {
      const name = node.moduleSpecifier.text;
      if (/^(?:@mui\/|@emotion\/|material-react-table$)/.test(name))
        errors.push(`${path.relative(root, file)} imports retired pilot dependency ${name}`);
      if (name.startsWith('.')) {
        const base = path.resolve(path.dirname(file), name);
        const target = [
          base,
          ...['.ts', '.tsx', '.js', '.jsx', '/index.ts', '/index.tsx'].map(
            extension => base + extension
          ),
        ].find(candidate => fs.existsSync(candidate) && fs.statSync(candidate).isFile());
        if (target) visit(target);
      }
    }
    if (ts.isJsxAttribute(node) && node.name.getText(source) === 'sx')
      errors.push(`${path.relative(root, file)} exposes an sx styling escape hatch`);
    ts.forEachChild(node, inspect);
  }
  inspect(source);
}
entries.forEach(entry => visit(path.join(root, entry)));
for (const folder of ['ui', 'components']) {
  for (const name of fs.readdirSync(path.join(root, folder))) {
    if (!name.endsWith('.module.css')) continue;
    if (/#[a-f\d]{3,8}\b|\brgba?\(/i.test(fs.readFileSync(path.join(root, folder, name), 'utf8')))
      errors.push(`${folder}/${name} defines a color outside ui/tokens.css`);
  }
}
if (errors.length) {
  console.error(errors.join('\n'));
  process.exitCode = 1;
} else
  console.log(
    `Pilot UI boundaries OK: ${visited.size} modules, no MUI/Emotion/Material tables/sx in the migrated graph.`
  );
