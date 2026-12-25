// Ask the TypeScript compiler what every name in the code stands for, and write one row per use:
//   [file, line, target file, line of the target's name, line, sure?, target's name, name as written]
// It follows re-exports, renamed imports, destructured results, `await import()`, and calls through an interface
// to the object or class in the project that fills it in. When several could, sure? is "one-of".
import ts from "typescript";
import path from "node:path";
import { createWriteStream } from "node:fs";

// Each project file lists the files to report on; what they import is read too, so types are known.
const [root, out, ...configs] = process.argv.slice(2);
const sink = createWriteStream(out);
const rel = (f) => path.relative(root, f);
const inside = (sf) => !sf.isDeclarationFile && !rel(sf.fileName).startsWith("..") && !sf.fileName.includes("/node_modules/");
const isFn = (n) => !!n && (ts.isArrowFunction(n) || ts.isFunctionExpression(n));

const bare = (n) => { // the value itself, without `as`, `!`, brackets and `await`
  while (n && (ts.isParenthesizedExpression(n) || ts.isAsExpression(n) || ts.isNonNullExpression(n) || ts.isSatisfiesExpression(n) || ts.isAwaitExpression(n))) n = n.expression;
  return n;
};

for (const config of configs) {
  const parsed = ts.getParsedCommandLineOfConfigFile(config, {}, { ...ts.sys, onUnRecoverableConfigFileDiagnostic: (d) => { throw new Error(ts.flattenDiagnosticMessageText(d.messageText, "\n")); } });
  const program = ts.createProgram(parsed.fileNames, parsed.options);
  const checker = program.getTypeChecker();
  const files = program.getSourceFiles().filter(inside), wanted = new Set(parsed.fileNames.map((f) => path.resolve(f)));
  const filledBy = new Map(); // member of an interface or type -> the symbols that fill it in

  const quiet = (f) => { try { return f(); } catch { return undefined; } }; // the checker can trip over broken code
  const unalias = (s) => (s && s.flags & ts.SymbolFlags.Alias ? quiet(() => checker.getAliasedSymbol(s)) ?? s : s);
  const members = (type, name) => {
    if (!type) return [];
    if (type.isUnion()) return type.types.flatMap((t) => members(t, name));
    const p = quiet(() => checker.getPropertyOfType(type, name));
    return p ? [p] : [];
  };
  const fill = (type, name, by) => {
    for (const m of members(type, name)) for (const d of m.declarations ?? []) {
      if (by.declarations?.includes(d) || !inside(d.getSourceFile())) continue; // not for the language's own Set, Array, ...
      if (!filledBy.has(d)) filledBy.set(d, new Set());
      filledBy.get(d).add(by);
    }
  };
  const fillAll = (type, value) => { // an object made earlier and handed over where a named type is asked for
    if (!type || !value || type === value || type.flags & (ts.TypeFlags.Any | ts.TypeFlags.Unknown)) return;
    if (!(value.objectFlags & ts.ObjectFlags.ObjectLiteral)) return;
    for (const p of value.getProperties()) fill(type, p.name, p);
  };

  const survey = (n) => {
    if (ts.isObjectLiteralExpression(n) && n.properties.length) {
      const type = quiet(() => checker.getContextualType(n));
      if (type) for (const p of n.properties) if (p.name && p.symbol) fill(type, p.symbol.name, p.symbol);
    } else if (ts.isIdentifier(n) && n.parent && (ts.isReturnStatement(n.parent) || ts.isCallExpression(n.parent) && n.parent.expression !== n
        || ts.isPropertyAssignment(n.parent) && n.parent.initializer === n || ts.isShorthandPropertyAssignment(n.parent))) {
      const type = quiet(() => checker.getContextualType(n));
      if (type) fillAll(type, quiet(() => checker.getTypeAtLocation(n)));
    } else if (ts.isClassLike(n)) {
      for (const h of n.heritageClauses ?? []) for (const t of h.types) {
        const type = quiet(() => checker.getTypeAtLocation(t));
        if (type) for (const m of n.members) if (m.name && m.symbol) fill(type, m.symbol.name, m.symbol);
      }
    }
    ts.forEachChild(n, survey);
  };
  for (const sf of files) survey(sf);

  // The code a function value was written as: its own name, the name it is stored under, or the function it is written in.
  const home = (d) => {
    for (; d && !ts.isSourceFile(d); d = d.parent) {
      if (ts.isFunctionLike(d) && d.body && d.name) return d.name;
      if ((ts.isVariableDeclaration(d) || ts.isPropertyAssignment(d) || ts.isPropertyDeclaration(d)) && d.name && isFn(bare(d.initializer))) return d.name;
    }
  };
  const byType = (n) => { // no name led anywhere: does the type itself remember which function made it?
    const type = quiet(() => checker.getNonNullableType(checker.getTypeAtLocation(n)));
    const homes = new Set((type ? type.getCallSignatures() : []).map((g) => g.declaration).filter((d) => d?.body && inside(d.getSourceFile())).map(home).filter(Boolean));
    return [...homes].map((h) => [h, homes.size > 1 ? "one-of" : true]);
  };

  const cache = new Map();
  const targets = (symbol, depth = 0) => { // -> [[name node, sure], ...]
    symbol = unalias(symbol);
    if (!symbol || depth > 8) return [];
    if (cache.has(symbol)) return cache.get(symbol);
    cache.set(symbol, []); // a name that leads back to itself ends here
    const got = new Map(), add = (node, sure) => got.set(node, sure === true || got.get(node) === true || "one-of");
    const follow = (s, sure = true) => { for (const [n, ok] of targets(s, depth + 1)) add(n, sure && ok); };
    const value = (v, holder) => {
      const waited = v && ts.isAwaitExpression(v);
      v = bare(v);
      if (!v) return;
      if (isFn(v) || ts.isClassExpression(v)) add(holder, true);
      else if (ts.isIdentifier(v) || ts.isPropertyAccessExpression(v)) follow(quiet(() => checker.getSymbolAtLocation(v)));
      else if (ts.isConditionalExpression(v)) { value(v.whenTrue, holder); value(v.whenFalse, holder); }
      else if (ts.isBinaryExpression(v) && [ts.SyntaxKind.QuestionQuestionToken, ts.SyntaxKind.BarBarToken].includes(v.operatorToken.kind)) { value(v.left, holder); value(v.right, holder); }
      else if (ts.isCallExpression(v) && !waited && v.arguments.some(isFn) && ts.isIdentifier(v.expression)
        && quiet(() => checker.getTypeAtLocation(v).getCallSignatures().length)) add(holder, true); // x = wrap(() => ...)
      else if (ts.isCallExpression(v) && !waited) for (const [n, ok] of byType(v)) add(n, ok); // x = make(), and make returns a function
    };
    for (const d of symbol.declarations ?? []) {
      if (ts.isBindingElement(d)) {
        const name = (d.propertyName ?? d.name).text;
        if (name) for (const m of members(quiet(() => checker.getTypeAtLocation(d.parent)), name)) follow(m);
        if (d.initializer) value(d.initializer, d.name);
      } else if ((ts.isFunctionDeclaration(d) || ts.isMethodDeclaration(d) || ts.isConstructorDeclaration(d) || ts.isAccessor(d)) && d.body) add(d.name ?? d, true);
      else if (ts.isFunctionExpression(d) || ts.isClassLike(d)) add(d.name ?? d, true);
      else if (ts.isShorthandPropertyAssignment(d)) follow(checker.getShorthandAssignmentValueSymbol(d));
      else if (ts.isVariableDeclaration(d) || ts.isPropertyAssignment(d) || ts.isPropertyDeclaration(d)) value(d.initializer, d.name);
      const by = filledBy.get(d);
      if (by) for (const s of by) follow(s, by.size === 1);
    }
    const homes = new Set([...got.keys()].map((n) => (ts.isAccessor(n.parent) ? n.parent.parent : n))); // get and set are one thing
    const list = [...got].map(([n, ok]) => [n, homes.size > 1 ? "one-of" : ok]);
    cache.set(symbol, list);
    return list;
  };

  const place = (node) => { const sf = node.getSourceFile(); return [sf, sf.getLineAndCharacterOfPosition(node.getStart(sf)).line + 1]; };
  for (const sf of files.filter((f) => wanted.has(path.resolve(f.fileName)))) {
    const rows = new Set();
    const note = (n, found) => {
      const line = place(n)[1];
      for (const [t, sure] of found) {
        const [tf, tl] = place(t);
        if (inside(tf)) rows.add(JSON.stringify([rel(sf.fileName), line, rel(tf.fileName), tl, line, sure,
          ts.isComputedPropertyName(t) ? t.getText().replaceAll(".", ":") : t.text ?? (ts.isConstructorDeclaration(t) ? "constructor" : "default"), n.getText(sf)]));
      }
    };
    const visit = (n) => {
      if (ts.isTypeNode(n) && !ts.isExpressionWithTypeArguments(n) || ts.isImportDeclaration(n) || ts.isExportDeclaration(n) || ts.isInterfaceDeclaration(n) || ts.isTypeAliasDeclaration(n)) return;
      if (ts.isIdentifier(n) || ts.isPrivateIdentifier(n)) {
        const p = n.parent, short = ts.isShorthandPropertyAssignment(p) && p.name === n;
        if (short || !(p.name === n && !ts.isPropertyAccessExpression(p)) && !(ts.isBindingElement(p) && p.propertyName === n)) {
          const s = short ? checker.getShorthandAssignmentValueSymbol(p) : quiet(() => checker.getSymbolAtLocation(n));
          const found = targets(s), top = ts.isPropertyAccessExpression(p) && p.name === n ? p : n;
          const called = ts.isCallExpression(top.parent) && top.parent.expression === top;
          note(n, found.length || !called ? found : byType(n));
        }
      } else if (ts.isElementAccessExpression(n)) { // x[key] with a key known in advance, as in x[Symbol.dispose]()
        const key = quiet(() => checker.getTypeAtLocation(n.argumentExpression)), of = quiet(() => checker.getTypeAtLocation(n.expression));
        const name = key && (key.flags & ts.TypeFlags.UniqueESSymbol ? key.escapedName : key.flags & ts.TypeFlags.StringLiteral ? key.value : undefined);
        if (name && of) for (const m of members(of, name)) note(n.argumentExpression, targets(m));
      }
      ts.forEachChild(n, visit);
    };
    visit(sf);
    if (rows.size) sink.write([...rows].join("\n") + "\n");
  }
}
sink.end();
