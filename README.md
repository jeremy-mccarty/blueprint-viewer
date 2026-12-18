# Blueprint Viewer

Visualize Unreal Engine Blueprints and Material nodes as interactive graphs. Desktop app for Linux, Windows and macOS.

[![Python](https://img.shields.io/badge/python-3.8%2B-blue)](https://www.python.org/) [![Latest Release](https://img.shields.io/github/v/release/jeremy-mccarty/blueprint-viewer?logo=github&label=Release&color=blue)](https://github.com/jeremy-mccarty/blueprint-viewer/releases/latest) [![Build](https://github.com/jeremy-mccarty/blueprint-viewer/actions/workflows/build.yml/badge.svg)](https://github.com/jeremy-mccarty/blueprint-viewer/actions/workflows/build.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Blueprint Viewer screenshot](assets/blueprint_viewer_example.png)

## Download

Grab the latest build for your OS from the [Releases page](https://github.com/jeremy-mccarty/blueprint-viewer/releases/latest): Linux, Windows or macOS. No Python needed.

## Features

- Paste Unreal Engine Blueprint or Material text exports and see them as a node graph.
- Nodes, pins and wires, with pins colored by type (exec or data).
- Material nodes colored by type, with simplified names.
- Nodes resize to fit their pins, and you can drag them around.
- Zoom with the mouse wheel, pan by dragging.
- Export the graph as a PNG with custom background and wire colors.
- Shortcuts: Ctrl+A select all, Ctrl+Z / Ctrl+Y undo and redo.
- Dark UI built with Tkinter and sv_ttk.

## Usage

1. Paste your Blueprint text into the text area.
2. Click **Render**.
3. Zoom with the mouse wheel and pan by dragging.
4. Click **Clear** to reset the text and canvas.

## Run from source

Requires Python 3.8+.

```bash
git clone https://github.com/jeremy-mccarty/blueprint-viewer.git
cd blueprint-viewer
python -m venv venv
source venv/bin/activate        # Windows (PowerShell): .\venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app/main.py
```

## Build

Make a standalone executable with PyInstaller. The result lands in `dist/`.

```bash
pyinstaller --noconfirm --onefile --windowed --name BlueprintViewer app/main.py
```

Pushing a version tag such as `v1.0.0` makes GitHub Actions build Windows, macOS and Linux executables and attach them to a new release.

## A note

Built with help from Claude (Anthropic).

## License

MIT. See [LICENSE](LICENSE).
