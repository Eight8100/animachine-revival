# Getting AniMachine v0.52beta (original/flash-2007.swf) to run: notes

Status on 2026-12-05: **it doesn't run yet.** Ruffle draws the whole interface (v 0.52beta label, SHAPESHIFTER title, grey canvas), but no button or tool responds. The page never receives a single request from it, not even for its config (`FlashServices/FlashConfigService.aspx`, which `site/shim.js` answers with 404 for 0.700).

## What's known

* The file is CWS version 8 and 688 KB unpacked. It has 89 init blocks and 39 frame blocks. Compared with 0.700 it has no ExportWindow, LZW/CompressionInterface, SharedObjectManager or mx.controls classes. It does have mx.services (SOAP/WSDL), plus ShapeRectangle and two junk classes, TimeBombA and TimeBombB.
* There are 91 tags of type 253, which Ruffle reports as "Unknown tag code: 253". These are obfuscator filler and are harmless.
* Ruffle also logs dozens of `Avm1::pop: Stack underflow` warnings.
* **The obfuscation** works as a state machine on a local variable named `"\x01"` (`push '\x01', N; defLocal`, then `getVar / push K / equals / not / if`, `add`/`sub` to change the state, `push True; goto` and `if` that pops a value pushed earlier by the junk). Real instructions are pieces reached from different state values, and after each piece the code jumps back into the dispatcher. `tools/as2dis.py` reads the bytes straight through, so it shows only junk for 0.52.
* `tools/as2flow.py` follows jumps and ifs statically (`python3 -I tools/as2flow.py original/flash-2007.swf Main`). That isn't enough, because the dispatcher's targets depend on the state value.
* `tools/as2junk_probe.py` runs only the junk, concretely, from offset 0. In each class it reaches the first real instruction (a `constants` pool) with an empty stack. For example, Main reaches offset 474 after 648 steps, and Shape reaches 1273.

## Next step (plan)

Write a deobfuscator in `tools/`:
1. Run each block as a mixed program. The junk runs concretely (only the `"\x01"` variable, constant pushes, `equals`, `not`, `if`, `add`, `sub`, `jump`). Real instructions are recorded and given a symbolic stack effect: argument counts for `callMethod`, `callFunc`, `new`, `newMethod` and `initArray`/`initObject` are concrete constants pushed just before.
2. Where a real `if` appears, explore both branches. Track state as (pc, value of `"\x01"`, junk stack) and memoise it.
3. Write the real instructions back out as clean bytecode with recomputed jump offsets, then rebuild the SWF (DoInitAction / DoAction tags) with `tools/avm1.py`.

After that, check whether it runs in Ruffle. If it still stalls, read the clean code to see how it loads its config through mx.services WebService, and answer that from `site/shim.js` the same way 0.700's config is answered. Then plan saving/loading.
