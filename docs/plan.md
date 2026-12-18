# Blueprint Viewer → PySide6: Plan

Budget: hard stop 12:48 PST 2026-12-18. Env: `venv/bin/python` (3.12, PySide6 6.12.1, pytest 9.2, pytest-qt 4.5, Pillow 13 already installed). Run Qt/tests with `QT_QPA_PLATFORM=offscreen`. No network/LLM calls, no new deps beyond PySide6, pytest, pytest-qt, Pillow. Commit after every task (tests green).

## 0. Findings from reading current code (act on these)
- `parser.py`: `parse_blueprint_text(text) -> BlueprintGraph` is pure Python. **Bug/noise:** calls `debug_material_node_extraction(...)`, which `print`s the whole block per material node. Remove that call (T0).
- `graph.py`: `Node(name, display_name, class_name, x, y, pins, width)`, `Pin(pin_id, name, direction "EGPD_Input"/"EGPD_Output", category, default_value, hidden, pending_links)`. `pending_links` entries are raw `"<NodeName> <PinId>"` strings (UE `LinkedTo=(Node PinId,...)`). Both ends list each other, so naive iteration draws each wire twice. Old resolver is O(n²·pins) and matches by `pin_id` alone (ambiguous). New `links.py` fixes this.
- Old renderer: fixed 120px node width, all pins in one column (inputs and outputs stacked). New one lays inputs left / outputs right in shared rows (Unreal style).
- `app/blueprint/clipboard.py` uses `pyperclip`, which is not in requirements. Delete it and use `QGuiApplication.clipboard()`.
- `build.py` has copy-paste bug: `APP_NAME = "CSVtoJSON"`. CI has no tests and no `--windowed`. `requirements.txt` has `sv_ttk`, `pyinstaller`, `Pillow`.
- Node classes seen: `K2Node_Event`, `K2Node_CustomEvent`, `K2Node_CallFunction`, `K2Node_VariableGet/Set`, `K2Node_MacroInstance`, `K2Node_IfThenElse`, `K2Node_ExecutionSequence`, `K2Node_PromotableOperator`, `K2Node_SwitchName`, `MaterialExpression*` (class_name set to the expression class for material nodes).
- Wire categories in old `style.WIRE_COLORS`: exec/bool/int/float/real/string/object/struct/default. Extend with name/vector/byte/text/delegate.

## 1. Architecture

```
app/
  main.py                 # QApplication, load theme, show MainWindow
  theme.py                # Theme dataclass, registry, ThemeBus, QSS builder
  themes/*.json           # one file per theme (tokens only) — designer drop-in
  blueprint/
    graph.py parser.py    # KEEP (parser: remove debug print only)
    links.py              # NEW pure: resolve_links(graph) -> list[Edge]; helpers
  scene/
    layout.py             # NEW pure: node_size(node), pin_slot(node,pin)->(side,row)
    scene.py              # GraphScene(QGraphicsScene): load_graph(), clear, bounds, to_png
    view.py               # GraphView(QGraphicsView): wheel zoom, MMB/space/empty-drag pan, fit()
    node_item.py          # NodeItem(QGraphicsObject)
    pin_item.py           # PinItem(QGraphicsItem), child of NodeItem
    wire_item.py          # WireItem(QGraphicsPathItem)
    minimap.py            # COULD
  codegen/
    walker.py             # pure: graph -> statements/expressions (dialect-agnostic)
    dialects.py           # Cpp, AngelScript, Verse dialect tables
  ui/
    main_window.py        # QMainWindow: input dock, central view, code dock, toolbar/menus
    code_panel.py         # QDockWidget: dialect combo, QPlainTextEdit (read-only), Copy button
  services/
    recent.py             # QSettings-backed recent snippets (COULD)
tests/
  data/sample_bp.txt      # hand-made fixture (see T0)
  test_parser.py test_links.py test_scene.py test_codegen.py test_ui.py test_theme.py
```

**Delete (T1):** `app/rendering/`, `app/widgets/`, `app/views/`, `app/config/`, `app/ui/layout.py`, `app/blueprint/clipboard.py`. Remove `sv_ttk`/tkinter imports everywhere. `app/blueprint/{graph,parser}.py` stay import-compatible: `from app.blueprint.parser import parse_blueprint_text`.

