#!/usr/bin/env node
/**
 * QtWebEngine renderer-layer screenshot via Chrome DevTools Protocol.
 *
 * Start the QtWebEngine app with remote debugging enabled, e.g.
 *   $env:QTWEBENGINE_REMOTE_DEBUGGING = "9222"
 * or pass: --webEngineArgs --remote-debugging-port=9222
 *
 * Then:
 *   node shot.mjs --port 9222 --out shot.png [--full] [--title 关键字]
 *   node shot.mjs --port 9222 --list
 *   node shot.mjs --port 9222 --eval "document.title"
 *
 * Page.captureScreenshot is produced by Chromium's own renderer/compositor
 * output; it never goes through the Windows screen-capture path that
 * SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE) filters.
 */
import { mkdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const SCREENSHOT_DIR = join(homedir(), 'Desktop');

function parseArgs(argv) {
  const o = { port: 9222, out: null, full: false, list: false, title: '', url: '', eval: null, timeout: 15000 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--')) throw new Error('Unexpected argument: ' + a);
    let key = a.slice(2), val;
    const eq = key.indexOf('=');
    if (eq >= 0) { val = key.slice(eq + 1); key = key.slice(0, eq); }
    switch (key) {
      case 'port': o.port = Number(val ?? argv[++i]); break;
      case 'out': o.out = val ?? argv[++i]; break;
      case 'full': o.full = true; break;
      case 'list': o.list = true; break;
      case 'title': o.title = val ?? argv[++i]; break;
      case 'url': o.url = val ?? argv[++i]; break;
      case 'eval': o.eval = val ?? argv[++i]; break;
      case 'timeout': o.timeout = Number(val ?? argv[++i]); break;
      default: throw new Error('Unknown option: --' + key);
    }
  }
  return o;
}

async function getTargets(port) {
  const urls = [
    `http://127.0.0.1:${port}/json/list`,
    `http://127.0.0.1:${port}/json`,
  ];
  let lastErr;
  for (const u of urls) {
    try {
      const r = await fetch(u, { signal: AbortSignal.timeout(5000) });
      if (r.ok) {
        const j = await r.json();
        return Array.isArray(j) ? j : (j.targets || []);
      }
      lastErr = new Error(`HTTP ${r.status} from ${u}`);
    } catch (e) { lastErr = e; }
  }
  throw new Error(
    `No DevTools endpoint on 127.0.0.1:${port} (${lastErr}). ` +
    `Start the app with QTWEBENGINE_REMOTE_DEBUGGING=${port} ` +
    `or with --webEngineArgs --remote-debugging-port=${port}.`
  );
}

function pickTarget(targets, o) {
  const pages = targets.filter(t => t.type === 'page');
  const candidates = pages.length ? pages : targets;
  const hit = candidates.find(t =>
    (!o.title || (t.title || '').includes(o.title)) &&
    (!o.url || (t.url || '').includes(o.url)));
  if (!hit) {
    throw new Error(`No matching page target. Saw:\n` +
      targets.map((t, i) => `  [${i}] ${t.type} | ${t.title} | ${t.url}`).join('\n'));
  }
  if (!hit.webSocketDebuggerUrl) throw new Error('Target has no webSocketDebuggerUrl');
  return hit;
}

class Cdp {
  constructor(url, timeout) { this.url = url; this.timeout = timeout; this.id = 0; this.pending = new Map(); }
  async open() {
    this.ws = new WebSocket(this.url);
    await new Promise((res, rej) => {
      const t = setTimeout(() => rej(new Error('WebSocket open timeout')), this.timeout);
      this.ws.addEventListener('open', () => { clearTimeout(t); res(); }, { once: true });
      this.ws.addEventListener('error', ev => { clearTimeout(t); rej(new Error('WebSocket error: ' + (ev.message || 'connect failed'))); }, { once: true });
    });
    this.ws.addEventListener('message', ev => {
      let m; try { m = JSON.parse(ev.data); } catch { return; }
      if (m.id && this.pending.has(m.id)) {
        const { resolve, reject, timer } = this.pending.get(m.id);
        clearTimeout(timer); this.pending.delete(m.id);
        if (m.error) reject(new Error(`${m.error.message} (${m.error.code})`));
        else resolve(m.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, this.timeout);
      this.pending.set(id, { resolve, reject, timer });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() { try { this.ws.close(); } catch {} }
}

function stamp() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}${p(d.getMonth() + 1)}${p(d.getDate())}-${p(d.getHours())}${p(d.getMinutes())}${p(d.getSeconds())}`;
}

async function main() {
  const o = parseArgs(process.argv.slice(2));
  const targets = await getTargets(o.port);
  if (o.list) {
    console.log(`DevTools targets on 127.0.0.1:${o.port}:`);
    targets.forEach((t, i) => console.log(`  [${i}] ${t.type} | ${t.title || ''} | ${t.url || ''}\n       ${t.webSocketDebuggerUrl || ''}`));
    return;
  }
  const target = pickTarget(targets, o);
  console.log(`Target: ${target.type} | ${target.title || ''} | ${target.url || ''}`);
  const cdp = new Cdp(target.webSocketDebuggerUrl, o.timeout);
  await cdp.open();
  try {
    if (o.eval !== null) {
      const r = await cdp.send('Runtime.evaluate', { expression: o.eval, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error('JS exception: ' + JSON.stringify(r.exceptionDetails));
      console.log(JSON.stringify(r.result?.value ?? r.result, null, 2));
    }
    if (o.out === null && o.eval !== null) return;   // eval-only
    let shot;
    try {
      shot = await cdp.send('Page.captureScreenshot', {
        format: 'png', fromSurface: true, captureBeyondViewport: o.full,
      });
    } catch (e) {
      if (!o.full) throw e;
      console.error('captureBeyondViewport failed, retrying viewport-only: ' + e.message);
      shot = await cdp.send('Page.captureScreenshot', { format: 'png', fromSurface: true });
    }
    if (!shot || !shot.data) throw new Error('Page.captureScreenshot returned no data');
    const out = resolve(o.out ?? join(SCREENSHOT_DIR, `shot-${stamp()}.png`));
    mkdirSync(dirname(out), { recursive: true });
    const buf = Buffer.from(shot.data, 'base64');
    writeFileSync(out, buf);
    console.log(`saved ${out} (${buf.length} bytes)`);
  } finally {
    cdp.close();
  }
}

main().catch(e => { console.error(e.message); process.exit(1); });
