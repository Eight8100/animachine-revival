# AniMachine Revival

A working, browser-based revival of **AniMachine**, the Aniboom "Shapeshifter" frame-by-frame shape animator (Flash 8 / ActionScript 2, "Beta 0.700"). It runs on [Ruffle](https://ruffle.rs), so it needs no Flash plugin and none of Aniboom's long-gone servers.

## ▶ Use it: **https://eight8100.github.io/animachine-revival/**

Just open the link. There's nothing to install, build or run. It works in any modern browser (Chrome, Edge, Firefox, Safari).

## Modes

A switch at the top right picks between:

* **Retro:** the editor exactly as Aniboom shipped it, with only the fixes it needs to run (`site/AniMachine-retro.swf`): GIF export, and the SFX folder buttons (they asked for the file through Flash's FileReferenceList, which Ruffle lacks, so the editor locked up; the page's file picker is used instead). Original drawn cursor, 145 × 100 GIFs.
* **Classic:** Retro plus your system cursor (no drawn cursor, no hand over the whole canvas) and faster GIF export (`site/AniMachine-classic.swf`), a **⌨ Shortcuts** list (or press **?**), and autosave: unsaved work is kept in the browser every few seconds and offered back next time, and leaving or starting a new animation only warns when something is unsaved. Still 145 × 100 GIFs, no extra editor tools.
* **Updated** (default): everything below plus quality-of-life extras: system cursors, 435 × 338 GIFs, **⟲ Zoom 100 %**, a colour box and hex field (RGB / HSL / hex), **Ctrl+A** select all, **Ctrl+D** duplicate, **Alt/Option+drag** to drag off a copy, **Shift+drag** on a selected shape moves it along one axis (the original only did this when Shift was pressed mid-drag), **Backspace** deletes, a selection box that follows the shapes' rotation (so stretching a rotated shape no longer skews it), rotation that keeps grouped shapes locked together (each turn is worked out from where the shapes started, so tiny rounding errors can't build up during a long drag), PNG-frames ZIP and video (MP4/WebM) export, and Save As to a folder of your choice where the browser allows it.
* **Beta 0.52 (2007):** an early version, v0.52beta, as archived in March 2007 (`site/AniMachine-beta.swf`, built from `original/flash-2007.swf`). Four shapes in black or white, no GIF export, no backup/restore. Kept as it was, like Retro, with only the fixes it needs to run (see *Beta 0.52* below). Its saves use the same format, so they open in the other modes too.

The "Beta 0.700" label beside the editor shows in Retro only; Classic says "Classic Mode" and Updated says "QoL Mode", in Gillius ADF No2 Cond (a free Gill Sans look-alike), narrowed and thickened to match the original label's Gill Sans MT Condensed, and embedded in the SWF as glyph shapes.

All modes work offline after the first visit (service worker) and can be installed as an app.

## What was broken, and what this fixes

The archived `AniMachine.swf` depended on Aniboom's website for almost everything. On its own it stopped at **"Loading Config"** forever.

| Feature | Original SWF today | This revival |
|---|---|---|
| Start-up | Stuck on "Loading Config" (needed `config.xml` from the server) | Ships its own `config.xml` |
| Save | Stuck on "Compressing Data" (needed a compressor script on the host page, then a server upload) | Compressor and save handled in the page. Animations are stored in the browser (IndexedDB) |
| Load / open | Server only | **My animations** list, plus **Open file…** and **⬇ Download** (`.animachine`, plain XML) |
| Export to GIF | Button wired to nothing in this build, and the export window was attached to a container that didn't exist yet | Two tiny SWF patches; the GIF is decoded and encoded in the browser, then offered for download |
| Sound upload | Uploaded to the server | Upload is caught and stored in the browser (not yet tested end to end, see below) |
| Help | Opened a dead Aniboom URL | Local `help.html` |
| Cursor | Hid the real pointer and drew a lagging XP-style cursor. Large areas such as the canvas showed the hand | Your normal system cursor, with no lag. The hand only appears on buttons. Proper cursors for move, rotate, resize (the arrow turns to match the handle), pivot, pan, zoom and the colour dropper |
| Backup / Restore | Flash local storage | Works as before (Ruffle keeps it in browser storage). **Open file…** also takes an old Flash backup file, `shapeShifter_backup3.sol`, and opens the animation in it |

## How it works

* `site/shim.js` stands in for the old server. Ruffle makes its network requests through `window.fetch`, so the shim answers the editor's `api/*` requests (save, load, icon, sound upload, per-frame GIF upload, create GIF) from IndexedDB. It also provides the `EditorToCompressor` ExternalInterface bridge that the editor expects on the page.
* `site/gif.js` is a small animated-GIF encoder. The editor sends each frame as run-length encoded pixels compressed with LZW. The shim decodes them and builds the GIF.
* `tools/inject_cursor.py` is ActionScript added to the SWF, assembled by `tools/avm1.py`, a tiny AS2 assembler. It sends the editor's cursor changes to `site/cursor.js`, which shows matching CSS cursors, and it turns off the hand cursor on large background clips.
* `tools/inject_extras.py` (Updated build only) adds ExternalInterface callbacks (`amSelectAll`, `amDuplicate`, `amZoomReset`, `amSetColor`, `amGetColor`, `amInfo`) that call the editor's own methods; `site/updated.js` is the page side.
* `tools/inject_selbox.py` (Updated build only) wraps `TransformTool.Draw` so the box is rebuilt in the shapes' own orientation when they all share one.
* `site/sw.js` caches every file for offline use.
* `tools/patch_swf.py` applies same-length bytecode patches to `original/AniMachine.swf` and writes `site/AniMachine.swf`. Every patch must match exactly once, or nothing is written. It then injects the cursor and extras code. `--classic` builds the Classic SWF (export fixes + system cursors), `--retro` the Retro SWF (export fixes only).
* `tools/build052.py` builds the Beta 0.52 SWF (see below).
* `tools/as2dis.py` is a minimal AS2 disassembler that was used to work all this out: `python3 -I tools/as2dis.py original/AniMachine.swf asm/`.

