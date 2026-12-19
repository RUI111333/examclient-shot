#!/usr/bin/env node
/**
 * Insert text into the focused field of a QtWebEngine page via CDP.
 *
 * Uses Input.insertText (IME-style): it does not go through a paste event,
 * so page-level "禁止粘贴" handlers do not see it. Falls back to the native
 * value setter + input event if Input.insertText is unavailable.
 *
 * Usage:
 *   node type.mjs --port 9222 --text "hello"
 *   node type.mjs --port 9222 --file answer.txt
 *   type answer.txt | node type.mjs --port 9222 --stdin
 *   node type.mjs --port 9222 --text "hello" --selector "#answer"
 */
import { readFileSync } from 'node:fs';

function parseArgs(argv) {
  const o = { port: 9222, text: null, file: null, stdin: false, selector: null, timeout: 15000 };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (!a.startsWith('--')) throw new Error('Unexpected argument: ' + a);
    let key = a.slice(2), val;
    const eq = key.indexOf('=');
    if (eq >= 0) { val = key.slice(eq + 1); key = key.slice(0, eq); }
    switch (key) {
      case 'port': o.port = Number(val ?? argv[++i]); break;
      case 'text': o.text = val ?? argv[++i]; break;
      case 'file': o.file = val ?? argv[++i]; break;
      case 'stdin': o.stdin = true; break;
      case 'selector': o.selector = val ?? argv[++i]; break;
      case 'timeout': o.timeout = Number(val ?? argv[++i]); break;
      default: throw new Error('Unknown option: --' + key);
    }
  }
  return o;
}

async function getTargets(port) {
  for (const u of [`http://127.0.0.1:${port}/json/list`, `http://127.0.0.1:${port}/json`]) {
    try {
      const r = await fetch(u, { signal: AbortSignal.timeout(5000) });
      if (r.ok) { const j = await r.json(); return Array.isArray(j) ? j : (j.targets || []); }
    } catch {}
  }
  throw new Error(`No DevTools endpoint on 127.0.0.1:${port}. Start ExamClient with the 9222 debug port first.`);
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
        if (m.error) reject(new Error(`${m.error.message} (${m.error.code})`)); else resolve(m.result);
      }
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => { this.pending.delete(id); reject(new Error('CDP timeout: ' + method)); }, this.timeout);
      this.pending.set(id, { resolve, reject, timer });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  close() { try { this.ws.close(); } catch {} }
}

async function main() {
  const o = parseArgs(process.argv.slice(2));
  let text = o.text;
  if (o.file) text = readFileSync(o.file, 'utf8');
  if (o.stdin) text = readFileSync(0, 'utf8');
  if (text === null || text === undefined) throw new Error('No text: use --text / --file / --stdin');
  text = String(text);
  if (!text) throw new Error('Text is empty');

  const targets = await getTargets(o.port);
  const t = targets.find(x => x.type === 'page') || targets[0];
  if (!t || !t.webSocketDebuggerUrl) throw new Error('No page target');
  const cdp = new Cdp(t.webSocketDebuggerUrl, o.timeout);
  await cdp.open();
  try {
    const evalJs = async (expression) => {
      const r = await cdp.send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true });
      if (r.exceptionDetails) throw new Error('JS exception: ' + JSON.stringify(r.exceptionDetails).slice(0, 500));
      return r.result?.value;
    };
    if (o.selector) {
      const focused = await evalJs(`(() => { const e = document.querySelector(${JSON.stringify(o.selector)}); if (!e) return 'NOT_FOUND'; e.focus(); return e.tagName; })()`);
      console.log('focus:', focused);
    }
    const info = await evalJs(`(() => {
      const el = document.activeElement;
      if (!el) return { editable: false, tag: null };
      const editable = !!(el.matches && el.matches('input, textarea, [contenteditable="true"], [contenteditable=""]')) || !!el.isContentEditable;
      return { editable, tag: el.tagName, id: el.id || '', cls: String(el.className || '').slice(0, 80),
               type: el.type || '', len: (typeof el.value === 'string' ? el.value.length : (el.textContent || '').length) };
    })()`);
    console.log('active:', JSON.stringify(info));
    if (!info || !info.editable) {
      throw new Error('Current focus is not an editable field. Click the answer box first, or pass --selector.');
    }

    let method = 'Input.insertText';
    try {
      await cdp.send('Input.insertText', { text });
    } catch (e) {
      console.error('Input.insertText failed, falling back to value setter: ' + e.message);
      method = 'value-setter';
      const r = await evalJs(`(() => {
        const el = document.activeElement; const text = ${JSON.stringify(text)};
        if (el instanceof HTMLTextAreaElement || el instanceof HTMLInputElement) {
          const proto = el instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
          const setter = Object.getOwnPropertyDescriptor(proto, 'value').set;
          setter.call(el, (el.value || '') + text);
          el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text }));
          return 'ok';
        }
        if (el.isContentEditable) { el.textContent = (el.textContent || '') + text; el.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: text })); return 'ok'; }
        return 'unsupported';
      })()`);
      if (r !== 'ok') throw new Error('value-setter fallback: ' + r);
    }
    const after = await evalJs(`(() => { const el = document.activeElement; return typeof el.value === 'string' ? el.value.length : (el.textContent || '').length; })()`);
    console.log(`inserted ${text.length} chars via ${method}; field length now ${after}`);
  } finally {
    cdp.close();
  }
}

main().catch(e => { console.error(e.message); process.exit(1); });
