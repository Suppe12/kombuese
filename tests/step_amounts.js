// Run by test_step_amounts.py: takes the code of the step amounts out of index.html and converts sample steps.
const fs = require('fs'), path = require('path');
const html = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'index.html'), 'utf8');
const cut = (from, to) => { const a = html.indexOf(from), b = html.indexOf(to, a); if (a < 0 || b < 0) throw new Error('not found: ' + from); return html.slice(a, b); };
const code = cut('const QTY = ', 'function stepHtml') + cut('function stepHtml', '// ----- Pantry: freezer -----') + cut('function fmtQ(q)', 'async function openRecipe') + cut('const fbRound = ', 'const fbAmount = ');
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
const run = new Function('cases', `const LANG = 'de', esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'), fbNum = x => String(Math.round(x * 100) / 100).replace('.', ',');
${code}
return cases.map(c => stepText({ text: c.text, raw: c.raw }, { zutaten: c.zutaten }, c.f).replace(/<\\/?span[^>]*>/g, m => m[1] === '/' ? ']' : '['));`);
const start = new Function(cut('const startServings = ', 'function recServings') + 'return [startServings, maxServings, stepServings];')();
console.log(JSON.stringify({ steps: run(cases), start: [[20, true], [20, true, 2], [20, true, 21], [6, true, 12], [8, false], [8, false, 3], [undefined, true]].map(([portionen, ganz, n]) => start[0]({ portionen, ganz }, n)),
  max: [[4], [55], [20, true]].map(([portionen, ganz]) => [start[1]({ portionen, ganz }), start[2]({ portionen, ganz })]) }));
