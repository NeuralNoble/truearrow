// node png.cjs in.svg out.png scale font.ttf...
const { Resvg } = require('@resvg/resvg-js'); const fs = require('fs');
const [, , i, o, scale, ...fonts] = process.argv;
const r = new Resvg(fs.readFileSync(i, 'utf8'), { fitTo: { mode: 'zoom', value: +scale }, background: '#fbfaf7',
  font: { fontFiles: fonts, loadSystemFonts: false, defaultFontFamily: 'Inter' } });
fs.writeFileSync(o, r.render().asPng());
