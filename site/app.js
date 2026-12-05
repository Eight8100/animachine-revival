(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const S = AniMachine.store;
  const params = new URLSearchParams(location.search);
  let currentId = params.get('id') || '';
  const SWF = { updated: 'AniMachine.swf', classic: 'AniMachine-classic.swf', retro: 'AniMachine-retro.swf', beta: 'AniMachine-beta.swf' };
  const MODE = SWF[localStorage.getItem('amMode')] ? localStorage.getItem('amMode') : 'updated';
  document.body.classList.add(MODE);
  // Beta 0.52 (2007) is kept as it was, like Retro: no page extras.
  if (MODE === 'beta') document.body.classList.add('retro');
  $('mode').value = MODE;
  $('mode').onchange = async () => {
    const next = $('mode').value;
    if (!(await AniMachine.ask(`Switch to ${$('mode').selectedOptions[0].textContent}? The editor reloads, so save your work first.`, { ok: 'Switch' }))) { $('mode').value = MODE; return; }
    localStorage.setItem('amMode', next);
    go(currentId);
  };

  function toast(msg, ms = 2500, action) {
    const t = $('toast');
    t.textContent = msg;
    if (action) {
      const b = document.createElement('button');
      b.textContent = action.label;
      b.onclick = () => { t.classList.remove('show'); action.fn(); };
      t.appendChild(b);
    }
    t.classList.toggle('has-action', !!action);
    t.classList.add('show');
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.remove('show'), ms);
  }
  AniMachine.notice = (m) => toast(m, 4000);

  // In-page replacement for confirm() / prompt(): some browsers and embedded
  // viewers block native dialogs (they silently answer "Cancel").
  // Resolves to true/false, or to the typed text (null if cancelled) when input is given.
  AniMachine.ask = (text, { input, ok = 'OK' } = {}) => new Promise((resolve) => {
    const d = $('ask'), field = $('askIn');
    $('askText').textContent = text;
    $('askOk').textContent = ok;
    field.hidden = input === undefined;
    field.value = input === undefined ? '' : String(input);
    d.onclose = () => {
      const yes = d.returnValue === 'ok';
      resolve(input === undefined ? yes : (yes ? field.value : null));
      if (AniMachine.player) AniMachine.player.focus();
    };
    d.returnValue = '';
    d.showModal();
    if (input !== undefined) { field.focus(); field.select(); } else $('askOk').focus();
  });
  const ask = AniMachine.ask;

  let leaving = false;
  function go(id) {
    leaving = true;
    const u = new URL(location.href);
    if (id) u.searchParams.set('id', id); else u.searchParams.delete('id');
    location.href = u.toString();
  }
  AniMachine.go = go;
  AniMachine.currentId = () => currentId;
  AniMachine.currentName = () => (currentId ? $('title').textContent : '');
  // Unsaved changes? Classic and Updated know (autosave.js); Retro always assumes so.
  const dirty = () => (AniMachine.isDirty ? AniMachine.isDirty() : true);

  // ---------- player ----------
  async function start() {
    let caption = '';
    if (currentId) {
      const doc = await S.get('docs', currentId);
      if (!doc) { toast('That animation is not saved in this browser.'); currentId = ''; history.replaceState(null, '', location.pathname); }
      else { caption = doc.name; }
    }
    setTitle(caption);
    const player = window.RufflePlayer.newest().createPlayer();
    $('stage').appendChild(player);
    AniMachine.player = player;
    await player.ruffle().load({
      url: SWF[MODE],
      parameters: { id: currentId, animationId: currentId, caption, isLogged: '1', animatorId: 'local' },
      allowScriptAccess: true,
      autoplay: 'on',
      unmuteOverlay: 'hidden',
      splashScreen: false,
      letterbox: 'on',
      contextMenu: 'rightClickOnly',
      logLevel: new URLSearchParams(location.search).get('log') || 'error',
      // The editor was built for a fast Flash Player; don't let Ruffle throttle it.
      frameRate: null,
      maxExecutionDuration: 60,
    });
  }

  function setTitle(name) {
    $('title').textContent = name ? name : (currentId ? '' : 'New animation (not saved yet)');
    document.title = name ? `${name} – AniMachine` : 'AniMachine';
    $('btnDl').disabled = !currentId;
  }

  AniMachine.onSaved = async (id) => {
    currentId = id;
    history.replaceState(null, '', `?id=${encodeURIComponent(id)}`);
    const doc = await S.get('docs', id);
    setTitle(doc && doc.name);
    toast('Saved in this browser.', 12000, { label: '⬇ Download a copy', fn: () => download(doc) });
    renderLib();
  };

  AniMachine.onGif = (url) => {
    const name = ($('title').textContent || 'animation').replace(/[^\w\- ]+/g, '_');
    $('gifImg').src = url;
    $('gifDl').href = url;
    $('gifDl').download = name + '.gif';
    $('gifBox').hidden = false;
  };
  $('gifClose').onclick = () => { $('gifBox').hidden = true; };

  // ---------- library ----------
  const fmt = (t) => new Date(t).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
  async function renderLib() {
    const docs = (await S.all('docs')).sort((a, b) => b.updated - a.updated);
    const list = $('libList');
    list.innerHTML = '';
    if (!docs.length) { list.innerHTML = '<p class="empty">Nothing saved yet. Use SAVE inside the editor.</p>'; return; }
    for (const d of docs) {
      const row = document.createElement('div');
      row.className = 'item';
      const name = document.createElement('div');
      name.className = 'name';
      name.title = 'Open';
      name.textContent = d.name || 'Untitled';
      const small = document.createElement('small');
      small.textContent = fmt(d.updated) + (d.id === currentId ? ' · open now' : '');
      name.appendChild(small);
      name.onclick = async () => {
        if (d.id === currentId || !dirty() || await ask(`Open "${d.name || 'Untitled'}"? Unsaved changes in the editor will be lost.`, { ok: 'Open' })) go(d.id);
      };
      const dl = document.createElement('button');
      dl.textContent = '⤓';
      dl.title = 'Download';
      dl.onclick = () => download(d);
      const ren = document.createElement('button');
      ren.textContent = '✎';
      ren.title = 'Rename';
      ren.onclick = async () => {
        const n = await ask('New name:', { input: d.name, ok: 'Rename' });
        if (!n) return;
        d.name = n.trim();
        await S.put('docs', d.id, d);
        if (d.id === currentId) setTitle(d.name);
        renderLib();
      };
      const del = document.createElement('button');
      del.textContent = '✕';
      del.title = 'Delete from this browser';
      del.onclick = async () => {
        if (!(await ask(`Delete "${d.name}" from this browser? Downloaded copies are not affected.`, { ok: 'Delete' }))) return;
        await S.del('docs', d.id);
        if (d.id === currentId) go('');
        else renderLib();
      };
      row.append(name, ren, dl, del);
      list.appendChild(row);
    }
  }

  // ---------- files ----------
  async function download(doc) {
    const blob = new Blob([doc.data], { type: 'application/xml' });
    const fileName = (doc.name || 'animation').replace(/[^\w\- ]+/g, '_') + '.animachine';
    // Save As: let the user pick the folder and name, where the browser allows it.
    if (window.showSaveFilePicker) {
      try {
        const h = await showSaveFilePicker({ suggestedName: fileName, types: [{ description: 'AniMachine animation', accept: { 'application/xml': ['.animachine'] } }] });
        const w = await h.createWritable();
        await w.write(blob); await w.close();
        toast(`Saved as ${h.name}.`);
        return;
      } catch (e) { if (e.name === 'AbortError') return; }
    }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob);
    a.download = fileName;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }

  $('btnDl').onclick = async () => {
    const doc = currentId && (await S.get('docs', currentId));
    if (doc) download(doc); else toast('Save the animation first (SAVE inside the editor).');
  };

  // A Flash local file (.sol) from the editor's BACKUP button: the backed-up
  // animation is the string "tempFile" (AMF0 or AMF3). Returns it, or null.
  function solTempFile(bytes) {
    const key = new TextEncoder().encode('tempFile');
    const utf8 = (a, b) => new TextDecoder().decode(bytes.subarray(a, b));
    for (let i = 0; i + key.length < bytes.length; i++) {
      let k = 0;
      while (k < key.length && bytes[i + k] === key[k]) k++;
      if (k < key.length) continue;
      const v = i + key.length;
      if (bytes[i - 2] === 0 && bytes[i - 1] === key.length) {          // AMF0 name
        if (bytes[v] === 0x02) { const n = bytes[v + 1] << 8 | bytes[v + 2]; return utf8(v + 3, v + 3 + n); }
        if (bytes[v] === 0x0c) { const n = (bytes[v + 1] << 24 | bytes[v + 2] << 16 | bytes[v + 3] << 8 | bytes[v + 4]) >>> 0; return utf8(v + 5, v + 5 + n); }
      }
      if (bytes[i - 1] === (key.length << 1 | 1) && bytes[v] === 0x06) { // AMF3 name, string value
        let n = 0, p = v + 1;
        for (let j = 0; j < 4; j++) {
          const b = bytes[p++];
          if (j === 3) { n = n << 8 | b; break; }
          n = n << 7 | (b & 0x7f);
          if (!(b & 0x80)) break;
        }
        return utf8(p, p + (n >> 1));
      }
    }
    return null;
  }

  $('fileIn').onchange = async (e) => {
    const f = e.target.files[0];
    e.target.value = '';
    if (!f) return;
    let text;
    if (/\.sol$/i.test(f.name)) {
      text = solTempFile(new Uint8Array(await f.arrayBuffer()));
      if (!text) { toast('No backed-up animation found in that .sol file.'); return; }
    } else text = await f.text();
    if (!/<doc[\s>]/.test(text.slice(0, 500)) && /^\s*</.test(text)) { toast('That does not look like an AniMachine file.'); return; }
    if (dirty() && !(await ask('Open this file? Unsaved changes in the editor will be lost.', { ok: 'Open' }))) return;
    const id = await AniMachine.nextId();
    const name = /\.sol$/i.test(f.name) ? 'Recovered backup' : f.name.replace(/\.(animachine|xml)$/i, '');
    await S.put('docs', id, { id, name, desc: '', runtime: '', data: text, created: Date.now(), updated: Date.now() });
    go(id);
  };

  $('btnNew').onclick = async () => {
    if (!dirty() || await ask('Start a new animation? Unsaved changes in the editor will be lost.', { ok: 'Start new' })) go('');
  };
  $('btnLib').onclick = () => { $('lib').classList.toggle('open'); renderLib(); };

  window.addEventListener('beforeunload', (e) => {
    if (AniMachine.player && !leaving && dirty()) { e.preventDefault(); e.returnValue = ''; }
  });

  // ---------- shortcut list (Classic and Updated) ----------
  const showKeys = () => { if (!$('keys').open) $('keys').showModal(); };
  $('btnKeys').onclick = showKeys;
  $('keys').onclose = () => AniMachine.player && AniMachine.player.focus();
  if (!document.body.classList.contains('retro')) {
    window.addEventListener('keydown', (e) => {
      if (e.key !== '?' || e.ctrlKey || e.metaKey || e.altKey) return;
      const a = document.activeElement;
      if (a && (a.tagName === 'INPUT' || a.tagName === 'TEXTAREA')) return;
      e.preventDefault(); e.stopImmediatePropagation();  // the editor would invert colours on "/"
      showKeys();
    }, true);
  }

  start();
  renderLib();
  if ('serviceWorker' in navigator && location.protocol !== 'file:') navigator.serviceWorker.register('sw.js').catch(() => {});
})();
