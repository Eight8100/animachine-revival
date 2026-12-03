/*
 * System cursors for the editor. The injected AS2 code (tools/inject_cursor.py)
 * calls amCursor(name) whenever the editor wants a tool cursor, and
 * amCursorRot(degrees) when a handle cursor should turn with the shape.
 * "select" means "no special cursor": Ruffle's own arrow/hand is shown.
 */
(function () {
  'use strict';

  const svg = (body, hx, hy, fallback) =>
    `url("data:image/svg+xml,${encodeURIComponent(
      `<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'>${body}</svg>`
    )}") ${hx} ${hy}, ${fallback}`;

  // White outline under black strokes so they show on any colour.
  const stroke = (d, extra = '') =>
    `<g fill='none' stroke-linecap='round' stroke-linejoin='round'>` +
    `<path d='${d}' stroke='white' stroke-width='4'/>` +
    `<path d='${d}' stroke='black' stroke-width='1.6'/>${extra}</g>`;

  const ROTATE = svg(
    stroke('M18.5 12a6.5 6.5 0 1 1-2-4.7 M17 3.5v4.3h-4.3'),
    12, 12, 'crosshair');

  const DROPPER = svg(
    stroke('M3.5 20.5l2-.5 9-9-1.5-1.5-9 9z M13 9.5l2-2 M15 7.5l1.5-1.5a2.1 2.1 0 0 1 3 3L18 10.5l-3-3'),
    3, 21, 'crosshair');

  // Double-headed arrow at any angle (0 = horizontal).
  const arrowCache = new Map();
  function resizeArrow(deg) {
    const a = ((Math.round(deg / 5) * 5) % 180 + 180) % 180;
    if (!arrowCache.has(a)) {
      arrowCache.set(a, svg(
        `<g transform='rotate(${a} 12 12)'>${stroke('M4 12h16 M7.5 8.5L4 12l3.5 3.5 M16.5 8.5L20 12l-3.5 3.5')}</g>`,
        12, 12, a < 23 || a > 157 ? 'ew-resize' : a < 68 ? 'nwse-resize' : a < 113 ? 'ns-resize' : 'nesw-resize'));
    }
    return arrowCache.get(a);
  }

  let name = 'select';
  let rotation = 0;
  let down = false;

  function cssFor(n) {
    switch (n) {
      case 'move': return 'move';
      case 'rot': case 'rotateHandle': return ROTATE;
      case 'scaleRight': case 'pullHandle': return resizeArrow(rotation);
      case 'skew': return resizeArrow(rotation + 90);
      case 'mousePivot': case 'innerCrsr': return 'crosshair';
      case 'picker': case 'pickerX': return DROPPER;
      case 'pan': return down ? 'grabbing' : 'grab';
      case 'zoomIn': return 'zoom-in';
      case 'zoomOut': return 'zoom-out';
      default: return ''; // select / selection / unknown: let Ruffle decide
    }
  }

  let styled = null;
  function apply() {
    const p = window.AniMachine && AniMachine.player;
    if (!p) return;
    if (p.shadowRoot && styled !== p) {
      const st = document.createElement('style');
      st.textContent = ':host(.am-cursor), :host(.am-cursor) * { cursor: var(--am-cursor) !important; }';
      p.shadowRoot.appendChild(st);
      styled = p;
    }
    const css = cssFor(name);
    if (css) { p.style.setProperty('--am-cursor', css); p.classList.add('am-cursor'); }
    else p.classList.remove('am-cursor');
  }

  window.amCursor = (n) => { name = String(n || 'select'); if (!/^(rot|scaleRight|skew)/.test(name)) rotation = 0; apply(); };
  window.amCursorRot = (deg) => { rotation = Number(deg) || 0; apply(); };
  window.addEventListener('pointerdown', () => { down = true; if (name === 'pan') apply(); }, true);
  window.addEventListener('pointerup', () => { down = false; if (name === 'pan') apply(); }, true);
})();