### Reuse of parser/graph
`MainWindow.render()` → `parse_blueprint_text(text)` → `GraphScene.load_graph(graph)`. Scene builds one `NodeItem` per `Node` (positioned at `node.x, node.y`; dragging updates item pos only, not model unless codegen needs it—it doesn't). Wires come from `links.resolve_links(graph)`, never from `pending_links` directly.

### links.py (pure, tested)
```python
@dataclass(frozen=True)
class Edge: src_node: Node; src_pin: Pin; dst_node: Node; dst_pin: Pin   # src=output, dst=input
def build_index(graph) -> dict[(node.name, pin.pin_id)] -> (Node, Pin)
def resolve_links(graph) -> list[Edge]   # normalizes direction (output->input), dedupes, skips unresolved
def incoming(graph, node, pin) -> Edge | None ; def outgoing(graph, node, pin) -> list[Edge]
```
Link string = `"<node.name> <pin_id>"`; split on last space, lookup `(name, pin_id)`; fallback: match `display_name`, then bare `pin_id`.

### Scene item classes
- **NodeItem(QGraphicsObject)**: flags Movable | Selectable | ItemSendsGeometryChanges. `boundingRect` from `layout.node_size`. `paint`: rounded body, header bar filled by `theme.header_for(kind)`, title text, selection outline. Builds child `PinItem`s. `itemChange(ItemPositionHasChanged)` → calls `wire.update_path()` on each attached wire. `kind` derived by `node_kind(node)` in layout.py: event / function / pure / variable / macro / flow / material / default (Class contains "Event"→event; "Variable"→variable; "Macro"→macro; "IfThenElse|ExecutionSequence|Switch"→flow; class startswith "MaterialExpression"→material; "CallFunction" with no exec pins→pure; else function/default).
- **PinItem(QGraphicsItem)**: holds `pin`, `node_item`, `wires: list`. Paints: exec → right-pointing triangle/pentagon; data → filled circle (hollow if unlinked); color `theme.pin_color(category)`. Label drawn by NodeItem or PinItem (default value shown dimmed for unlinked inputs). `scene_anchor()` returns pin center in scene coords. Hidden pins (`pin.hidden`) are skipped.
- **WireItem(QGraphicsPathItem)**: ctor `(src_pin_item, dst_pin_item)`; `update_path()` builds cubic bezier: `dx = max(40, abs(x2-x1)*0.5)`, control points `(x1+dx,y1)`, `(x2-dx,y2)`. Pen = `theme.pin_color(src category)`, width `theme.wire_width` (exec wider). `setZValue(-1)`, not selectable.
- **GraphScene.drawBackground**: fill `canvas_bg`, minor/major grid lines (step 16 / 128) from tokens.
- **GraphView**: `wheelEvent` zoom (clamp 0.1–4, anchor under mouse), `ScrollHandDrag` pan on empty-space left drag, antialiasing on, `fit()` = `fitInView(scene.itemsBoundingRect().adjusted(-40,-40,40,40), KeepAspectRatio)`.
- **PNG export**: `GraphScene.render_png(path, scale=2)`: rect = `itemsBoundingRect()+margin`; `QImage(size*scale, Format_ARGB32)`; `QPainter`; `scene.render(painter, target, source)`. SVG (COULD): same with `QSvgGenerator` (in PySide6 Essentials: `PySide6.QtSvg`).

### Theme-token system (designer drops tokens here)
`app/theme.py`:
```python
@dataclass(frozen=True)
class Theme:
    name: str
    tokens: dict[str, str|float|int]          # flat; see required keys below
    def color(self, key) -> QColor            # tokens[key]; raises KeyError in tests if missing
    def header_for(self, kind) -> QColor      # tokens["header."+kind] fallback "header.default"
    def pin_color(self, category) -> QColor   # tokens["pin."+category] fallback "pin.default"
class ThemeBus(QObject): changed = Signal(object)
def load_themes(dir=app/themes) -> dict[str, Theme]   # *.json → Theme; BASE tokens merged under each so a partial theme still works
def current() -> Theme ; def set_theme(name) ; bus: ThemeBus
def build_qss(theme) -> str      # app-wide stylesheet for window/docks/buttons/text edits
```
Items call `theme.current()` inside `paint()` (never cache colors), and `set_theme` emits `bus.changed` → `MainWindow` re-applies QSS + `scene.update()`/`view.viewport().update()`. Menu `View → Theme` is generated from `load_themes()` keys. Persist choice in `QSettings("blueprint-viewer","app")`.

**Theme JSON** (`app/themes/<id>.json`): `{"name": "...", "tokens": {...}}`. Required keys (flat, dotted):
- Window/chrome: `window.bg`, `panel.bg`, `panel.fg`, `panel.border`, `accent`, `accent.fg`, `text.dim`, `input.bg`, `input.fg`, `font.ui`, `font.mono`, `font.size`
- Canvas: `canvas.bg`, `grid.minor`, `grid.major`, `grid.step_minor` (16), `grid.step_major` (128)
- Node: `node.body`, `node.border`, `node.border_selected`, `node.text`, `node.text_dim`, `node.radius`, `node.header_h` (24), `node.row_h` (18), `node.font`, `node.font_size`, `node.shadow`
- Headers: `header.event`, `header.function`, `header.pure`, `header.variable`, `header.macro`, `header.flow`, `header.material`, `header.default`
- Pins/wires: `pin.exec`, `pin.bool`, `pin.int`, `pin.float`, `pin.real`, `pin.string`, `pin.name`, `pin.text`, `pin.object`, `pin.struct`, `pin.vector`, `pin.byte`, `pin.default`, `wire.width` (2), `wire.exec_width` (3)
Initial built-in `unreal_classic.json` = old `style.py` values (+ above keys). T2 also adds a `BASE` dict in `theme.py` as fallback. When `docs/design.md` lands, **T6** converts each of its 3 variants 1:1 into a JSON file; nothing else in code changes.

### Code generation (local, rule-based, offline)
`codegen/walker.py` is pure Python on `BlueprintGraph` + `links.py`:
1. Entry points = nodes with class_name containing `Event` (K2Node_Event / CustomEvent) and name from `display_name`. If none: entries = nodes with exec output but no exec input; if none: single `// no entry node` comment.
2. `emit_exec(node, pin)`: follow exec output pin `then` (or first exec output) via `outgoing`. Per node kind: CallFunction → `Name(args);`; VariableSet → `Var = expr;`; IfThenElse/Branch → `if (cond) {then} else {else}`; ExecutionSequence → emit `then_0`, `then_1`…; others → `// TODO unsupported: <class> <display_name>` then continue on first exec out. Guard cycles with a `visited` set and depth cap 64 (emit `// loop back to X`).
3. `expr(node, pin)`: input linked → source node expr (VariableGet → name; PromotableOperator/`+ - * / > < == !=` → `(a op b)`; CallFunction pure → `Name(args)`; impure source with data output → `Node_Pin` temp name, declared where emitted); unlinked → `default_value` literal (quoted if string/name; `0`/`false` fallback by category); `self`/hidden pins skipped. Depth cap 16.
4. Walker outputs a small IR (`list[Stmt]` with kinds `call/assign/if/seq/comment`, `Expr` tree); `dialects.py` renders it: `Cpp` (`void AMyActor::EventName() { ... }`, `;`, `FVector`-agnostic, `true/false`), `AngelScript` (`void EventName() { ... }`, `UFUNCTION(BlueprintOverride) void BeginPlay()` when name is a known override: BeginPlay, Tick, ActorBeginOverlap), `Verse` (`EventName<override>()<suspends>: void =` indentation-based, `if (cond):` / `else:`, `set X = v`). Dialect = dataclass of format strings + `render(ir)`. One walker, three thin renderers.
Public API: `generate(graph, dialect: str) -> str` with dialects `"cpp"|"angelscript"|"verse"`; deterministic output (sort entries by node y,x).

### Main window layout
Central `GraphView`. Left/top dock "Blueprint text" (`QPlainTextEdit`, monospace) with buttons Render / Paste&Render / Clear. Right dock `CodePanel` (dialect `QComboBox`, `QPlainTextEdit` read-only, `Copy` button → `QGuiApplication.clipboard().setText`). Toolbar: Render, Fit, Export PNG, Export SVG, Search box (QLineEdit). Menus: File (Open/Export/Recent/Quit), View (Fit, Theme, Docks via `dock.toggleViewAction()`).

## 2. Tasks (ordered; each ~5–10 min; end committable with `QT_QPA_PLATFORM=offscreen venv/bin/python -m pytest -q` green)

Priority: **M**=MUST, **S**=SHOULD, **C**=COULD. If behind schedule, cut from the bottom of the list upward (C first, then S), but **never skip T0–T4**. T3/T4 (pure Python codegen) are independent of T1/T2 (Qt) → if two implementors exist, run in parallel.

### T0 [M] Scaffolding, fixture, links
- Files: `requirements.txt`, `app/blueprint/parser.py` (delete the `debug_material_node_extraction` call + function), `app/blueprint/links.py`, `tests/data/sample_bp.txt`, `tests/test_parser.py`, `tests/test_links.py`, `pytest.ini` (`testpaths=tests`, `qt_api=pyside6`), `tests/conftest.py` (set `QT_QPA_PLATFORM=offscreen` via `os.environ.setdefault` at top).
- `requirements.txt` → `PySide6>=6.7`, `Pillow`; dev extras in `requirements-dev.txt`: `pytest`, `pytest-qt`, `pyinstaller==6.19.0`. Remove `sv_ttk`.
- Fixture: handcrafted UE text with ≥4 nodes: `K2Node_Event` (ReceiveBeginPlay) → `K2Node_CallFunction` (PrintString, with `InString` default "Hello") → `K2Node_IfThenElse`, plus a `K2Node_VariableGet`, with real `LinkedTo=(Node PinId,)` links on both ends. Also a 2-node Material fixture `tests/data/sample_mat.txt`.
- Accept: parse yields expected node count/display names; `resolve_links` returns each wire once, output→input, unresolved links skipped; no stdout from parser.
- Tester: assert capsys output empty on material parse; edge counts; garbage text → empty graph, no exception.

### T1 [M] Minimal PySide6 parity
- Files: `app/main.py`, `app/ui/main_window.py`, `app/scene/{scene,view,node_item,pin_item,wire_item,layout}.py`; delete tk modules listed above. Plain visuals ok (hard-coded colors from old style) – theming comes in T2.
- Behavior: paste text in input dock → Render → nodes/pins/wires shown; wheel zoom, empty-space pan, drag nodes (wires follow), Export PNG via `QFileDialog` + `scene.render`.
- Accept: `venv/bin/python -m app.main` starts (offscreen smoke: window created, no exception); `GraphScene.load_graph` creates N NodeItems and E WireItems; `render_png(tmp)` writes a PNG with size>0 that opens in Pillow.
- Tester (pytest-qt `qtbot`): `win = MainWindow(); qtbot.addWidget(win)`; set text, call `win.render()`; assert `len([i for i in scene.items() if isinstance(i, NodeItem)])`; move a NodeItem with `setPos` and assert attached `WireItem.path()` endpoint changed; `view.scale` factor after simulated `wheelEvent`; PNG via `Image.open`.
- Commit: "Port UI to PySide6 (parity)".

### T2 [M] Theme system + Unreal-style visuals
- Files: `app/theme.py`, `app/themes/unreal_classic.json`, `scene/*` (use tokens), `ui/main_window.py` (QSS apply, View→Theme menu), `tests/test_theme.py`.
- Behavior: header colors per `node_kind`, rounded body, two-column pins (inputs left, outputs right; width from `QFontMetrics`), exec triangles vs data circles with category colors, bezier wires colored by source pin category, grid background, selection highlight, unlinked-input default value text. Runtime theme switch repaints without reload.
- Accept: every required token present in `unreal_classic.json`; `set_theme()` emits `changed`; `load_themes()` tolerates partial theme JSON (merges BASE); switching theme changes `scene.backgroundBrush`/draw color (test by `scene.render` into QImage and sampling a background pixel, differs between two themes).
- Tester: pixel-sample test as above; `node_kind` table test; layout test: node with 3 in / 1 out pins height == header_h + 3*row_h + padding.
- Commit: "Unreal-style rendering and theme tokens".

### T3 [M] Codegen core (C++) — pure Python
- Files: `app/codegen/{__init__,walker,dialects}.py`, `tests/test_codegen.py`.
- Accept: on `sample_bp.txt`, `generate(graph,"cpp")` contains the event function name, `PrintString(` with `"Hello"`, an `if (` for the Branch with both bodies, valid balanced braces; unsupported node → `// TODO unsupported`; cyclic graph terminates; empty graph returns a placeholder comment string.
- Tester: golden-file test (`tests/data/sample_bp.cpp.expected`); brace balance check; cycle fixture (A→B→A via LinkedTo).
- Commit: "Add offline rule-based C++ codegen".

### T4 [M] Code panel (dock) + Copy
- Files: `app/ui/code_panel.py`, `ui/main_window.py`.
- Behavior: dockable (floatable/closable, toggle in View menu); regenerates on every Render and on dialect change; Copy button copies text and shows "Copied" for 1.5 s in the button label/status bar.
- Accept: after render, panel text equals `generate(graph, combo.currentData())`; copy puts that text in `QGuiApplication.clipboard()`.
- Tester: `qtbot` click Copy button (`qtbot.mouseClick`) then compare clipboard text.
- Commit: "Dockable code panel".

### T5 [S] AngelScript + Verse-style dialects
- Files: `codegen/dialects.py`, `tests/test_codegen.py`, `code_panel.py` (combo entries).
- Accept: same sample renders in all three; Verse uses indentation (no braces), `set X = …`, `if (…):`/`else:`; AngelScript has `void BeginPlay()` with `UFUNCTION(BlueprintOverride)` for known overrides. Output labeled "pseudocode" in a header comment.
- Tester: golden files per dialect; check no `{` in Verse output.

### T6 [S] Designer themes
- Files: `app/themes/<variant>.json` ×3 from `docs/design.md`, `tests/test_theme.py` (parametrize over all themes: all required keys resolvable, valid colors, header/pin contrast not identical to bg).
- Accept: each theme selectable at runtime from View→Theme; app restores last theme via `QSettings`. If design.md tokens don't match key names above, map them in the JSON; don't rename code keys.
- Tester: parametrized render-to-QImage per theme (non-uniform image).

### T7 [S] Clipboard auto-detect, fit-to-view, search/filter
- Files: `ui/main_window.py`, `scene/view.py`, `scene/scene.py`.
- Auto-detect: on `QGuiApplication.clipboard().dataChanged` and on window activation, if text contains `Begin Object` and `K2Node_|MaterialGraphNode` and differs from last-seen → show non-modal status-bar prompt/QAction "Render clipboard?" (do **not** auto-replace silently). `View→Auto-render clipboard` toggle (QSettings, default off).
- Fit: `F` shortcut + toolbar → `view.fit()`; auto-fit once after each Render.
- Search: toolbar `QLineEdit`; case-insensitive match on `display_name`/class/pin names; non-matching NodeItems `setOpacity(0.2)`, matching selected+highlighted; Enter centers on first match; empty clears.
- Accept/Test: set clipboard text → prompt action appears; fit changes view transform so all node rects inside viewport; search "print" dims others (`opacity` check), clearing restores 1.0.

### T8 [S] Packaging + CI
- Files: `build.py`, `.github/workflows/build.yml`, `README.md` (run/dev/test section), `.gitignore` (add `.pytest_cache/`).
- `build.py`: fix `APP_NAME = "BlueprintViewer"`; entry point `app/main.py` stays but run as module-safe (`--paths <BASE_DIR>`); add `--windowed`; add `--exclude-module` for unused Qt bits (`PySide6.QtWebEngineCore`, `PySide6.QtWebEngineWidgets`, `PySide6.QtPdf`, `PySide6.Qt3DCore`, `PySide6.QtQml`, `PySide6.QtQuick`) to cut size; `--add-data themes` (`app/themes{os.pathsep}app/themes`); resolve themes dir via `Path(__file__).parent` with `sys._MEIPASS` fallback in `theme.py`. Install deps from `requirements.txt` not ad-hoc pip. Keep onefile (AppImage flow unchanged).
- CI: add `test` job (ubuntu, py3.12): `pip install -r requirements.txt -r requirements-dev.txt`; `sudo apt-get install -y libegl1 libxkbcommon0 libdbus-1-3 libfontconfig1` (offscreen needs these); `QT_QPA_PLATFORM=offscreen pytest -q`; make `build` `needs: test`. Replace the hand-run `pyinstaller` lines with the same flags as build.py (`--windowed --add-data`; note Windows uses `;`). Linux: AppImage `Terminal=false`. Don't pin new action versions beyond what's there (v3/v4 ok).
- Accept: workflow file reviewed by eye (`build` has `needs: test`, `test` job runs pytest offscreen; no PyYAML dep, don't add one); `build.py` has `APP_NAME = "BlueprintViewer"` and `py_compile` passes. Do **not** run `build.py` (it wipes dirs and downloads linuxdeploy from the network on Linux). Optional smoke if time allows: `venv/bin/pip install pyinstaller==6.19.0` then `venv/bin/python -m PyInstaller --noconfirm --name BlueprintViewer --distpath /tmp/bv --workpath /tmp/bvw app/main.py`.

### T9 [C] SVG export + recent snippets
- Files: `services/export.py`, `services/recent.py`, `main_window.py`.
- SVG: `QSvgGenerator` + `scene.render` (File→Export SVG). Accept: output file starts with `<?xml`/contains `<svg`.
- Recent: `QSettings` list (max 10, dedupe by hash, store first 200 chars as label + full text); File→Recent submenu loads into input dock and renders. Accept: add 12 → 10 kept, newest first; reload from fresh `QSettings` (use temp `QSettings.setPath` in tests).

### T10 [C] Minimap
- `scene/minimap.py`: small `QGraphicsView` overlay (child of GraphView viewport, bottom-right, 180×120) sharing the scene, `fitInView` to scene rect, draws viewport rect, click recenters main view. Accept: constructed; click at corner changes main view center. First thing to cut.

## 3. Packaging summary
- `requirements.txt`: `PySide6>=6.7`, `Pillow` (Pillow only needed if tests/tools use it; keep per decision). `requirements-dev.txt`: `pytest`, `pytest-qt`, `pyinstaller==6.19.0`. Drop `sv_ttk`, `pyperclip` (never listed).
- `build.py`/CI details in T8. Also remove Windows/mac size worry: onefile PySide6 ≈ 80–150 MB, startup 2–5 s — acceptable; mention in README.
- README: update screenshot/stack line (PySide6), run `python -m app.main`, tests command.

## 4. Risks and cut order
1. **Time (60 min total, planning eats ~10):** realistic target is T0–T4 + T5 + T7(fit only). Cut order: T10 → T9 → T8 CI-test-job only (skip PyInstaller rework; but fix `APP_NAME` and `requirements.txt` in T0 at minimum) → T7 search/clipboard → T6 (if design.md late; ship `unreal_classic` only) → T5.
2. **Parser quirks:** real UE pastes have nested `Begin Object` for materials; the fixture is handmade so tests may not cover reality — tester should use the existing `assets/blueprint_viewer_example.png` only as visual reference; keep fixtures small. Don't refactor the parser beyond the debug print.
3. **Link ambiguity:** same `PinId` can repeat across nodes → always key by `(node.name, pin_id)`; add a test.
4. **Codegen correctness is heuristic:** label output "pseudocode, rule-based, may need edits"; unsupported nodes emit TODO comments, never crash. Wrap `generate()` in try/except in the panel and show `// codegen failed: <exc>`.
5. **Qt offscreen quirks:** no real fonts/DPI → don't assert exact pixel sizes; use relative checks. `QFileDialog` must be injectable (`MainWindow.export_png(path=None)`; dialog only when `path is None`) so tests skip dialogs.
6. **Dragging perf with many nodes:** use `ItemSendsGeometryChanges` + per-node wire lists (not scene-wide rescan); enable `QGraphicsView.setViewportUpdateMode(MinimalViewportUpdate)`; set `ItemCoordinateCache` only if lag.
7. **Theme token drift vs designer's doc:** code keys are fixed in this plan; mapping happens in JSON only (T6).
8. **PyInstaller + PySide6 size/CI time:** keep build job tag-only (already); can't verify on mac/win locally—say so in README, don't claim.
9. **Merge conflicts:** T1 deletes many files at once — do it in a single commit; later tasks only add.
