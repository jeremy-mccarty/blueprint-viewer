# Testing

Two layers:

| Layer | Command | What it covers |
|---|---|---|
| Unit/widget (in-process, pytest-qt) | `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest -q -m "not e2e"` | parser, codegen, layout, widgets |
| End-to-end (real `python -m app.main` process) | `venv/bin/python -m pytest -q -m e2e` or `tools/bvctl.py plan tests/e2e/plans/*.json` | whole app, as a user drives it |

## Driving the real app (agents: start here)

The app opens a control socket only when `BV_CONTROL=<path>` is set. `tools/bvctl.py` (stdlib only) wraps it.
Default is the offscreen Qt platform: a real process, no window on the user's display. Use `--display` to see it.
Each launch gets a fresh, isolated config dir (`$TMPDIR/bvctl-<session>/config`); your real settings are never touched.

```bash
tools/bvctl.py start --session me                       # launch; prints pid, log path
tools/bvctl.py send --session me '{"cmd":"load","path":"tests/fixtures/sample_bp.txt"}'
tools/bvctl.py send --session me '{"cmd":"state"}'      # full observable state as JSON
tools/bvctl.py send --session me '{"cmd":"screenshot","path":"/tmp/x.png"}'   # then view the PNG
tools/bvctl.py stop --session me                        # ALWAYS stop what you started
```

Protocol: one JSON object per line in, one out. Reply is `{"ok": true, ...}` or `{"ok": false, "error": "..."}`.
An unknown `cmd` lists all valid ones. From Python: `with bvctl.Session("x") as s: s.send({"cmd": "state"})`.

### Commands (app/control.py)

| cmd | args | effect |
|---|---|---|
| `ping`, `state`, `nodes` | | `state`: node/wire/comment counts, selection, zoom, status bar label + transient `message`, compiler lines, details text, dialect, brace style, generated `code`, highlighted code lines, undo state. `nodes`: per-node name/title/kind/pos/size/pins |
| `load` | `text` or `path` | fill the input box and Render; returns `state` |
| `render`, `clear_input` | | Render button / Clear button |
| `select` | `names: [...]` | select exactly these nodes (`[]` clears) |
| `select_all`, `delete`, `undo`, `redo`, `format` | | menu actions on the current selection |
| `move` | `name, dx, dy` | drag-equivalent, recorded on the undo stack |
| `search` | `text` | type into the search box |
| `wheel` | `steps` (+in / -out) | real wheel events on the canvas |
| `fit`, `reset_zoom` | | |
| `set_dialect` | `value`: `cpp` `angelscript` `verse` | code panel dropdown |
| `set_style` | `value`: `allman` `attached` | brace style dropdown |
| `code_line` | `line` (0-based) | put the code cursor there; code-line -> node selection |
| `screenshot` | `path`, `target`: `window` `canvas` `code` | PNG of the widget |
| `export_png`, `export_svg` | `path` | File > Export |
| `quit` | | |

Not exposed (needs a human or a real display): clipboard auto-detect prompt, drag-and-drop of files, mouse hover tooltips,
rubber-band selection, panel dock layout. Those stay covered by the in-process tests in `tests/`.

## Plans

A plan is a JSON file in `tests/e2e/plans/`: `{"name", "description", "steps": [...]}`. Each step is a command plus an
optional `expect` (default `{"ok": true}`) and `note`. `expect` maps a dotted path into the reply to a check:
a literal (equality) or one operator: `gte lte gt lt ne contains not_contains matches` (regex) `len`.
`$ROOT` = repo root, `$TMP` = the session dir (use for output files). Example:

```json
{"cmd": "select", "names": ["K2Node_CallFunction_0"], "expect": {"selected": ["K2Node_CallFunction_0"]}}
{"cmd": "state", "expect": {"details": {"contains": "PrintString"}, "highlighted_code_lines": [4]}}
```

Each plan runs against a fresh app launch. `bvctl.py plan FILE...` prints `ok`/`FAIL` per plan with the failing
step, path, expected and actual; exit 1 on any failure. `pytest -m e2e` runs the same files.

Current plans: render smoke, parse errors, material graph, selection <-> code sync, dialects/brace styles,
move/delete/undo/redo, format (one undo step, idempotent), search, zoom + export.

### Adding coverage
1. New behavior reachable through an existing command: add a plan file (`NN_name.json`). Run it, read the actual
   values from `state`/`nodes` first, then pin only what the feature promises.
2. New behavior needing a new verb: add a function to `app/control.py` and register it in `COMMANDS`; keep it a fixed
   verb (no eval/shell). Document it in the table above.
3. Look at a `screenshot` when the check is visual; plans cannot judge looks.
