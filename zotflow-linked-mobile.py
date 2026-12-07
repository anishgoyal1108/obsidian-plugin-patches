#!/usr/bin/env python3
"""Linked PDFs in the ZotFlow reader on iOS and Android, patched into ZotFlow's built main.js.

ZotFlow (through 1.7.1) opens a Zotero *linked* attachment only on desktop: it joins the Linked
Attachment Base Directory with the attachment's relative path and reads that OS path with Node. On
iOS/Android those three host functions throw ("Cannot resolve an OS path on mobile"), so "Read in
ZotFlow" opens an empty reader. When every PDF is a linked attachment filed inside the vault (ZotMoov
does this), nothing opens on the iPad.

The patch changes only the mobile branch of those three functions: the path is joined in plain JS,
and the file is read from the vault. It finds the file as the longest tail of the desktop path that
exists in the vault (`/home/me/Vault/Papers/X/y.pdf` -> `Papers/X/y.pdf`), then by file name anywhere
in the vault. Desktop behaviour is untouched. Annotations and two-way sync are ZotFlow's own (Zotero
annotation items through the Web API) and need no patch.

Second fix, same patch: ZotFlow keeps the Zotero API key in Obsidian's keychain, which is per vault
and per device and never syncs. A vault where the key was never pasted (a second vault, or one made by
copying another) opens a blank reader ("Key  doesn't exist" in the console). After loading settings, a
vault with no key now adopts the one key ZotFlow has verified on that device (the `keys` table of its
local database, which all vaults on a device share) and saves it to that vault's keychain. Nothing
leaves the device. With no key or several keys in the table it does nothing.

Third: when the reader cannot open because there is no key, or because the paper is not in ZotFlow's
library on this device (each device keeps its own copy and ZotFlow does not sync by itself: a new
vault is empty until "ZotFlow: Sync all libraries" has run), ZotFlow shows an empty tab and logs to a
console a tablet does not have. The patch writes the reason into the tab, with a button that opens the
settings or starts the sync.

The edits live in zotflow-linked-mobile.json, shared with install.js, which applies the same patch
on the device itself. They are anchored on ZotFlow's error strings, not on minified names; when an
anchor is missing (ZotFlow changed that code, or fixed it upstream) nothing is written and the anchor
is named. Idempotent (marker /*zf-linked-mobile-N*/). A ZotFlow update overwrites main.js: run this
again, then reload the plugin. The untouched file is kept outside the vault, in
~/.local/share/zotflow-linked-mobile/main.<version>.js (under $XDG_DATA_HOME when that is set).

    zotflow-linked-mobile.py <vault>...            # patch (or report already patched)
    zotflow-linked-mobile.py --check <vault>...    # exit 1 if a vault is not patched
    zotflow-linked-mobile.py --restore <vault>...  # put the originals back

Vaults can also be listed in OBSIDIAN_VAULTS, separated like PATH.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "zotflow-linked-mobile.json").read_text(encoding="utf-8"))
MARK = SPEC["marker"]
DATA = Path(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"))
KEEP = DATA / "zotflow-linked-mobile"


def vaults(args: list[str]) -> list[Path]:
    paths = args or [p for p in os.environ.get("OBSIDIAN_VAULTS", "").split(os.pathsep) if p]
    return [Path(os.path.expanduser(p)) for p in paths]


def apply(src: str) -> tuple[str | None, str]:
    """Return (patched source, message); source is None when nothing should be written."""
    if MARK in src:
        return None, "already patched"
    out = src
    for e in SPEC["edits"]:
        n = len(re.findall(e["find"], out))
        if n == 0 and e["done"] in out:
            continue  # applied by an earlier version of this patch
        if n != 1:
            return None, f"anchor '{e['name']}' matched {n} times (expected 1); nothing changed"
        out = re.sub(e["find"], re.sub(r"\$(\d)", r"\\g<\1>", e["replace"]), out)
    out = re.sub(SPEC["helperPattern"], "", out)  # an older helper, when upgrading
    end = out.find("*/\n") if out.startswith("/*") else -1
    banner_end = 0 if end < 0 else end + 3
    return out[:banner_end] + SPEC["helper"] + out[banner_end:], "patched"


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    modes = [a for a in args if a.startswith("--")]
    if any(m not in ("--check", "--restore") for m in modes) or len(modes) > 1:
        print("usage: zotflow-linked-mobile.py [--check | --restore] <vault>...", file=sys.stderr)
        return 2
    mode = modes[0] if modes else ""
    targets = vaults([a for a in args if not a.startswith("--")])
    if not targets:
        print("usage: zotflow-linked-mobile.py [--check | --restore] <vault>...   (or set OBSIDIAN_VAULTS)", file=sys.stderr)
        return 2
    rc = 0
    for vault in targets:
        plugin = vault / ".obsidian" / "plugins" / SPEC["plugin"]
        js = plugin / "main.js"
        if not js.exists():
            print(f"{vault.name}: ZotFlow is not installed; skipped")
            continue
        version = json.loads((plugin / "manifest.json").read_text())["version"]
        keep = KEEP / f"main.{version}.js"
        src = js.read_text(encoding="utf-8")
        if mode == "--check":
            ok = MARK in src
            print(f"{vault.name}: ZotFlow {version} {'patched' if ok else 'NOT patched'}")
            rc |= 0 if ok else 1
            continue
        if mode == "--restore":
            if "/*zf-linked-mobile-" not in src:
                print(f"{vault.name}: not patched; nothing to restore")
            elif keep.exists():
                shutil.copyfile(keep, js)
                print(f"{vault.name}: restored ZotFlow {version} from {keep}")
            else:
                print(f"{vault.name}: no saved original for {version} in {KEEP}")
                rc = 1
            continue
        out, msg = apply(src)
        if out is None:
            print(f"{vault.name}: ZotFlow {version} {msg}")
            rc |= 0 if msg == "already patched" else 1
            continue
        KEEP.mkdir(parents=True, exist_ok=True)
        tmp = KEEP / "patched-check.cjs"  # outside the vault, so a sync client never sees it
        tmp.write_text(out, encoding="utf-8")
        if shutil.which("node"):
            chk = subprocess.run(["node", "--check", str(tmp)], capture_output=True, text=True)
            if chk.returncode != 0:
                tmp.unlink()
                print(f"{vault.name}: patched file fails node --check; nothing changed\n{chk.stderr[:400]}")
                rc = 1
                continue
        if not keep.exists() and "/*zf-linked-mobile-" not in src:  # never keep an older patched file as the original
            shutil.copyfile(js, keep)
        js.write_text(out, encoding="utf-8")
        tmp.unlink()
        print(f"{vault.name}: ZotFlow {version} patched (original in {keep})" if keep.exists() else f"{vault.name}: ZotFlow {version} patched (it carried an older patch; no original saved)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
