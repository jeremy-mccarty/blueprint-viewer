# Testing and agent control

Every menu item, toolbar button and dialog action runs a command from one registry (`app/agent/registry.py`, commands in
`app/agent/commands.py`). The same commands are reachable from the headless CLI, a loopback control channel and an MCP
server, so anything clickable is scriptable. Run `python -m app.cli list` for the full table, or `list --json` for schemas.

| Layer | Command | What it covers |
|---|---|---|
| Unit/widget (in-process, pytest-qt) | `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest -q -m "not e2e"` | parser, codegen, layout, widgets, registry, UI parity |
| End-to-end (real processes) | `venv/bin/python -m pytest -q -m e2e` | JSON plans against a real app, CLI, MCP, control auth |

## Headless CLI (agents: start here)

No display needed (offscreen Qt, isolated config dir; your real settings are never touched). Output is JSON.

```bash
python -m app.cli list [--json]
python -m app.cli run tests/fixtures/sample_bp.txt --cmd graph.format --cmd code.get --out /tmp/x.png
python -m app.cli run FILE --cmd code.setDialect --params '{"value":"verse"}' --cmd code.get
python -m app.cli batch --actions actions.json --in DIR --out OUT     # actions: [{"cmd": ..., "params": {...}}]
python -m app.cli send ui.state --control-file PATH                   # talk to a running app
python -m app.cli plan tests/e2e/plans/*.json [--display]
python -m app.cli mcp [--connect] [--control-file PATH]
```

`run` loads FILE with `graph.load`, then runs each `--cmd` in order (a `--params` attaches to the preceding `--cmd`) and prints
`[{"cmd", "ok", "result"|"error"}]`. The load result itself is only printed if it fails. It stops at the first failing
command (exit 1; the error is also on stderr). `--out x.png|x.svg` exports at the end, `--out x.json` also writes the results.
`batch` loads each `*.txt` fresh (dialect cpp, style allman), runs the actions, and writes `<stem>.png` and `<stem>.json`.

## Driving the real app

```bash
python -m app.main --control [--control-file PATH]       # prints the discovery file path
python -m app.cli send graph.load --params '{"path":"tests/fixtures/sample_bp.txt"}'
python -m app.cli send ui.screenshot --params '{"path":"/tmp/x.png"}'
python -m app.cli send app.quit
```

For agents, use offscreen: `QT_QPA_PLATFORM=offscreen python -m app.main --control ...`. Stop what you start (`app.quit`).
From Python: `with Session("x") as s: s.call("ui.state")` (`from app.agent.plans import Session`).

### Control protocol

- Discovery file: JSON `{"host", "port", "token", "pid"}`, mode 0600. Default `$XDG_RUNTIME_DIR/blueprint-viewer/control.json`,
  else `<tmp>/blueprint-viewer-<uid>/control.json` (dir 0700); `--control-file` overrides. Deleted on quit.
- Transport: TCP on 127.0.0.1, random port. Newline-delimited JSON, one request line up to 16 MiB.
- Request: `{"id": any, "token": "...", "cmd": "graph.load", "params": {...}}`.
  Reply: `{"id": echoed, "ok": true, "result": {...}}` or `{"id", "ok": false, "error": {"code", "message"}}`.
- Error codes: `unauthorized` (missing/wrong token; the connection is closed), `bad_request` (malformed JSON or shape),
  `unknown_command`, `invalid_params`, `failed` (the command raised).
- Security: loopback only, token compared in constant time, discovery file 0600. Commands that take `path` read and write
  arbitrary files as the user, so treat the token as a credential. There is no other verb: everything is a registry command.

## MCP

`python -m app.cli mcp` is a stdio MCP server (JSON-RPC 2.0, newline-delimited) with one tool per command, named by the id with
`.` replaced by `_` (`graph.load` -> `graph_load`). Default: owns a headless window. `--connect`: bridges to a running app.
`ui_screenshot` without `path` returns an image block. Config: `{"command": "python", "args": ["-m", "app.cli", "mcp"]}`.

Not exposed (needs a human or a real display): clipboard auto-detect, drag-and-drop of files, hover tooltips, rubber-band
selection, dock dragging, the export file dialogs (the commands take a `path` instead). Those stay covered by in-process tests.

## Plans

A plan is a JSON file in `tests/e2e/plans/`: `{"name", "description", "steps": [...]}`. A step is
`{"cmd": id, "params": {...}, "expect": {...}, "note": ""}`. `expect` (default `{"ok": true}`) maps a dotted path into the
flattened reply to a check: a literal (equality) or one operator `gte lte gt lt ne contains not_contains matches` (regex) `len`.
The flattened reply is `{"ok": true, **result}` on success, `{"ok": false, "error": {"code", "message"}}` on failure.
`$ROOT` = repo root, `$TMP` = the session dir (use for output files).

```json
{"cmd": "node.select", "params": {"names": ["K2Node_CallFunction_0"]}, "expect": {"selected": ["K2Node_CallFunction_0"]}}
{"cmd": "node.select", "params": {"names": ["nope"]}, "expect": {"ok": false, "error.code": "invalid_params"}}
```

Each plan runs against a fresh app launch. `python -m app.cli plan FILE...` prints one JSON line per plan; exit 1 on failure.
`pytest -m e2e` runs the same files.

### Adding coverage
1. New behavior reachable through an existing command: add a plan file (`NN_name.json`). Run it, read the actual values from
   `ui.state` / `graph.nodes` first, then pin only what the feature promises.
2. New behavior needing a new command: add a `@command(...)` function in `app/agent/commands.py` (thin: call a `MainWindow`
   method). If it is a UI action, give it a `title`/`shortcut` and build the menu item with `win.cmd_action(id)`; the parity
   test in `tests/test_agent.py` fails for any menu/toolbar action that does not run a registered command.
3. Look at a `ui.screenshot` when the check is visual; plans cannot judge looks.
