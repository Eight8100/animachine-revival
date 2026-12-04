"""Classic and Updated: autosave / recovery support (the page does the storing,
site/autosave.js).

* amSerialize() returns the animation as the editor saves it (the same <doc>
  XML that Main.startSerilizeFile builds, but in one go and without its
  progress windows); "" when there are no shapes at all; null while playing.
* The page is told when a document has finished loading or a new one was
  started (amDocLoaded), so it can tell edits from loading.

    Main.prototype.amCreateNewDoc = Main.prototype.createNewDoc;
    Main.prototype.createNewDoc = function (n, interactive, id) {
      this.amCreateNewDoc(n, interactive, id);
      if (interactive) ExternalInterface.call("amDocLoaded");   // New, not a file being parsed
    };
    (finishParsingFrame likewise, always)
"""
from inject_cursor import var, member
from inject_extras import callback
from inject_selbox import get, mcall, add

MP = member(member(var("_global"), "Main"), "prototype")
M = member(member(var("_global"), "Main"), "instance")
THIS = get("this")


def notify():
    ei = member(member(var("flash"), "external"), "ExternalInterface")
    return [("push", "amDocLoaded"), ("push", 1), *ei, ("push", "call"), "callMethod", "pop"]


def s(*parts):
    """s = s + part + part ..."""
    prog = get("s")
    for p in parts:
        prog = add(prog, p if isinstance(p, list) else [("push", p)])
    return [("push", "s"), *prog, "setVar"]


SCREEN = member(get("m"), "screen")
AREA = mcall(SCREEN, "__get__ScreenErea")

SERIALIZE = [
    ("push", "m"), *M, "defLocal",
    *mcall(get("m"), "__get__PlayingState"), "not", ("if", "go"),
    ("push", None), "return",
    ("label", "go"),
    ("push", "s"), ("push", '<doc ver="1.0" screenXsize="'), "defLocal",
    *s(member(AREA, "_width"), '" screenYSize="', member(AREA, "_height"), '" fps="', member(get("m"), "fps"),
       '" frames="', member(member(get("m"), "frames"), "length"), '" backgroundColor="',
       mcall(mcall(SCREEN, "__get__BackgroundColor"), "toString", [[("push", 16)]]), '"'),
    ("push", "sn"), *mcall(member(get("m"), "soundManager"), "__get__SoundNameList"), "defLocal",
    ("push", "i"), ("push", 0), "defLocal",
    ("label", "snd"),
    *get("i"), *member(get("sn"), "length"), "lt", "not", ("if", "sndEnd"),
    *s(" sound", get("i"), '="', get("sn") + get("i") + ["getMember"], '"'),
    ("push", "i"), *get("i"), ("push", 1), "add2", "setVar",
    ("jump", "snd"),
    ("label", "sndEnd"),
    *s(">"),
    ("push", "n"), ("push", 0), "defLocal",
    ("push", "i"), ("push", 0), "setVar",
    ("label", "frm"),
    *get("i"), *member(member(get("m"), "frames"), "length"), "lt", "not", ("if", "frmEnd"),
    ("push", "f"), *member(get("m"), "frames"), *get("i"), "getMember", "defLocal",
    # a frame nobody has drawn in has no content array yet: count it as 0
    ("push", "n"), *get("n"), *member(member(get("f"), "content"), "length"),
    "dup", ("push", None), "eq2", "not", ("if", "counted"), "pop", ("push", 0), ("label", "counted"),
    "add2", "setVar",
    *s(mcall(get("f"), "Serialize")),
    ("push", "i"), *get("i"), ("push", 1), "add2", "setVar",
    ("jump", "frm"),
    ("label", "frmEnd"),
    *get("n"), ("push", 0), "eq2", "not", ("if", "full"),
    ("push", ""), "return",
    ("label", "full"),
    *s("</doc>"),
    *get("s"), "return",
]

PROGRAM = [
    *MP, ("push", "amCreateNewDoc"), *member(MP, "createNewDoc"), "setMember",
    *MP, ("push", "createNewDoc"),
    ("func", ["n", "inter", "id"], [
        *mcall(THIS, "amCreateNewDoc", [get("n"), get("inter"), get("id")]), "pop",
        *get("inter"), "not", ("if", "end"),
        *notify(),
        ("label", "end"),
    ]),
    "setMember",
    *MP, ("push", "amFinishParsing"), *member(MP, "finishParsingFrame"), "setMember",
    *MP, ("push", "finishParsingFrame"),
    ("func", [], [*mcall(THIS, "amFinishParsing"), "pop", *notify()]),
    "setMember",
    *callback("amSerialize", [], SERIALIZE),
]
