// Screenshots for README and website, with a filled English demo (KOMBUESE_DEMO=en) and Chrome, after the version was raised:
// node tools/screenshots.mjs <port> <password of demo> docs/screenshots
import { spawn } from 'node:child_process'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path';
const [port, pw, out] = process.argv.slice(2), base = `http://127.0.0.1:${port}/`;
const prof = fs.mkdtempSync(path.join(os.tmpdir(), 'shots-'));
const ch = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', ['--headless=new', '--remote-debugging-port=9555', `--user-data-dir=${prof}`, '--no-first-run', '--lang=en-GB', 'about:blank'], { stdio: 'ignore' });
const w = ms => new Promise(r => setTimeout(r, ms)); let tabs;
for (let i = 0; i < 40; i++) { try { tabs = await (await fetch('http://127.0.0.1:9555/json')).json(); break; } catch { await w(250); } }
const ws = new WebSocket(tabs.find(t => t.type === 'page').webSocketDebuggerUrl); await new Promise(r => ws.onopen = r);
let id = 0; const wait = new Map(); ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id) { wait.get(d.id)(d); wait.delete(d.id); } };
const cdp = (method, params = {}) => new Promise(r => { wait.set(++id, r); ws.send(JSON.stringify({ id, method, params })); });
const js = async s => { const r = await cdp('Runtime.evaluate', { expression: `(async()=>{${s}})()`, awaitPromise: true, returnByValue: true }); if (r.result.exceptionDetails) console.log('JS', s.slice(0, 80), r.result.exceptionDetails.exception.description); return r.result.result && r.result.result.value; };
const go = async u => { await cdp('Page.navigate', { url: base + u }); await w(2500); };
await cdp('Page.enable'); await cdp('Emulation.setLocaleOverride', { locale: 'en-GB' });
await cdp('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }, { name: 'prefers-reduced-motion', value: 'reduce' }] });
const size = phone => cdp('Emulation.setDeviceMetricsOverride', phone ? { width: 390, height: 844, deviceScaleFactor: 2, mobile: true } : { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
const shot = async n => { await js(`document.querySelectorAll('.toast.on').forEach(x=>x.classList.remove('on')); if(document.activeElement) document.activeElement.blur()`); await w(400); const r = await cdp('Page.captureScreenshot', { format: 'webp', quality: 82 }); fs.writeFileSync(path.join(out, n + '.webp'), Buffer.from(r.result.data, 'base64')); console.log(n); };
await size(true); await go('login');
await js(`const f=document.querySelector('form'); f.querySelectorAll('input')[0].value='demo'; f.querySelector('[type=password]').value=${JSON.stringify(pw)}; f.requestSubmit()`); await w(3000);
await js(`localStorage.setItem('ft-theme','dark'); localStorage.setItem('ft-lang','en'); await fetch('api/me/tour',{method:'POST',headers:{'Content-Type':'application/json'},body:'{"seen":true}'})`);
for (const phone of [true, false]) {
  const p = phone ? 'phone-' : 'desktop-'; await size(phone); await go('');
  await js(`navSet(await api('me/nav', {bar:${phone ? "['home','recipes','week','shop']" : "['home','deck','recipes','week','pantry','shop']"},off:['blocks']}))`); await w(300);
  const v = async (n, s, ms = 1500) => { await js(s); await w(ms); await shot(p + n); };
  await v('home', `show('home')`); if (phone) await v('plus', `plusMenu(true)`, 700); if (phone) await js(`plusMenu(false)`);
  await v('discover', `show('deck')`); await v('recipes', `show('recipes')`); await v('week', `show('week')`);
  await v('shopping', `show('shop')`); await v('pantry', `PTAB='fridge'; show('pantry')`); if (phone) await v('graveyard', `await graveSheet()`, 700); await js(`closeSheet()`);
  await v('recipe', `await openRecipe(RECIPES.find(r=>/goulash/i.test(r.name)).slug)`); await js(`closeRecipe()`); await w(400);
  await v('mealprep', `show('week'); await new Promise(r=>setTimeout(r,800)); await prepStart(); PREP.i=${phone ? 2 : 5}; renderPrep()`); await go('');
  await v('settings', phone ? `await openSettings()` : `await openSettings('householdSheet')`); await go('');
  await js(`navSet(await api('me/nav', {bar:['home','recipes','week','blocks','shop'],off:[]}))`); await w(300);
  if (phone) await js(`const f=await api('bloecke/formen',{formen:[{ml:250,faecher:4,anzahl:2}]}); await api('bloecke',{eintraege:[{slug:'chili-con-carne',n:4,ml:225,je_essen:2},{beilage:'reis',n:5,ml:225,je_essen:1}]})`);
  if (phone) await v('blocks', `show('blocks'); await new Promise(r=>setTimeout(r,900)); await fbRecipe('chili-con-carne'); fbPlan()`, 900); await go('');
}
await cdp('Browser.close'); await w(500); try { fs.rmSync(prof, { recursive: true, force: true }); } catch {} process.exit(0);
