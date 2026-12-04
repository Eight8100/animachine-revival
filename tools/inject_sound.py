"""All builds: the SFX folder buttons open a file picker again.

The editor asks for an MP3 with flash.net.FileReferenceList.browse(), after
locking itself (Main.KillInteractive) until the upload ends. Ruffle has no
FileReferenceList for AS2, so no picker opened and the editor stayed locked.

Now UploadComponent.Browse() (only the sound slots use it) asks the page for
the file instead (amPickSound(slot), site/shim.js). The page stores it
where the editor loads uploaded sounds from and calls back:
  amSoundPicked(slot, name) -> SoundManager loads it into the slot, then unlocks
  amSoundCancel()           -> just unlocks
"""
from inject_cursor import var, member, ei_call
from inject_extras import callback
from inject_selbox import get, mcall

SM = mcall(get("SoundManager"), "GetInstance")
UC_PROTO = member(member(member(var("framework"), "Upload"), "UploadComponent"), "prototype")


def new_callback(owner, fn):
    """new framework.CallbackAlon(owner, fn)"""
    return [*fn, *owner, ("push", 2), *var("framework"), ("push", "CallbackAlon"), "newMethod"]


PROGRAM = [
    *UC_PROTO, ("push", "Browse"),
    ("func", [], ei_call("amPickSound", member(SM, "currentSoundUploadIndex"))),
    "setMember",
    *callback("amSoundPicked", ["slot", "name"], [
        ("push", "sm"), *SM, "defLocal",
        *mcall(get("sm"), "LoadSound", [get("slot"), get("name"),
                                        new_callback(get("sm"), member(get("sm"), "loadFinished"))]), "pop",
    ]),
    *callback("amSoundCancel", [], [*mcall(member(SM, "main"), "StartInteractive"), "pop"]),
]
