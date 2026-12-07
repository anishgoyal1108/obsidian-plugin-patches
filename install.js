// Applies the patch specs in this folder to the plugins installed on this device, from inside Obsidian. It is for
// devices with no shell (an iPad): the desktop uses the .py tools. "Install plugin patches.md" runs it as
//   new Function("app", "opts", code)(app, opts)
// opts:
//   dir        vault-relative folder that holds this file and the specs (default "Scripts/plugin-patches")
//   specs      spec file names to apply (default ["zotflow-linked-mobile.json"])
//   isMobile   whether this is a mobile device (default app.isMobile); on desktop nothing is changed
//   configDir  the vault's config folder (default app.vault.configDir); giving it applies the patches on any device
// Returns { changes, notes, reload }. A spec is { plugin, label, marker, helper, helperPattern, edits: [{ name, find,
// replace, done }] }: each `find` must match exactly once, or its `done` text must already be there; otherwise the
// plugin's main.js is left alone and the anchor is named in `notes`.
return (async () => {
  const a = app.vault.adapter;
  const DIR = opts.dir || "Scripts/plugin-patches";
  const CFG = opts.configDir || app.vault.configDir;
  const SPECS = opts.specs || ["zotflow-linked-mobile.json"];
  const changes = [];
  const notes = [];
  let reload = false;
  const mobile = typeof opts.isMobile === "boolean" ? opts.isMobile : !!app.isMobile;
  if (!opts.configDir && !mobile) return { changes, notes: ["This installer is for mobile devices; nothing was changed on this computer"], reload };

  const exists = async (p) => { try { return await a.exists(p); } catch (e) { return false; } };
  const readText = async (p) => (await exists(p)) ? await a.read(p) : null;
  const readJson = async (p) => {
    const t = await readText(p);
    if (t === null) return null;
    try { return JSON.parse(t); } catch (e) { throw new Error("Unreadable JSON: " + p); }
  };

  for (const name of SPECS) {
    const spec = await readJson(DIR + "/" + name);
    if (!spec) { notes.push("Missing " + DIR + "/" + name); continue; }
    const label = spec.label || name;
    const main = CFG + "/plugins/" + spec.plugin + "/main.js";
    if (!(await exists(main))) { notes.push(label + ": " + spec.plugin + " is not installed here; skipped"); continue; }
    const src = await a.read(main);
    if (src.includes(spec.marker)) continue;
    let out = src;
    let bad = null;
    for (const e of spec.edits) {
      const re = new RegExp(e.find, "g");
      const n = (out.match(re) || []).length;
      if (n === 0 && out.includes(e.done)) continue;
      if (n !== 1) { bad = e.name; break; }
      out = out.replace(re, e.replace);
    }
    if (bad) {
      notes.push(label + " does not fit this version of " + spec.plugin + " (" + bad + "); left as is");
      continue;
    }
    out = out.replace(new RegExp(spec.helperPattern, "g"), "");
    const end = out.startsWith("/*") ? out.indexOf("*/\n") : -1;
    const at = end < 0 ? 0 : end + 3;
    await a.write(main, out.slice(0, at) + spec.helper + out.slice(at));
    if (!(await a.read(main)).includes(spec.marker)) throw new Error("Write did not verify: " + main);
    changes.push(label);
    reload = true;
  }

  return { changes, notes, reload };
})();
