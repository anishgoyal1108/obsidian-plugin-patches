# obsidian-plugin-patches

A way to keep small local fixes to Obsidian community plugins alive across plugin updates, including on an iPad.

I use a few community plugins that each had one thing I needed changed: a bug that only shows on iOS, or a detail the plugin parses and never displays. Editing the plugin's `main.js` by hand works until the next update replaces the file, and on the iPad there is no shell to edit anything with. Forking and rebuilding each plugin for a ten-line change, then installing my build on every device, was more than the changes deserved.

So each fix here is a small patcher for the plugin's built `main.js`:

- It finds its place by text that survives a rebuild (an error message, a piece of markup), not by line number. Every anchor has to match exactly once. If one does not, the plugin has changed, nothing is written, and the tool names the anchor that failed.
- It leaves a marker comment in the file, so running it twice changes nothing and `--check` can tell whether a vault is patched (exit status 1 if not).
- Before it writes, it saves the untouched `main.js` outside the vault, under `~/.local/share/` (or `$XDG_DATA_HOME`), named by plugin version. `--restore` puts it back.
- After a plugin update, run it again. Either it applies cleanly to the new version or it tells you it no longer fits.

For devices without a shell there is `install.js`, which applies the same patch from inside Obsidian.

Each patch is tied to the plugin versions named below. These are stopgaps: when upstream fixes the problem, restore the original and drop the patch.

<!-- screenshot: Day Planner's timeline in Obsidian with the mouse over a calendar event, showing the tooltip with its time, location and description -->

## The patches

### ZotFlow 1.7.x: `zotflow-linked-mobile.py`

Linked attachments open in the ZotFlow reader on iOS and Android (ZotFlow resolves them as OS paths, which only works on desktop, so the reader stayed empty); a vault with no stored Zotero API key adopts the key ZotFlow has already verified on that device; and a reader that cannot open says why, with a button, where it used to show a blank tab.

The file is looked up inside the vault, so this helps when your linked PDFs live in the vault. The edits are in `zotflow-linked-mobile.json`; the long comment at the top of the `.py` file explains each one.

Upstream: [zotflow#141](https://github.com/duanxianpi/zotflow/issues/141), [#142](https://github.com/duanxianpi/zotflow/issues/142), [#143](https://github.com/duanxianpi/zotflow/issues/143)

### Day Planner 0.35.x: `day-planner-hover.py`

Hovering a calendar event on the timeline shows its time, location and description (Day Planner reads the location and description from the calendar and only draws the title). Clock entries get a tooltip with their time as well.

Upstream: [obsidian-day-planner#692](https://github.com/ivan-lednev/obsidian-day-planner/issues/692#issuecomment-7474416278)

## What you need

- Python 3.8 or newer on the computer where the vault lives. Nothing to install.
- Node, optionally: when it is on the `PATH`, the ZotFlow patcher checks the patched file's syntax before it replaces anything.
- For the on-device installer: the Templater plugin.

## Running it

```sh
./zotflow-linked-mobile.py ~/path/to/Vault            # patch, or say it is already patched
./zotflow-linked-mobile.py --check ~/path/to/Vault    # exit 1 if not patched
./zotflow-linked-mobile.py --restore ~/path/to/Vault  # put the original back
```

`day-planner-hover.py` takes the same arguments. Both accept several vaults, and read `OBSIDIAN_VAULTS` (separated like `PATH`) when none is given. A vault where the plugin is not installed is skipped.

Afterwards reload the plugin (turn it off and on in Community plugins) or restart Obsidian.

## On an iPad

If your sync carries installed plugins between devices, the patched `main.js` arrives with it and the iPad only needs Obsidian restarted. If each device keeps its own copy of the plugin, patch it there:

1. Put `install.js`, `zotflow-linked-mobile.json` and `Install plugin patches.md` in one folder of the vault and let it sync. `.js` and `.json` files are not synced by Obsidian Sync unless "all other types" is on.
2. Set `DIR` on the second line of `Install plugin patches.md` to that folder's path in the vault.
3. On the iPad, insert `Install plugin patches` with Templater's insert-template command. It inserts nothing; it runs the installer and shows a notice saying what was installed, or that the patch does not fit this version of the plugin.
4. Restart Obsidian.

The installer understands patches written as a JSON spec, which today is the ZotFlow one. It does nothing on a desktop, and it does not save an original: on the device, undo it by reinstalling the plugin. The Day Planner patch works out its edits from the component it finds, so it exists only as the Python tool.

## Writing another one

`zotflow-linked-mobile.json` is the format `install.js` reads:

- `plugin`: the plugin's folder name under `.obsidian/plugins`.
- `marker`: a comment that is present once the patch is in. Bump the number in it when the patch changes; the old helper is then replaced on the next run.
- `helper`: code put at the top of `main.js` (after the banner comment, if there is one), on one line that starts with the marker. `helperPattern` matches any version of that line.
- `edits`: for each, `find` is a regular expression that must match exactly once, `replace` its replacement (`$1`, `$2` for groups), and `done` a piece of text that is there once the edit has been made. Keep each edit to a call into the helper, so the anchors stay short. The expressions have to mean the same in Python and in JavaScript.

## Licence

MIT
