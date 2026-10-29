const fs = require('node:fs');
const path = require('node:path');
const ts = require('typescript');
const root = path.resolve(__dirname, '../src');
const walk = directory =>
  fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const file = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(file) : [file];
  });
const files = walk(root);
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
        errors.push(`${path.relative(root, file)} imports retired UI dependency ${name}`);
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
files.filter(file => /\.[jt]sx?$/.test(file)).forEach(visit);
for (const file of files.filter(
  file => file.endsWith('.css') && !file.endsWith('/ui/tokens.css')
)) {
  if (/#[a-f\d]{3,8}\b|\brgba?\(/i.test(fs.readFileSync(file, 'utf8')))
    errors.push(`${path.relative(root, file)} defines a color outside ui/tokens.css`);
}
const pkg = require('../package.json');
for (const name of Object.keys({ ...pkg.dependencies, ...pkg.devDependencies })) {
  if (/^(?:@mui\/|@emotion\/|material-react-table$|tailwindcss$|react-toastify$)/.test(name))
    errors.push(`Retired UI dependency remains: ${name}`);
}
if (errors.length) {
  console.error(errors.join('\n'));
  process.exitCode = 1;
} else
  console.log(
    `Web UI boundaries OK: ${visited.size} modules, no MUI/Emotion/Material tables/sx in the migrated graph.`
  );
