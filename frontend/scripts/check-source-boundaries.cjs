#!/usr/bin/env node
// Inspect the installed CRA client's literal imports without emitting or building files.
const fs = require('fs');
const path = require('path');
const ts = require('typescript');

const sourceRoot = path.resolve(__dirname, '../src');
// CRA/webpack resolves JavaScript before TypeScript. Duplicate stems can silently run stale code.
const extensions = [
  'web.mjs',
  'mjs',
  'web.js',
  'js',
  'web.ts',
  'ts',
  'web.tsx',
  'tsx',
  'json',
  'web.jsx',
  'jsx',
];
const relative = file => path.relative(sourceRoot, file);
const walk = directory =>
  fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    const file = path.join(directory, entry.name);
    return entry.isDirectory() ? walk(file) : [file];
  });
const modules = walk(sourceRoot).filter(
  file => /\.[cm]?[jt]sx?$/.test(file) && !file.endsWith('.d.ts')
);
const errors = [];
if (!fs.existsSync(path.join(sourceRoot, 'index.tsx')))
  errors.push('Missing canonical CRA entry: index.tsx');
const stems = new Map();
for (const file of modules) {
  const stem = file.replace(/\.(?:js|jsx|ts|tsx|mjs|cjs)$/, '');
  if (stems.has(stem))
    errors.push(`Shadowed source: ${relative(stems.get(stem))} and ${relative(file)}`);
  stems.set(stem, file);
}

function resolve(from, specifier) {
  const base = path.resolve(path.dirname(from), specifier);
  const candidates = [
    base,
    ...extensions.map(extension => `${base}.${extension}`),
    ...extensions.map(extension => path.join(base, `index.${extension}`)),
  ];
  return candidates.find(file => fs.existsSync(file) && fs.statSync(file).isFile());
}

const dependencies = new Map();
for (const file of modules) {
  const source = ts.createSourceFile(
    file,
    fs.readFileSync(file, 'utf8'),
    ts.ScriptTarget.Latest,
    true
  );
  const imports = [];
  function visit(node) {
    let specifier;
    if (
      (ts.isImportDeclaration(node) || ts.isExportDeclaration(node)) &&
      node.moduleSpecifier &&
      ts.isStringLiteralLike(node.moduleSpecifier)
    ) {
      specifier = node.moduleSpecifier.text;
    } else if (
      ts.isImportTypeNode(node) &&
      ts.isLiteralTypeNode(node.argument) &&
      ts.isStringLiteralLike(node.argument.literal)
    ) {
      specifier = node.argument.literal.text;
    } else if (
      ts.isCallExpression(node) &&
      node.arguments.length &&
      ts.isStringLiteralLike(node.arguments[0])
    ) {
      const callee = node.expression.getText(source);
      if (
        node.expression.kind === ts.SyntaxKind.ImportKeyword ||
        ['require', 'jest.mock', 'jest.requireActual'].includes(callee)
      ) {
        specifier = node.arguments[0].text;
      }
    }
    if (specifier?.startsWith('.')) {
      const target = resolve(file, specifier);
      if (target) imports.push(target);
      else errors.push(`Unresolved import: ${relative(file)} -> ${specifier}`);
    }
    ts.forEachChild(node, visit);
  }
  visit(source);
  dependencies.set(file, imports);
}

// Tests and CRA-managed setup/build entries are legitimate roots, independently of browser routes.
const supportEntries = new Set([
  'index.tsx',
  'setupTests.js',
  'setupTests.ts',
  'setupProxy.js',
  'service-worker.js',
  'service-worker.ts',
]);
const roots = modules.filter(
  file =>
    supportEntries.has(relative(file)) ||
    /\.(test|spec)\.[jt]sx?$/.test(file) ||
    file.includes(`${path.sep}__tests__${path.sep}`)
);
const reached = new Set();
function trace(file) {
  if (reached.has(file)) return;
  reached.add(file);
  for (const dependency of dependencies.get(file) || []) trace(dependency);
}
roots.forEach(trace);
for (const file of modules) {
  if (!reached.has(file)) errors.push(`Unreachable source: ${relative(file)}`);
}

if (errors.length) {
  console.error(errors.join('\n'));
  process.exitCode = 1;
} else {
  console.log(
    `Checked ${modules.length} source modules from ${roots.length} entry/test roots: no shadowed, unresolved or unreachable modules.`
  );
}
