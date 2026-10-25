#!/usr/bin/env node
/* Check source ownership and literal client URLs without importing/running the backend. */
const fs = require('node:fs');
const path = require('node:path');
const ts = require('../frontend/node_modules/typescript');
const root = path.resolve(__dirname, '..');
const problems = [];

function files(dir) {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap(entry => {
    const target = path.join(dir, entry.name);
    return entry.isDirectory() ? files(target) : [target];
  });
}
function fail(file, message) { problems.push(path.relative(root, file) + ': ' + message); }
function escape(value) { return value.replace(/[.*+?^$()|[\]\\]/g, '\\$&'); }

const main = fs.readFileSync(path.join(root, 'main.py'), 'utf8');
const mounted = new Set([...main.matchAll(/app\.include_router\((\w+)\.router/g)].map(match => match[1]));
const routes = [];
for (const file of files(path.join(root, 'app/api/v1')).filter(file => file.endsWith('.py'))) {
  if (!mounted.has(path.basename(file, '.py'))) continue;
  const source = fs.readFileSync(file, 'utf8');
  const prefix = source.match(/APIRouter\([^)]*?prefix\s*=\s*["']([^"']*)["']/s)?.[1] || '';
  for (const match of source.matchAll(/@router\.(get|post|put|patch|delete)\(\s*["']([^"']*)["']/g)) {
    const endpoint = prefix + match[2];
    const pattern = endpoint.split(/(\{[^}]+\})/).map(part =>
      part.startsWith('{') ? '[^/]+' : escape(part)).join('');
    routes.push({ method: match[1], pattern: new RegExp('^' + pattern + '/?$') });
  }
}

function literal(node, constants = new Map()) {
  if (ts.isStringLiteralLike(node)) return node.text;
  if (ts.isIdentifier(node)) return constants.get(node.text) ?? null;
  if (ts.isConditionalExpression(node)) {
    const whenTrue = literal(node.whenTrue, constants);
    const whenFalse = literal(node.whenFalse, constants);
    if (whenTrue?.startsWith('?') && whenFalse === '') return '?__query__';
  }
  if (ts.isTemplateExpression(node)) return node.head.text + node.templateSpans.map(span =>
    (literal(span.expression, constants) ?? '__param__') + span.literal.text).join('');
  return null;
}
let checked = 0;
for (const client of ['frontend', 'mobile']) {
  const directory = path.join(root, client, 'src');
  const sourceFiles = files(directory).filter(file => /\.[jt]sx?$/.test(file) && !file.endsWith('.d.ts'));
  const stems = new Map();
  for (const file of sourceFiles) {
    const stem = file.replace(/\.[jt]sx?$/, '');
    if (stems.has(stem)) fail(file, 'duplicate runtime module also provided by ' + path.relative(root, stems.get(stem)));
    stems.set(stem, file);
    if (/\.(test|spec)\.[jt]sx?$/.test(file)) continue;
    const tree = ts.createSourceFile(file, fs.readFileSync(file, 'utf8'), ts.ScriptTarget.Latest, true);
    const constants = new Map();
    for (const statement of tree.statements) {
      if (ts.isVariableStatement(statement)) {
        for (const declaration of statement.declarationList.declarations) {
          if (ts.isIdentifier(declaration.name) && declaration.initializer) {
            const value = literal(declaration.initializer, constants);
            if (value !== null) constants.set(declaration.name.text, value);
          }
        }
      }
    }
    function visit(node) {
      if (ts.isCallExpression(node) && node.arguments.length) {
        const name = ts.isPropertyAccessExpression(node.expression) ? node.expression.name.text
          : ts.isIdentifier(node.expression) ? node.expression.text : '';
        if (['get', 'post', 'put', 'patch', 'del', 'delete', 'fetch'].includes(name)) {
          let endpoint = literal(node.arguments[0], constants);
          if (endpoint) {
            // Templates may start with a BASE_URL expression.
            endpoint = endpoint.replace(/^__param__(?=\/)/, '').split('?')[0];
            // A computed optional suffix cannot be resolved as a literal path.
            if (/[^/]__param__$/.test(endpoint)) return;
            if (endpoint.startsWith('/api/v1/')) endpoint = endpoint.slice('/api/v1'.length);
            if (endpoint.startsWith('/') && !endpoint.startsWith('//')) {
              let method = name === 'del' ? 'delete' : name;
              if (method === 'fetch') {
                method = 'get';
                const options = node.arguments[1];
                if (options && ts.isObjectLiteralExpression(options)) {
                  const setting = options.properties.find(property => property.name?.getText(tree) === 'method');
                  if (setting && ts.isPropertyAssignment(setting)) method = (literal(setting.initializer) || 'get').toLowerCase();
                }
              }
              if (!routes.some(route => route.method === method && route.pattern.test(endpoint))) {
                const line = tree.getLineAndCharacterOfPosition(node.getStart(tree)).line + 1;
                fail(file, line + ' unsupported API ' + method.toUpperCase() + ' ' + endpoint);
              }
              checked += 1;
            }
          }
        }
      }
      ts.forEachChild(node, visit);
    }
    visit(tree);
  }
}
for (const name of ['frontend/src/index.js', 'frontend/src/main.tsx']) {
  if (fs.existsSync(path.join(root, name))) fail(path.join(root, name), 'web runtime entry must be src/index.tsx');
}
if (problems.length) {
  process.stderr.write(problems.join('\n') + '\n');
  process.exitCode = 1;
} else {
  process.stdout.write('Client structure OK; checked ' + checked + ' literal API calls against ' + routes.length + ' registered operations.\n');
}
