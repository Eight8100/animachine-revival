/* Classic and Updated: autosave and recovery.
 * Every few seconds the editor's animation (player.amSerialize(), added by
 * tools/inject_autosave.py) is compared with how it was when it was loaded,
 * started or last saved. If it differs, it is unsaved work: it is kept in this
 * browser, and offered back the next time AniMachine opens.
 * It also tells the page whether there are unsaved changes (AniMachine.isDirty),
 * so it only warns about leaving when there is something to lose.
 */
(function () {
  'use strict';
  if (document.body.classList.contains('retro')) return;
  const S = AniMachine.store;
  const KEY = 'autosave';
  const EVERY = 5000;
  let baseline;          // the animation as loaded / saved; undefined until the editor says it is ready
  let wrote = false;     // this tab has written the autosave slot
  let last = null;

  const ser = () => {
    const p = AniMachine.player;
    try { return p && typeof p.amSerialize === 'function' ? p.amSerialize() : null; } catch (e) { return null; }
  };
  const reset = () => { baseline = ser(); };

  // The editor calls this when a file has loaded or a new one was started.
  window.amDocLoaded = () => setTimeout(reset, 0);

  AniMachine.isDirty = () => {
    if (baseline === undefined) return false;
    const s = ser();
    if (s === null) return true;          // playing: can't tell, so assume yes
    return s !== '' && s !== baseline;
  };

  async function tick() {
    if (baseline === undefined) return;
    const s = ser();
    if (s === null || s === last) return;
    last = s;
    if (s === '' || s === baseline) {     // nothing, or back to how it was
      if (wrote) { await S.del('meta', KEY); wrote = false; }
      return;
    }
    await S.put('meta', KEY, { data: s, id: AniMachine.currentId(), name: AniMachine.currentName(), time: Date.now() });
    wrote = true;
  }
  setInterval(tick, EVERY);
  // Also on leaving the page (closing the tab, reloading)
  window.addEventListener('pagehide', tick);

  const onSaved = AniMachine.onSaved;
  AniMachine.onSaved = async (id) => {
    reset();
    last = null;
    if (wrote) { await S.del('meta', KEY); wrote = false; }
    return onSaved(id);
  };

  // ---------- recovery ----------
  (async () => {
    const a = await S.get('meta', KEY);
    if (!a || !a.data) return;
    const when = new Date(a.time).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });
    const name = a.name || 'Untitled';
    const yes = await AniMachine.ask(`Recover unsaved work? "${name}" had changes that weren't saved (${when}).`, { ok: 'Recover' });
    if (!yes) {
      if (await AniMachine.ask('Throw the unsaved work away?', { ok: 'Throw away' })) await S.del('meta', KEY);
      return;
    }
    const id = await AniMachine.nextId();
    await S.put('docs', id, { id, name: `${name} (recovered)`, desc: '', runtime: '', data: a.data, created: Date.now(), updated: Date.now() });
    await S.del('meta', KEY);
    AniMachine.go(id);
  })();
})();
