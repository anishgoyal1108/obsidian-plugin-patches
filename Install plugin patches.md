<%*
const DIR = "Scripts/plugin-patches"; // the folder in this vault that holds install.js and the patch specs
if (tp.config.run_mode !== 1) {
  tR = await app.vault.adapter.read(tp.config.target_file.path);
} else {
  try {
    const code = await app.vault.adapter.read(DIR + "/install.js");
    const res = await (new Function("app", "opts", code))(app, { dir: DIR, isMobile: tp.obsidian.Platform.isMobile });
    const parts = [res.changes.length ? "installed " + res.changes.join("; ") : "everything is current"];
    if (res.notes.length) parts.push(res.notes.join(". "));
    if (res.reload) parts.push("reload Obsidian to finish");
    new tp.obsidian.Notice("Plugin patches: " + parts.join(". ") + ".", 20000);
  } catch (e) {
    new tp.obsidian.Notice("Plugin patches failed: " + (e && e.message ? e.message : e), 20000);
  }
  tR = "";
}
-%>
