/* Updated mode only: extra tools around the editor.
 * Editor commands go through ExternalInterface callbacks that the Updated SWF
 * adds (tools/inject_extras.py): amSelectAll, amDuplicate, amZoomReset,
 * amInsertFrame, amSetColor, amGetColor.
 */
(function () {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const cmd = (name, ...args) => {
    const p = AniMachine.player;
    try { return p && typeof p[name] === 'function' ? p[name](...args) : undefined; }
    catch (e) { console.warn('[AniMachine]', name, e); }
  };

  // ---------- keyboard: Ctrl/Cmd + A, D ----------
  window.addEventListener('keydown', (e) => {
    if (!(e.ctrlKey || e.metaKey) || e.altKey) return;
    const p = AniMachine.player;
    if (!p || !(document.activeElement === p || p.contains(document.activeElement))) return;
    const k = e.key.toLowerCase();
    if (k === 'a') { e.preventDefault(); cmd('amSelectAll'); }
    else if (k === 'd') { e.preventDefault(); cmd('amDuplicate'); }
  }, true);

  // ---------- toolbar ----------
  $('btnZoom').onclick = () => { cmd('amZoomReset'); AniMachine.player.focus(); };

  $('btnFrames').onclick = async () => {
    const n = parseInt(await AniMachine.ask('How many frames to add after the current one?', { input: '5', ok: 'Add' }), 10);
    if (!(n > 0)) return;
    const count = Math.min(n, 200);
    for (let i = 0; i < count; i++) cmd('amInsertFrame');
    AniMachine.notice(`Added ${count} frame${count === 1 ? '' : 's'} (copies of the current frame).`);
    AniMachine.player.focus();
  };

  const toHex = (n) => '#' + (n >>> 0 & 0xffffff).toString(16).padStart(6, '0');
  const colIn = $('colIn'), hexIn = $('hexIn');
  function showColor() {
    const c = cmd('amGetColor');
    if (typeof c === 'number') { colIn.value = toHex(c); hexIn.value = toHex(c).slice(1).toUpperCase(); }
  }
  function applyHex(hex) {
    const m = /^#?([0-9a-f]{6}|[0-9a-f]{3})$/i.exec(hex.trim());
    if (!m) { AniMachine.notice('Type a colour as 6 hex digits, like FF8800.'); return; }
    let h = m[1];
    if (h.length === 3) h = h.replace(/./g, '$&$&');
    cmd('amSetColor', parseInt(h, 16));
    colIn.value = '#' + h.toLowerCase();
    hexIn.value = h.toUpperCase();
  }
  colIn.onfocus = colIn.onclick = showColor;
  colIn.onchange = () => applyHex(colIn.value);
  hexIn.onfocus = showColor;
  hexIn.onkeydown = (e) => { if (e.key === 'Enter') { applyHex(hexIn.value); AniMachine.player.focus(); } };
  hexIn.onchange = () => applyHex(hexIn.value);

  // ---------- extra exports: PNG frames (ZIP) and video ----------
  const crcTable = new Uint32Array(256).map((_, n) => {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    return c >>> 0;
  });
  const crc32 = (b) => { let c = ~0; for (let i = 0; i < b.length; i++) c = crcTable[(c ^ b[i]) & 255] ^ (c >>> 8); return ~c >>> 0; };
  function zip(files) { // [{name, data:Uint8Array}] -> Blob (stored, no compression)
    const parts = [], dir = [];
    let off = 0;
    const enc = new TextEncoder();
    for (const f of files) {
      const name = enc.encode(f.name), crc = crc32(f.data), n = f.data.length;
      const h = new DataView(new ArrayBuffer(30));
      h.setUint32(0, 0x04034b50, true); h.setUint16(4, 20, true); h.setUint32(14, crc, true);
      h.setUint32(18, n, true); h.setUint32(22, n, true); h.setUint16(26, name.length, true);
      parts.push(h, name, f.data);
      const d = new DataView(new ArrayBuffer(46));
      d.setUint32(0, 0x02014b50, true); d.setUint16(4, 20, true); d.setUint16(6, 20, true);
      d.setUint32(16, crc, true); d.setUint32(20, n, true); d.setUint32(24, n, true);
      d.setUint16(28, name.length, true); d.setUint32(42, off, true);
      dir.push(d, name);
      off += 30 + name.length + n;
    }
    const size = dir.reduce((s, x) => s + x.byteLength, 0);
    const end = new DataView(new ArrayBuffer(22));
    end.setUint32(0, 0x06054b50, true); end.setUint16(8, files.length, true); end.setUint16(10, files.length, true);
    end.setUint32(12, size, true); end.setUint32(16, off, true);
    return new Blob([...parts, ...dir, end], { type: 'application/zip' });
  }
  function frameCanvas(ex, i, canvas) {
    const c = canvas || document.createElement('canvas');
    if (c.width !== ex.width) c.width = ex.width;
    if (c.height !== ex.height) c.height = ex.height;
    const img = new ImageData(ex.width, ex.height), d = img.data, px = ex.frames[i];
    for (let j = 0; j < px.length; j++) {
      const v = px[j];
      d[j * 4] = v >> 16 & 255; d[j * 4 + 1] = v >> 8 & 255; d[j * 4 + 2] = v & 255; d[j * 4 + 3] = 255;
    }
    c.getContext('2d').putImageData(img, 0, 0);
    return c;
  }
  const save = (blob, name) => {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = name;
    document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 2000);
  };
  const baseName = () => ($('title').textContent || 'animation').replace(/[^\w\- ]+/g, '_');

  $('pngDl').onclick = async () => {
    const ex = AniMachine.lastExport;
    if (!ex) return;
    const files = [];
    for (let i = 0; i < ex.frames.length; i++) {
      const blob = await new Promise((r) => frameCanvas(ex, i).toBlob(r, 'image/png'));
      files.push({ name: `frame_${String(i + 1).padStart(4, '0')}.png`, data: new Uint8Array(await blob.arrayBuffer()) });
    }
    save(zip(files), baseName() + '_frames.zip');
  };

  $('vidDl').onclick = async () => {
    const ex = AniMachine.lastExport;
    if (!ex || !window.MediaRecorder) { AniMachine.notice('This browser cannot record video.'); return; }
    const types = ['video/mp4;codecs=avc1', 'video/mp4', 'video/webm;codecs=vp9', 'video/webm'];
    const type = types.find((t) => MediaRecorder.isTypeSupported(t));
    if (!type) { AniMachine.notice('This browser cannot record video.'); return; }
    const btn = $('vidDl'), label = btn.textContent;
    btn.disabled = true; btn.textContent = 'Recording…';
    const canvas = frameCanvas(ex, 0);
    const stream = canvas.captureStream(0), track = stream.getVideoTracks()[0];
    const rec = new MediaRecorder(stream, { mimeType: type, videoBitsPerSecond: 4e6 });
    const chunks = [];
    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const done = new Promise((r) => { rec.onstop = r; });
    rec.start();
    // Play the animation twice if it's very short, so players don't skip it.
    const loops = ex.frames.length * ex.delayMs < 1000 ? 2 : 1;
    for (let l = 0; l < loops; l++) {
      for (let i = 0; i < ex.frames.length; i++) {
        frameCanvas(ex, i, canvas);
        track.requestFrame ? track.requestFrame() : null;
        await new Promise((r) => setTimeout(r, ex.delayMs));
      }
    }
    rec.stop();
    await done;
    save(new Blob(chunks, { type }), baseName() + (type.includes('mp4') ? '.mp4' : '.webm'));
    btn.disabled = false; btn.textContent = label;
  };
})();
