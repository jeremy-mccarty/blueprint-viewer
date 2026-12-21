# Blueprint Viewer

Visualize Unreal Engine Blueprints and Material nodes as interactive graphs. Desktop app for Linux, Windows and macOS.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org/) [![Latest Release](https://img.shields.io/github/v/release/jeremy-mccarty/blueprint-viewer?logo=github&label=Release&color=blue)](https://github.com/jeremy-mccarty/blueprint-viewer/releases/latest) [![Build](https://github.com/jeremy-mccarty/blueprint-viewer/actions/workflows/build.yml/badge.svg)](https://github.com/jeremy-mccarty/blueprint-viewer/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Blueprint Viewer screenshot](assets/screenshot_editor.png)

## Download

Grab the latest build from the [Releases page](https://github.com/jeremy-mccarty/blueprint-viewer/releases/latest). No Python needed.

| OS | File | To run |
|---|---|---|
| Linux (x86_64) | `BlueprintViewer-linux.AppImage` | `chmod +x BlueprintViewer-linux.AppImage`, then `./BlueprintViewer-linux.AppImage` |
| Windows | `BlueprintViewer-Windows.exe` | Double-click. The build is unsigned: if SmartScreen warns, choose **More info** > **Run anyway**. |
| macOS (Apple Silicon) | `BlueprintViewer-macOS` | `chmod +x BlueprintViewer-macOS`, `xattr -d com.apple.quarantine BlueprintViewer-macOS` (the build is unsigned), then `./BlueprintViewer-macOS` |

On Linux, the AppImage needs FUSE 2 (`libfuse2`, or `libfuse2t64` on Ubuntu 24.04+). If Qt reports that the xcb platform plugin cannot load, install `libxcb-cursor0`.

## Features

- Paste Unreal Engine Blueprint or Material text exports and see them as a node graph.
- UE5-editor look (Editor theme): tabbed graph with breadcrumb, Details panel for the selected node, Compiler Results (parse warnings), status bar, comment bubbles/boxes, compact variable pills.
- Unreal-style nodes: colored headers, inputs left, outputs right, exec triangles and typed data pins, bezier wires.
- Drag nodes (wires follow), zoom with the mouse wheel, pan by dragging empty space, `F` to fit.
- **Format** button (Ctrl+Shift+F): auto-organizes nodes into straight exec rows with branches fanned out and pure nodes tucked to the left of their consumer; formats just the selection when 2+ nodes are selected; one undo step.
- Hover a pin for its type, default and connections; hover a wire to highlight it and see `Source.Pin -> Target.Pin`. Click a wire to select both end nodes, double-click a pin to select everything linked to it, `Alt`+click a node to select its whole connected chain.
- Comment boxes, node hover/selection highlights, and a minimap.
- Search nodes by name, class or pin.
- Single UE5-style dark theme ("Editor"), defined by tokens in `app/themes/editor.json` (edit it to restyle).
- Offline, rule-based code panel (C++, AngelScript, Verse-style) with Copy. Heuristic: expect edits.
  Output follows Unreal's brace style by default (Allman: `{` on its own line, 4 spaces, braces on every body, lines
  wrapped at 100 cols); a dropdown switches C++/AngelScript to compact attached braces (LLVM style). The choice is remembered.
  Entry points get real signatures (typed params from event pins), locals are typed from pin categories, single-use
  pure expressions are inlined, shared ones are computed once. Branch -> if/else, Sequence -> `// Then N` blocks,
  loops, Cast -> `if (auto* X = Cast<T>(Obj))` (unknown target type falls back to `UObject` with a TODO), Delay -> latent note (`Sleep()` in AngelScript/Verse), unsupported
  nodes -> one `// TODO: <Title> (<kind>)` line. If `clang-format` is on PATH, a "clang-format" checkbox formats the C++
  through it (`BreakBeforeBraces` follows the selected style, 4 spaces); built-in output is the fallback.
- The code panel is syntax-highlighted in Visual Studio Dark colors (keywords, types, functions, strings, numbers,
  enum members, Unreal macros) with bracket-pair coloring that follows nesting across wrapped lines; the colors are
  `syntax.*` tokens in `app/themes/editor.json`.
- Click a node to highlight the code lines it produced; click a code line to select its node.
- Window layout, code dialect and brace style are remembered (View > Reset layout restores defaults).
- Export the graph as PNG or SVG; recent snippets under File > Recent.
- Clipboard detection offers to render a freshly copied Blueprint or Material; View > Auto-render clipboard renders it without asking.
- Built with PySide6 (Qt).

## Usage

1. Paste your Blueprint text into the text area.
2. Click **Render**.
3. Zoom with the mouse wheel and pan by dragging. Press `F` to fit.
4. Click **Clear** to empty the text box (the graph stays until the next render).
5. Shortcuts: `Ctrl+Return` render, `Ctrl+V` paste and render, `Ctrl+F` search, `F` fit, `Ctrl+E` export PNG, `Ctrl+A` select all, `Delete` remove selected, `Ctrl+Z` / `Ctrl+Shift+Z` (or `Ctrl+Y`) undo/redo node moves and deletes.
6. Drag on empty canvas to rubber-band select (`Shift`/`Ctrl` adds). Pan with middle-drag, right-drag, or `Space` + drag.
7. Drop a text file (or dragged text) onto the window to load and render it.

## Run from source

Requires Python 3.10+ (CI uses 3.12).

```bash
git clone https://github.com/jeremy-mccarty/blueprint-viewer.git
cd blueprint-viewer
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main
```

## Test

```bash
pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen pytest -q
```

End-to-end plans that drive the real app (also usable by agents): see [TESTING.md](TESTING.md).

## Built for agents

Every menu item, toolbar button and dialog action runs a command from one registry, and that same registry is exposed
three more ways, so anything clickable is scriptable:

```bash
python -m app.cli list                                   # every command, with its menu title and shortcut
python -m app.cli run graph.txt --cmd graph.format --cmd code.get --out graph.png    # headless, no display
python -m app.cli batch --actions actions.json --in exports/ --out out/              # PNG + JSON per file
python -m app.main --control                             # running app + authenticated loopback JSON channel
```

MCP (one tool per command, headless by default; add `"--connect"` to drive a running app):

```json
{"command": "python", "args": ["-m", "app.cli", "mcp"]}
```

Details, the control protocol and its security notes, and the JSON test plans: [TESTING.md](TESTING.md).

## Build

Make a standalone executable with PyInstaller. `build.py` smoke-tests that the binary starts, then puts it in `release/` (an AppImage on Linux, which needs network access to fetch linuxdeploy). Onefile PySide6 builds are roughly 80-150 MB and start in a few seconds. Only the Linux flow was exercised locally; Windows and macOS builds run in CI only.

```bash
pip install -r requirements-dev.txt
python build.py   # or see .github/workflows/build.yml for the raw pyinstaller flags
```

Pushing a version tag such as `v1.0.0` makes GitHub Actions build Windows, macOS and Linux executables and attach them to a new release.

## A note

Built with help from Claude (Anthropic).

## License

MIT. See [LICENSE](LICENSE).
