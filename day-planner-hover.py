#!/usr/bin/env python3
"""Hover tooltips for Day Planner (obsidian-day-planner), patched into its built main.js.

Day Planner draws a calendar event as its title only (it parses DESCRIPTION and LOCATION but never shows
them) and a clock entry as its note's name. This adds a `title` tooltip to both:
  calendar block   summary · time (or "all day") · 📍 location · the description (HTML stripped)
  clock/log block  the note's name · time. When the matching entry in the note's `planner.log` frontmatter
                   has a `name` or a `desc` key (Day Planner itself writes only start and end), the name
                   replaces the note's name and the description is added.

The patch is anchored on the components' markup and on the few minified names around it in the 0.35.1
build; when an anchor is missing (a Day Planner update changed the components) it changes nothing and says
which anchor. Idempotent (marker /*dp-hover*/). A Day Planner update overwrites main.js: run this again,
then reload the plugin. The untouched file is kept outside the vault, in
~/.local/share/day-planner-hover/main.<version>.js (under $XDG_DATA_HOME when that is set).

    day-planner-hover.py <vault>...            # patch (or report that it is already patched)
    day-planner-hover.py --check <vault>...    # exit 1 if a vault is not patched
    day-planner-hover.py --restore <vault>...  # put the originals back

Vaults can also be listed in OBSIDIAN_VAULTS, separated like PATH.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

DATA = Path(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"))
KEEP = DATA / "day-planner-hover"
MARK = "/*dp-hover*/"

HELPER = MARK + r"""var __dpTip={
hm(m){return m&&m.format?m.format("HH:mm"):""},
end(b){return b.startTime&&b.startTime.clone?b.startTime.clone().add(b.durationMinutes||0,"minutes"):null},
text(s){return String(s||"").replace(/<br\s*\/?>/gi,"\n").replace(/<\/(p|div|li)>/gi,"\n").replace(/<[^>]+>/g,"").replace(/&nbsp;/g," ").replace(/&amp;/g,"&").replace(/&lt;/g,"<").replace(/&gt;/g,">").replace(/&quot;/g,'"').replace(/&#39;/g,"'").replace(/\n{3,}/g,"\n\n").trim()},
remote(b){const d=this.text(b.description);return[b.summary,b.isAllDayEvent?"all day":this.hm(b.startTime)+"–"+this.hm(this.end(b)),b.location?"📍 "+b.location:"",d?"\n"+d:""].filter(Boolean).join("\n")},
log(el,b){let n=b.text,d="";try{const fm=window.app.metadataCache.getCache(b.path)?.frontmatter,hit=(fm?.planner?.log||[]).find(x=>x&&x.start&&window.moment(String(x.start),"YYYY-MM-DD HH:mm:ss").isSame(b.startTime,"minute"));if(hit){n=hit.name||n;d=hit.desc||""}}catch(e){}
const t=[n,this.hm(b.startTime)+"–"+this.hm(this.end(b))+(b.isRunning?" (running)":""),d?"\n"+d:""].filter(Boolean).join("\n");el.title=t;setTimeout(()=>{el.parentElement&&(el.parentElement.title=t)},0)}};
"""


def patch(src: str) -> tuple[str | None, str]:
    """(patched source, '') or (None, why)."""
    edits = []  # (position, old, new), applied from the end
    # calendar block: <div class="remote-time-block-content …"> is the root; give it the tooltip next to the summary
    m = re.search(r"var (\w+)=\w+\('<div class=\"remote-time-block-content", src)
    if not m:
        return None, "calendar block template not found"
    fn = src[m.start(): m.start() + 3000]
    root = re.search(rf"var (\w+)={m[1]}\(\)", fn)
    summ = re.search(r"ze\((\w+),t\.timeBlock\.summary\)", fn)
    if not root or not summ:
        return None, "calendar block component changed"
    edits.append((m.start() + summ.start(), summ[0], f"{summ[0]},{root[1]}.title=__dpTip.remote(t.timeBlock)"))
    edits.append((m.start(), "", HELPER))
    # clock/log block: <div class="file-name …"> holds the note's name; tooltip on it and on the layout around it
    m2 = re.search(r"var (\w+)=\w+\('<div class=\"file-name", src)
    if not m2:
        return None, "log block template not found"
    fnl = src[m2.start(): m2.start() + 600]
    hit = re.search(rf"var (\w+)={m2[1]}\(\),(\w+)=\w+\(\1\);B0\(\(\)=>ze\(\2,t\.timeBlock\.text\)\)", fnl)
    if not hit:
        return None, "log block component changed"
    old = f"B0(()=>ze({hit[2]},t.timeBlock.text))"
    edits.append((m2.start() + hit.start() + hit[0].index(old), old, f"B0(()=>{{ze({hit[2]},t.timeBlock.text),__dpTip.log({hit[1]},t.timeBlock)}})"))
    out = src
    for pos, old, new in sorted(edits, key=lambda e: (e[0], len(e[1])), reverse=True):
        assert out[pos: pos + len(old)] == old
        out = out[:pos] + new + out[pos + len(old):]
    return out, ""


def vaults(args: list[str]) -> list[Path]:
    paths = args or [p for p in os.environ.get("OBSIDIAN_VAULTS", "").split(os.pathsep) if p]
    return [Path(os.path.expanduser(p)) for p in paths]


def main() -> int:
    args = sys.argv[1:]
    if "-h" in args or "--help" in args:
        print(__doc__)
        return 0
    modes = [a for a in args if a.startswith("--")]
    if any(m not in ("--check", "--restore") for m in modes) or len(modes) > 1:
        print("usage: day-planner-hover.py [--check | --restore] <vault>...", file=sys.stderr)
        return 2
    mode = modes[0] if modes else ""
    targets = vaults([a for a in args if not a.startswith("--")])
    if not targets:
        print("usage: day-planner-hover.py [--check | --restore] <vault>...   (or set OBSIDIAN_VAULTS)", file=sys.stderr)
        return 2
    rc = 0
    for vault in targets:
        plugin = vault / ".obsidian" / "plugins" / "obsidian-day-planner"
        js, manifest = plugin / "main.js", plugin / "manifest.json"
        if not js.exists():
            print(f"{vault.name}: Day Planner is not installed; skipped")
            continue
        version = json.loads(manifest.read_text())["version"]
        src = js.read_text(encoding="utf-8")
        orig = KEEP / f"main.{version}.js"
        if mode == "--check":
            ok = MARK in src
            print(f"{vault.name}: Day Planner {version} {'patched' if ok else 'NOT patched'}")
            rc |= 0 if ok else 1
            continue
        if mode == "--restore":
            if MARK not in src:
                print(f"{vault.name}: not patched; nothing to restore")
            elif orig.exists():
                shutil.copyfile(orig, js)
                print(f"{vault.name}: restored Day Planner {version} from {orig}")
            else:
                print(f"{vault.name}: no saved original for {version} in {KEEP}")
                rc = 1
            continue
        if MARK in src:
            print(f"{vault.name}: Day Planner {version} already patched")
            continue
        out, why = patch(src)
        if out is None:
            print(f"{vault.name}: Day Planner {version} not patched: {why}; nothing changed")
            rc = 1
            continue
        KEEP.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(js, orig)
        tmp = js.with_name("main.js.tmp")
        tmp.write_text(out, encoding="utf-8")
        tmp.replace(js)
        print(f"{vault.name}: Day Planner {version} patched (original in {orig})")
    return rc


if __name__ == "__main__":
    sys.exit(main())
