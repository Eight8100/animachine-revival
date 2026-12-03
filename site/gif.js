/*
 * Small animated-GIF encoder (GIF89a, global palette, looping).
 * encodeGif({width, height, frames: [Uint32Array of 0xRRGGBB], delayMs}) -> Uint8Array
 */
(function () {
  'use strict';

  // Pick up to 256 colours: exact if few enough, otherwise the most used ones.
  function buildPalette(frames) {
    const counts = new Map();
    for (const f of frames) for (let i = 0; i < f.length; i++) counts.set(f[i], (counts.get(f[i]) || 0) + 1);
    let colors = [...counts.keys()];
    if (colors.length > 256) colors = colors.sort((a, b) => counts.get(b) - counts.get(a)).slice(0, 256);
    const index = new Map(colors.map((c, i) => [c, i]));
    const cache = new Map();
    const lookup = (c) => {
      let i = index.get(c);
      if (i !== undefined) return i;
      i = cache.get(c);
      if (i !== undefined) return i;
      let best = 0, bd = Infinity;
      const r = c >> 16, g = (c >> 8) & 255, b = c & 255;
      for (let k = 0; k < colors.length; k++) {
        const p = colors[k];
        const dr = r - (p >> 16), dg = g - ((p >> 8) & 255), db = b - (p & 255);
        const d = dr * dr * 3 + dg * dg * 4 + db * db * 2;
        if (d < bd) { bd = d; best = k; }
      }
      cache.set(c, best);
      return best;
    };
    let bits = 1;
    while ((1 << bits) < colors.length) bits++;
    return { colors, lookup, bits };
  }

  class Bytes {
    constructor() { this.a = []; }
    byte(b) { this.a.push(b & 255); }
    word(w) { this.byte(w); this.byte(w >> 8); }
    str(s) { for (const ch of s) this.byte(ch.charCodeAt(0)); }
    bytes(arr) { for (const b of arr) this.byte(b); }
  }

  // GIF variable-width LZW.
  function lzw(indices, minCode) {
    const out = [];
    let cur = 0, nbits = 0;
    const clear = 1 << minCode, eoi = clear + 1;
    let size = minCode + 1, next = eoi + 1;
    let dict = new Map();
    const emit = (code) => {
      cur |= code << nbits; nbits += size;
      while (nbits >= 8) { out.push(cur & 255); cur >>>= 8; nbits -= 8; }
    };
    emit(clear);
    let prefix = indices[0];
    for (let i = 1; i < indices.length; i++) {
      const k = indices[i];
      const key = prefix * 4096 + k;
      const hit = dict.get(key);
      if (hit !== undefined) { prefix = hit; continue; }
      emit(prefix);
      if (next < 4096) {
        dict.set(key, next++);
        if (next > (1 << size) && size < 12) size++;
      } else {
        emit(clear);
        dict = new Map(); size = minCode + 1; next = eoi + 1;
      }
      prefix = k;
    }
    emit(prefix);
    emit(eoi);
    if (nbits > 0) out.push(cur & 255);
    return out;
  }

  window.encodeGif = function ({ width, height, frames, delayMs }) {
    const pal = buildPalette(frames);
    const b = new Bytes();
    b.str('GIF89a');
    b.word(width); b.word(height);
    b.byte(0x80 | ((pal.bits - 1) << 4) | (pal.bits - 1)); b.byte(0); b.byte(0);
    for (let i = 0; i < (1 << pal.bits); i++) {
      const c = pal.colors[i] || 0;
      b.byte(c >> 16); b.byte(c >> 8); b.byte(c);
    }
    b.bytes([0x21, 0xff, 11]); b.str('NETSCAPE2.0'); b.bytes([3, 1, 0, 0, 0]); // loop forever
    const delay = Math.max(2, Math.round(delayMs / 10));
    const minCode = Math.max(2, pal.bits);
    for (const f of frames) {
      b.bytes([0x21, 0xf9, 4, 0]); b.word(delay); b.bytes([0, 0]);
      b.byte(0x2c); b.word(0); b.word(0); b.word(width); b.word(height); b.byte(0);
      const idx = new Uint16Array(f.length);
      for (let i = 0; i < f.length; i++) idx[i] = pal.lookup(f[i]);
      b.byte(minCode);
      const data = lzw(idx, minCode);
      for (let i = 0; i < data.length; i += 255) {
        const chunk = data.slice(i, i + 255);
        b.byte(chunk.length); b.bytes(chunk);
      }
      b.byte(0);
    }
    b.byte(0x3b);
    return new Uint8Array(b.a);
  };
})();
