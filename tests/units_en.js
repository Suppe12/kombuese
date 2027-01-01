// Run by test_units_en.py: units() and unit() of i18n.js in English and German.
const fs = require('fs'), path = require('path');
const code = fs.readFileSync(path.join(__dirname, '..', 'app', 'static', 'i18n.js'), 'utf8');
const { texts, pairs } = JSON.parse(fs.readFileSync(0, 'utf8'));
const load = lang => new Function('localStorage', 'navigator', 'document', 'window', 'location', code + '\nreturn [units, unit, LANG];')(
  { getItem: k => /lang/i.test(k) ? lang : null, setItem() {}, removeItem() {} }, { language: lang, languages: [lang] },
  { documentElement: { lang }, cookie: '', querySelectorAll: () => [], addEventListener() {} }, { addEventListener() {} }, { search: '', pathname: '/' });
console.log(JSON.stringify(Object.fromEntries(['en', 'de'].map(l => { const [units, unit, LANG] = load(l); return [l, { lang: LANG, texts: texts.map(units), pairs: pairs.map(([u, n]) => unit(u, n)) }]; }))));
