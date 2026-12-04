/*
 * AniMachine offline shim.
 *
 * The original editor talked to Aniboom's servers for config, save, load,
 * icons, sound uploads and GIF export, and to a page-side "compressor" over
 * ExternalInterface. Those are gone, so this file stands in for all of them:
 * it intercepts the SWF's requests (Ruffle fetches through window.fetch) and
 * answers them from the browser's own storage (IndexedDB).
 */
(function () {
  'use strict';

  // ---------- tiny IndexedDB key/value store ----------
  const DB_NAME = 'animachine';
  const STORES = ['docs', 'sounds', 'meta'];
  let dbp = null;
  function db() {
    if (!dbp) {
      dbp = new Promise((res, rej) => {
        const r = indexedDB.open(DB_NAME, 1);
        r.onupgradeneeded = () => STORES.forEach((s) => r.result.objectStoreNames.contains(s) || r.result.createObjectStore(s));
        r.onsuccess = () => res(r.result);
        r.onerror = () => rej(r.error);
      });
    }
    return dbp;
  }
  async function tx(store, mode, fn) {
    const d = await db();
    return new Promise((res, rej) => {
      const t = d.transaction(store, mode);
      const req = fn(t.objectStore(store));
      t.oncomplete = () => res(req && req.result);
      t.onerror = () => rej(t.error);
    });
  }
  const store = {
    get: (s, k) => tx(s, 'readonly', (o) => o.get(k)),
    put: (s, k, v) => tx(s, 'readwrite', (o) => o.put(v, k)),
    del: (s, k) => tx(s, 'readwrite', (o) => o.delete(k)),
    all: async (s) => {
      const d = await db();
      return new Promise((res, rej) => {
        const out = [];
        const c = d.transaction(s).objectStore(s).openCursor();
        c.onsuccess = () => {
          const cur = c.result;
          if (cur) { out.push(cur.value); cur.continue(); } else res(out);
        };
        c.onerror = () => rej(c.error);
      });
    },
  };

  async function nextId() {
    const n = ((await store.get('meta', 'lastId')) || 0) + 1;
    await store.put('meta', 'lastId', n);
    return String(n);
  }

  // ---------- helpers ----------
  const xmlEscape = (s) => String(s).replace(/[<>&"']/g, (c) => ({ '<': '&lt;', '>': '&gt;', '&': '&amp;', '"': '&quot;', "'": '&apos;' }[c]));
  const xmlResponse = (body) => new Response(body, { status: 200, headers: { 'Content-Type': 'text/xml; charset=utf-8' } });
  const ok = (id, value) => xmlResponse(`<success id="${xmlEscape(id)}">${xmlEscape(value || '')}</success>`);
  const err = (msg) => xmlResponse(`<error>${xmlEscape(msg)}</error>`);

  // The XMLConnector posts the payload as a raw XML string; some players
  // form-encode it, so undo that if it looks encoded.
  function decodeBody(text) {
    if (/^[^<]*%3C/i.test(text.slice(0, 64))) {
      try { return decodeURIComponent(text.replace(/\+/g, ' ')); } catch (e) { /* keep raw */ }
    }
    return text;
  }

  // Minimal multipart/form-data parser (Flash FileReference.upload format).
  async function parseMultipart(req) {
    const ct = req.headers.get('Content-Type') || '';
    const m = /boundary=(?:"([^"]+)"|([^;]+))/i.exec(ct);
    const buf = new Uint8Array(await req.arrayBuffer());
    if (!m) return null;
    const boundary = new TextEncoder().encode('--' + (m[1] || m[2]));
    const indexOf = (hay, needle, from) => {
      outer: for (let i = from; i <= hay.length - needle.length; i++) {
        for (let j = 0; j < needle.length; j++) if (hay[i + j] !== needle[j]) continue outer;
        return i;
      }
      return -1;
    };
    let pos = indexOf(buf, boundary, 0);
    while (pos !== -1) {
      const start = pos + boundary.length + 2;
      const next = indexOf(buf, boundary, start);
      if (next === -1) break;
      const part = buf.subarray(start, next - 2);
      const sep = indexOf(part, new Uint8Array([13, 10, 13, 10]), 0);
      if (sep !== -1) {
        const head = new TextDecoder().decode(part.subarray(0, sep));
        const fn = /filename="([^"]*)"/i.exec(head);
        if (fn) return { filename: fn[1], data: part.slice(sep + 4) };
      }
      pos = next;
    }
    return null;
  }

  const safeName = (n) => String(n).replace(/[^\w.\- ]+/g, '_');

  // ---------- fake API ----------
  const routes = {
    async save(q, req) {
      const data = decodeBody(await req.text());
      if (!data) return err('Nothing to save');
      let id = q.get('id');
      if (!id || !(await store.get('docs', id))) id = await nextId();
      const prev = (await store.get('docs', id)) || {};
      const given = q.get('name');
      const name = (given && given !== 'undefined' && given !== 'null') ? given : (prev.name || `Animation ${id}`);
      await store.put('docs', id, {
        ...prev, id, name, desc: q.get('desc') || '', runtime: q.get('runtime') || '',
        data, updated: Date.now(), created: prev.created || Date.now(),
      });
      AniMachine._lastSavedId = id;
      return ok(id, name);
    },
    async saveIcon(q, req) {
      const id = q.get('id');
      const doc = id && (await store.get('docs', id));
      if (doc) { doc.icon = decodeBody(await req.text()); await store.put('docs', id, doc); }
      return ok(id || '', '');
    },
    async load(q) {
      const doc = await store.get('docs', q.get('id') || '');
      if (!doc) return err('Animation not found in this browser');
      return xmlResponse(`<data>${xmlEscape(doc.data)}</data>`);
    },
    async soundupload(q, req) {
      const part = await parseMultipart(req);
      if (!part) return new Response('bad upload', { status: 400 });
      await store.put('sounds', safeName(part.filename), new Blob([part.data], { type: 'audio/mpeg' }));
      return new Response('OK', { status: 200 });
    },
  };

  // ---------- sound slots: the SFX folder buttons (tools/inject_sound.py) ----------
  // The editor locks itself and asks for an MP3; store it where the editor
  // loads sounds from (sounds/<name>, answered below) and hand it the name.
  window.amPickSound = function (slot) {
    const p = AniMachine.player;
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = '.mp3,audio/mpeg';
    let done = false;
    const finish = async (file) => {
      if (done) return;
      done = true;
      window.removeEventListener('focus', onFocus);
      if (file && !/\.mp3$/i.test(file.name) && file.type !== 'audio/mpeg') {
        AniMachine.notice('Sounds must be MP3 files.');
        file = null;
      }
      if (!file) { p.amSoundCancel(); return; }
      const name = safeName(file.name);
      await store.put('sounds', name, new Blob([file], { type: 'audio/mpeg' }));
      p.amSoundPicked(slot, name);
    };
    input.onchange = () => finish(input.files[0]);
    input.oncancel = () => finish(null);
    // Browsers without the cancel event: the window gets focus back when the picker closes.
    const onFocus = () => setTimeout(() => { if (!input.files.length) finish(null); }, 1000);
    window.addEventListener('focus', onFocus);
    input.click();
  };

  // ---------- GIF export ----------
  // For each frame the editor posts (LoadVars): width, height, bgcolor and
  // data = LZW(RLE(pixels)). Then createGif posts name, delay, max.
  function lzwDecompress(s) {
    const codes = Array.from(s, (c) => c.codePointAt(0));
    if (!codes.length) return '';
    const dict = [];
    for (let i = 0; i < 256; i++) dict[i] = String.fromCharCode(i);
    let next = 256;
    let w = dict[codes[0]];
    const out = [w];
    for (let i = 1; i < codes.length; i++) {
      const k = codes[i];
      const entry = k < next && dict[k] !== undefined ? dict[k] : w + w[0];
      out.push(entry);
      dict[next++] = w + entry[0];
      w = entry;
    }
    return out.join('');
  }
  const col3 = (s, i) => ((s.charCodeAt(i) - 2) << 16) | ((s.charCodeAt(i + 1) - 2) << 8) | (s.charCodeAt(i + 2) - 2);
  function rleDecode(s, w, h, bg) {
    const px = new Uint32Array(w * h);
    let n = 0, last = bg;
    for (let i = 0; i < s.length && n < px.length;) {
      const c = s.charCodeAt(i);
      if (c === 0xff) { // repeat previous pixel
        const count = s.charCodeAt(i + 1);
        for (let k = 0; k < count && n < px.length; k++) px[n++] = last;
        i += 2;
      } else if (c === 1) { last = bg; px[n++] = bg; i += 1; }
      else { last = col3(s, i); px[n++] = last; i += 3; }
    }
    return px;
  }
  const gifFrames = new Map(); // frame key -> {w,h,px}
  routes.sendImage = async (q, req) => {
    const p = new URLSearchParams(await req.text());
    let w = +p.get('width') || 145, h = +p.get('height') || 100;
    const bgs = p.get('bgcolor') || '\x02\x02\x02';
    const bg = bgs.length === 3 ? col3(bgs, 0) : 0xffffff;
    let data = p.get('data') || '';
    // The patched editor skips its LZW step and prefixes the real size: "WxH:" + RLE.
    const m = /^(\d+)x(\d+):/.exec(data);
    if (m) { w = +m[1]; h = +m[2]; data = data.slice(m[0].length); }
    else data = lzwDecompress(data);
    gifFrames.set(p.get('frame'), { w, h, px: rleDecode(data, w, h, bg) });
    return xmlResponse('<DONE/>');
  };
  routes.createGif = async (q, req) => {
    const p = new URLSearchParams(await req.text());
    const name = p.get('name') || '';
    const keys = [...gifFrames.keys()].filter((k) => k.startsWith(name))
      .sort((a, b) => Number(a.slice(name.length)) - Number(b.slice(name.length)));
    if (!keys.length) return xmlResponse('<ERROR message="No frames received"/>');
    const frames = keys.map((k) => gifFrames.get(k));
    keys.forEach((k) => gifFrames.delete(k));
    const bytes = window.encodeGif({
      width: frames[0].w, height: frames[0].h,
      frames: frames.map((f) => f.px), delayMs: +p.get('delay') || 83,
    });
    AniMachine.lastExport = { width: frames[0].w, height: frames[0].h, frames: frames.map((f) => f.px), delayMs: +p.get('delay') || 83 };
    const url = URL.createObjectURL(new Blob([bytes], { type: 'image/gif' }));
    return xmlResponse(`<DONE gifPath="${xmlEscape(url)}"/>`);
  };
  // The editor calls this with the finished GIF's address.
  window.gifURL = (path) => AniMachine.onGif(path);

  const origFetch = window.fetch.bind(window);
  const base = new URL('.', location.href);

  window.fetch = async function (input, init) {
    const req = new Request(input, init);
    const url = new URL(req.url, location.href);
    if (url.origin === base.origin && url.pathname.startsWith(base.pathname)) {
      const rel = url.pathname.slice(base.pathname.length);
      if (rel.startsWith('api/')) {
        const name = rel.slice(4);
        const h = routes[name];
        try {
          if (h) return await h(url.searchParams, req);
          AniMachine.notice(`"${name}" is not available in the offline version.`);
          return err('Not available offline');
        } catch (e) {
          console.error('[shim]', name, e);
          return err(String(e && e.message || e));
        }
      }
      // Probe made by Macromedia's data components; there is no remoting server.
      if (rel === 'FlashServices/FlashConfigService.aspx') return new Response('', { status: 404 });
      if (rel.startsWith('sounds/')) {
        const blob = await store.get('sounds', safeName(decodeURIComponent(rel.slice(7))));
        if (blob) return new Response(blob, { status: 200, headers: { 'Content-Type': 'audio/mpeg' } });
      }
    }
    return origFetch(input, init);
  };

  // ---------- page-side compressor (ExternalInterface bridge) ----------
  // The editor streams its document out in chunks: (action,'START'),
  // (action,chunk)..., (action,'END'), and expects the result back the same
  // way through player.CompressorToEditor. We store plain XML (readable,
  // diffable files), so COMPRESS is a pass-through; DECOMPRESS also accepts
  // gzip+base64 in case a future version wants smaller files.
  const CHUNK = 40000;
  const inbox = {};
  async function decompress(s) {
    if (/^\s*</.test(s)) return s;
    try {
      const bytes = Uint8Array.from(atob(s.trim()), (c) => c.charCodeAt(0));
      const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'));
      return await new Response(stream).text();
    } catch (e) {
      AniMachine.notice('This file uses a compression format from the old Aniboom server that cannot be read.');
      throw e;
    }
  }
  function sendBack(action, text) {
    const p = AniMachine.player;
    p.CompressorToEditor(action, 'START');
    for (let i = 0; i < text.length; i += CHUNK) p.CompressorToEditor(action, text.substr(i, CHUNK));
    p.CompressorToEditor(action, 'END');
  }
  window.EditorToCompressor = function (action, msg) {
    if (msg === 'START') { inbox[action] = []; return; }
    if (msg === 'END') {
      const text = (inbox[action] || []).join('');
      delete inbox[action];
      setTimeout(async () => {
        try {
          sendBack(action, action === 'DECOMPRESS' ? await decompress(text) : text);
        } catch (e) { console.error('[shim] compressor', e); }
      }, 0);
      return;
    }
    (inbox[action] = inbox[action] || []).push(msg);
  };

  // Called by the editor after a successful save (config: urls/saveRedirect).
  window.animachineSaved = function (id) {
    AniMachine.onSaved(String(id || AniMachine._lastSavedId || ''));
  };

  // ---------- public API for the page UI ----------
  window.AniMachine = {
    player: null,
    store,
    nextId,
    notice: (m) => console.info('[AniMachine]', m),
    onSaved: () => {},
    onGif: (url) => window.open(url),
    _lastSavedId: null,
  };
})();