### Beta 0.52

`original/flash-2007.swf` (from the Wayback Machine, March 2007) was obfuscated, and Ruffle drew its interface but nothing responded. `tools/build052.py` makes it work:

1. `tools/deobf052.py` removes the obfuscation. Each code block hid its real code in a "state machine" on a variable named `"\x01"`, and started by jumping *backwards out of the block* into a filler tag (code 253) just before it. The old Flash Player read code straight from the file, so that worked there; Ruffle keeps each block to itself, so the classes were never defined. The deobfuscator runs the junk, records the real instructions (following both sides of real `if`s), and writes them back as plain code, including the `onClipEvent` code in PlaceObject2 tags. Result: 133 blocks, all clean.
2. The beta had a time bomb: `TimeBombB.GetPermission()` refused to start the editor after April 2007 (and wrote a "burned" flag to local storage). It now always says yes.
3. The SFX folder fix from the other modes (`tools/inject_sound.py`).

Its FlashVars (`animationId`, `caption`, `isLogged`, `animatorId`) and config keys are the same as 0.700's, so the same page and shim serve it.

### Server protocol (for reference)

| Request | Sent | Expected reply |
|---|---|---|
| `config.xml` | – | `<config><urls>…</urls><icon>…</icon></config>` |
| `save?name=&id=&runtime=&desc=` | POST body: document XML (after the compressor) | `<success id="N">name</success>` or `<error>msg</error>` |
| `saveIcon?id=N` | POST body: serialised thumbnail | `<success/>` |
| `load?id=N` | – | `<data>document</data>` |
| `sendImage` | form: `frame`, `width`, `height`, `bgcolor`, `data` | `<DONE/>` |
| `createGif` | form: `name`, `delay`, `max` | `<DONE gifPath="…"/>`, then it calls JS `gifURL(path)` |
| ExternalInterface | `EditorToCompressor(action, START/chunk/END)` ⇄ `CompressorToEditor(...)` | |

### Old backups (.sol)

BACKUP saved one animation (the last one backed up) to a Flash local file, `shapeShifter_backup3.sol`, on the user's own computer, never on Aniboom's servers. So copies may still be on old computers, in Flash Player's `#SharedObjects` folder under `www.aniboom.com`:

* Windows XP: `C:\Documents and Settings\<name>\Application Data\Macromedia\Flash Player\#SharedObjects\…`
* Windows Vista and later: `C:\Users\<name>\AppData\Roaming\Macromedia\Flash Player\#SharedObjects\…`
* Chrome's built-in Flash: `…\AppData\Local\Google\Chrome\User Data\Default\Pepper Data\Shockwave Flash\WritableRoot\#SharedObjects\…`
* Mac: `~/Library/Preferences/Macromedia/Flash Player/#SharedObjects/…`

The animation is the `tempFile` string inside it (AMF0 or AMF3), the same `<doc>` XML a save writes. **Open file…** reads it and adds it to *My animations* as "Recovered backup".

Animations saved to Aniboom's servers are gone: the Wayback Machine never captured the load service (`LoadShapeshifterService.aspx` / `LoadShapeshifterForPlayerService.aspx`) while the site was live; its only captures are 2023–2026 parked-domain pages.

Startup FlashVars: `id` / `animationId` (animation to load), `caption`, `isLogged`, `animatorId`.

## For developers: run a local copy

Only needed if you want to change the code. Everyone else can use the link above.

```bash
python3 -I tools/logserver.py 8790
```

Then open <http://localhost:8790/>. The server logs every request to `requests.log`. Add `&log=info` to the URL to see the editor's `trace()` output in the browser console.

## Publish on GitHub Pages

1. Create a GitHub repository and push this folder to its `main` branch.
2. In the repository, go to **Settings → Pages → Build and deployment** and pick **GitHub Actions**.
3. The workflow in `.github/workflows/pages.yml` checks the patches and publishes the `site/` folder.

## Known limits

* Saved animations live in the browser that made them. Clearing site data deletes them, so download a copy.
* GIFs come out at 435 × 338 pixels (three times the original 145 × 100). Export takes a few seconds per frame, because the editor reads every pixel in ActionScript.
* Uploaded sounds stay in the browser and are not inside downloaded files.
* Old files saved on Aniboom's servers can't be opened if they used the server's compression format.

## Credits and licences

* AniMachine / Shapeshifter: originally made by Aniboom. `original/AniMachine.swf` is the archived Beta 0.700 build, kept unchanged; the site is built from it.
* `original/flash-2007.swf` is an earlier build, "v 0.52beta" (13 March 2007, from the Wayback Machine: `web.archive.org/web/20070316234851/http://www.aniboom.com/media/flash/flash.swf`), kept for the record only. It has no GIF export, backup/restore or save compression yet, and fetched its settings from an Aniboom web service. Its code is obfuscated and it does not run in Ruffle: the interface appears but nothing responds.
* [Ruffle](https://github.com/ruffle-rs/ruffle) (MIT or Apache-2.0), bundled in `site/ruffle/` with its licence files.
* The revival code (`site/*.js`, `site/*.html`, `tools/`) is new work.
* Gillius ADF No2 Cond by Hirwen Harendal (Arkandis Digital Foundry), GPL v2 or later with the font exception: the mode label's letters are made from it. The font and its README are in `tools/fonts/`.
