// stdin: [graph, ...]  stdout: [laid out graph | {error}, ...]
const ELK = require('elkjs/lib/elk.bundled.js');
let s = ''; process.stdin.on('data', d => s += d).on('end', async () => {
  const elk = new ELK(), out = [];
  for (const g of JSON.parse(s)) out.push(await elk.layout(g).catch(e => ({ error: String(e) })));
  process.stdout.write(JSON.stringify(out));
});
