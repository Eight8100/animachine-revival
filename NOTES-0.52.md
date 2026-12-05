# AniMachine v0.52beta (original/flash-2007.swf): notes

Status on 2026-12-05: **it runs** as the "Beta 0.52 (2007)" mode (`site/AniMachine-beta.swf`, built by `tools/build052.py`). Tested in Ruffle: drawing shapes, selecting, saving to the browser library, reopening, the SFX folder button (asks the page, no freeze), and opening a 0.52 save in the Updated mode.

## Why it didn't run

* **Obfuscation.** Each action block (89 DoInitAction, 39 DoAction, 5 PlaceObject2 clip events) hides its code in a state machine on a local variable `"\x01"`: `push '\x01', N; defLocal`, then `getVar / push K / equals / not / if` dispatch, `add`/`sub` to change state, `push True; jump`. The real code mostly lives in the **tag-253 filler just before the block**: the block jumps backwards out of itself (offset -13 for DoInitAction, -11 for DoAction) into that tag. Flash Player read code from the whole file buffer, so that worked; Ruffle bounds each block, so jumping out just ended the block and no class was defined. The UI drew because it is timeline art.
* **Time bomb.** `Main.init` asks `TimeBombB.GetPermission()` and returns if refused: refused when the month is after April or the year isn't 2007, and a "burned" flag is written to the SharedObject `SHARED_OBJ_NAME`.

## How it's fixed

* `tools/deobf052.py` runs each block over the whole decompressed SWF: junk concretely (state var, constant `equals`/`not`/`add`/`sub`, known-condition `if`s, jumps), real instructions as nodes with symbolic stack effects, both sides of real `if`s (worklist, memoised on pc + state + stack shape; for-in loops drop their enumerate marker on the exit branch). Push items are kept only if a real instruction uses them. Nodes are laid out again with fresh jumps; functions without the `"\x01"` marker are copied as they are. Tag 253 is dropped. 133/133 blocks clean; every jump lands on an instruction inside its own function.
* `tools/build052.py`: deobfuscate, then inject (before the frame script that starts `Main`) `TimeBombB.prototype.GetPermission = function () { return true; }` and the SFX folder fix (`tools/inject_sound.py`). Deterministic: the Pages workflow rebuilds it and compares.

## Notes

* FlashVars and config keys match 0.700, so `site/shim.js` serves it unchanged. Saves use the same `<doc>` XML (no `ver` attribute) and open in 0.700.
* Contents: four shapes (circle, square, triangle, half circle) in black/white, onion skin, FPS 12/24, NEW / SAVE / HELP. No GIF export, backup/restore, LZW compressor or colour picker. Includes mx.services (SOAP) classes it doesn't seem to use for config.
* Not tested yet: loading a real MP3 into a sound slot, playback with sounds, Safari/iPad.
