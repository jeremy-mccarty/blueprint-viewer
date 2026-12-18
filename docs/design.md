# Blueprint Viewer: PySide6 design spec

Scope: look, theme tokens, window layout, interaction, gaps. No app code touched.
Current state (Tk): flat `#444` boxes, 2px `#aaa` outline, 20px header, 5 header colors, 8px dots for ALL data pins (one blue), 2px wires, no grid, no labels on wires, raw text dock eats 1/5 of the screen. Material wires reuse Blueprint colors. Pin spacing disagrees between renderer (18) and wire code (15): unify in one `pin_spacing` token.

All 3 variants use the SAME keys. `Theme = dict`. Painters read `theme[...]` only: never hardcode a color in an item class. Swap = `scene.set_theme(THEMES[name])` then `scene.invalidate()` + `view.viewport().update()`. Sizes are scene units (px at zoom 1.0). Fonts are tried in order via `QFont.setFamilies()`; last entry is always a Qt generic that exists on all OSes.

---------------------------------------------------------------------
## Variant A: "Editor" (faithful UE5 Blueprint editor)
Rationale: users compare the viewer against what they just copied from. Zero re-learning: same colors, same pin shapes, same wire glow. Medium density, soft, dark.

```python
THEME_EDITOR = {
 "name": "Editor", "dark": True,
 "canvas_bg": "#161616", "grid_style": "lines",
 "grid_minor_color": "#1D1D1D", "grid_major_color": "#242424", "grid_spacing": 16, "grid_major_every": 8,
 "node_fill": "#1E1E1ECC", "node_border": "#000000", "node_border_width": 1.0, "node_radius": 6,
 "node_shadow": {"color": "#000000B0", "blur": 14, "dx": 0, "dy": 4},
 "header_style": "gradient",            # left->right, full color -> 35% alpha
 "header_height": 24, "header_text": "#F2F2F2", "header_gradient_end_alpha": 90,
 "header_colors": {"event": "#8E1B1B", "function": "#2F5F96", "pure": "#3C7A3C", "variable": "#2E2E2E",
                   "macro": "#5E5E5E", "flow": "#6B6B6B", "cast": "#1E6C70", "struct": "#1F3F8C",
                   "material_tex": "#2A5C8A", "material_math": "#3C7A3C", "material_param": "#7A5A1E",
                   "material_const": "#5A3C7A", "material_output": "#8E1B1B", "default": "#3A3A3A"},
 "text": "#DADADA", "text_dim": "#8A8A8A",
 "font_ui": ["Roboto", "Segoe UI", "SF Pro Text", "Noto Sans", "DejaVu Sans", "sans-serif"],
 "font_mono": ["Cascadia Mono", "Menlo", "DejaVu Sans Mono", "monospace"],
 "title_pt": 10, "title_weight": 600, "pin_pt": 8.5,
 "pin_size": 12, "pin_spacing": 20, "pin_pad_top": 8, "pin_pad_bottom": 8, "node_min_width": 128, "pin_label_gap": 6,
 "exec_pin_shape": "arrow", "data_pin_shape": "circle", "pin_hollow_unlinked": True,
 "pin_colors": {"exec": "#FFFFFF", "bool": "#920000", "byte": "#006F64", "int": "#1CE0AE", "int64": "#A8E85C",
                "float": "#A0FC46", "real": "#A0FC46", "string": "#F700C8", "name": "#C07CFF", "text": "#E060A0",
                "vector": "#FBC622", "rotator": "#9DB1FB", "transform": "#FF7000", "object": "#00A8F2",
                "class": "#5800BF", "struct": "#0057C6", "interface": "#EEFFC7", "delegate": "#FF3838",
                "material": "#FFFFFF", "wildcard": "#808080", "default": "#00A8F2"},
 "wire_style": "bezier", "wire_tangent": 0.5, "wire_corner_radius": 0,
 "wire_width": 2.0, "exec_wire_width": 2.5, "wire_glow": 70, "wire_glow_width": 6.0,   # glow = same path, wider, alpha
 "select_color": "#E5A00D", "select_glow_px": 8, "hover_color": "#FFFFFF", "dim_opacity": 0.35,
 "comment": {"fill": "#6EA8FF26", "border": "#6EA8FF80", "text": "#EAF2FF", "title_height": 26},
 "chrome": {"bg": "#202020", "panel": "#2A2A2A", "border": "#0E0E0E", "text": "#D8D8D8",
            "accent": "#E5A00D", "hover": "#363636", "input_bg": "#141414", "radius": 4},
}
```
Look: charcoal grid, rounded translucent bodies with soft drop shadow, gradient header bars, type-colored pins that are FILLED when linked and HOLLOW ring when not (UE5 behavior), white exec triangles (outline when unlinked), glowing bezier wires. Comment boxes: tinted rect with title bar, drawn BEHIND nodes (z=-10). Orange selection border = UE selection.

---------------------------------------------------------------------
## Variant B: "Drafting" (paper blueprint / technical drawing)
Rationale: the app's name is literally "blueprint". Light vellum sheet, cyanotype grid, hairline ink, title-block headers. Reads like a printed engineering sheet: good for screenshots in docs, wikis, PRs, and printing. Types encoded by color AND shape/hatch so it survives grayscale printing. Low saturation, airy.

```python
THEME_DRAFTING = {
 "name": "Drafting", "dark": False,
 "canvas_bg": "#F6F2E7", "grid_style": "lines",
 "grid_minor_color": "#D5DEE6", "grid_major_color": "#B4C4D3", "grid_spacing": 20, "grid_major_every": 5,
 "node_fill": "#FFFEFA", "node_border": "#1B2A41", "node_border_width": 1.2, "node_radius": 0,
 "node_shadow": {"color": "#1B2A4126", "blur": 0, "dx": 3, "dy": 3},     # hard offset "print" shadow, no blur
 "header_style": "strip",               # flat tint strip + ink rule under it (title block)
 "header_height": 22, "header_text": "#1B2A41", "header_gradient_end_alpha": 255,
 "header_colors": {"event": "#F2C9C0", "function": "#C3D6EC", "pure": "#CFE3C8", "variable": "#E6E0CC",
                   "macro": "#DAD3E6", "flow": "#D9D9D4", "cast": "#BFE0DE", "struct": "#C0C9E8",
                   "material_tex": "#C3D6EC", "material_math": "#CFE3C8", "material_param": "#F0DDB0",
                   "material_const": "#DAD3E6", "material_output": "#F2C9C0", "default": "#E4E0D3"},
 "text": "#1B2A41", "text_dim": "#6B7A8C",
 "font_ui": ["Palatino Linotype", "Palatino", "Georgia", "DejaVu Serif", "serif"],
 "font_mono": ["Courier New", "Courier", "Liberation Mono", "DejaVu Sans Mono", "monospace"],
 "title_pt": 10, "title_weight": 700, "pin_pt": 8.5,           # pin labels use font_mono in this theme (lettering)
 "pin_size": 9, "pin_spacing": 17, "pin_pad_top": 7, "pin_pad_bottom": 7, "node_min_width": 120, "pin_label_gap": 6,
 "exec_pin_shape": "arrow", "data_pin_shape": "diamond", "pin_hollow_unlinked": True,
 "pin_colors": {"exec": "#1B2A41", "bool": "#B3261E", "byte": "#0B6B60", "int": "#0E8F7A", "int64": "#5E8A1C",
                "float": "#3F8F2A", "real": "#3F8F2A", "string": "#B0188C", "name": "#7E4BC4", "text": "#C23B76",
                "vector": "#B7860B", "rotator": "#4F5FC0", "transform": "#C25A0A", "object": "#1F6FB5",
                "class": "#5B2DA8", "struct": "#16407F", "interface": "#6B7A8C", "delegate": "#C62828",
                "material": "#1B2A41", "wildcard": "#8A8A8A", "default": "#1F6FB5"},
 "wire_style": "orthogonal", "wire_tangent": 0.5, "wire_corner_radius": 8,   # H-V-H routing, rounded elbows, mid x = midpoint
 "wire_width": 1.4, "exec_wire_width": 2.2, "wire_glow": 0, "wire_glow_width": 0.0,
 "select_color": "#C8102E", "select_glow_px": 0, "hover_color": "#C8102E", "dim_opacity": 0.45,   # selection = red pencil outline + 2px halo box
 "comment": {"fill": "#FFF3B040", "border": "#B7860B", "text": "#5A4300", "title_height": 22},    # dashed border, "revision cloud" feel
 "chrome": {"bg": "#EFEADB", "panel": "#F9F6EC", "border": "#B9B19B", "text": "#1B2A41",
            "accent": "#1F6FB5", "hover": "#E2DCC8", "input_bg": "#FFFEFA", "radius": 0},
}
```
Look: cream sheet, pale-blue graph-paper grid, square boxes with ink border, offset hard shadow, header = tinted strip with serif bold title, diamond data pins, right-angle wires with rounded elbows (easier to follow in dense graphs than crossing beziers). Exec wires heavier ink-navy. Optional: dashed wire when pin type is `real`/`float` vs solid for ints to help grayscale.

---------------------------------------------------------------------
## Variant C: "Terminal" (high-density IDE / phosphor)
Rationale: this is a reading/debugging tool; people paste 200-node graphs. Maximize nodes per screen. Everything mono, 0 radius, tiny pins, 1px lines, ~40% smaller nodes than A. Feels like a TUI / code editor, and sits naturally beside a code dock.

```python
THEME_TERMINAL = {
 "name": "Terminal", "dark": True,
 "canvas_bg": "#0A0E0B", "grid_style": "dots",
 "grid_minor_color": "#16201A", "grid_major_color": "#24352B", "grid_spacing": 12, "grid_major_every": 4,
 "node_fill": "#0F1511", "node_border": "#3A5545", "node_border_width": 1.0, "node_radius": 0,
 "node_shadow": {"color": "#00000000", "blur": 0, "dx": 0, "dy": 0},     # none; flat
 "header_style": "flat",                # solid bar, text in header color's bright twin, `[ Title ]`-style optional
 "header_height": 16, "header_text": "#0A0E0B", "header_gradient_end_alpha": 255,
 "header_colors": {"event": "#FF6B6B", "function": "#5CC8FF", "pure": "#7CE38B", "variable": "#C4C9B8",
                   "macro": "#B58CFF", "flow": "#FFD166", "cast": "#4FE0C8", "struct": "#7A8CFF",
                   "material_tex": "#5CC8FF", "material_math": "#7CE38B", "material_param": "#FFB454",
                   "material_const": "#B58CFF", "material_output": "#FF6B6B", "default": "#8FA397"},
 "text": "#B8E6B0", "text_dim": "#5F7D68",
 "font_ui": ["JetBrains Mono", "Cascadia Mono", "SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono", "monospace"],
 "font_mono": ["JetBrains Mono", "Cascadia Mono", "SF Mono", "Menlo", "Consolas", "DejaVu Sans Mono", "monospace"],
 "title_pt": 8.5, "title_weight": 700, "pin_pt": 7.5,
 "pin_size": 7, "pin_spacing": 13, "pin_pad_top": 4, "pin_pad_bottom": 4, "node_min_width": 96, "pin_label_gap": 4,
 "exec_pin_shape": "arrow", "data_pin_shape": "square", "pin_hollow_unlinked": False,   # filled always: less visual noise
 "pin_colors": {"exec": "#F2F2F2", "bool": "#FF5C5C", "byte": "#2EC4B6", "int": "#3DDBD9", "int64": "#9BE564",
                "float": "#8CFF5A", "real": "#8CFF5A", "string": "#FF6AD5", "name": "#B58CFF", "text": "#FF8FB8",
                "vector": "#FFD93D", "rotator": "#9DB4FF", "transform": "#FF9F43", "object": "#4DB8FF",
                "class": "#9B6BFF", "struct": "#3D7BFF", "interface": "#D6E5A8", "delegate": "#FF7A7A",
                "material": "#F2F2F2", "wildcard": "#7D8A80", "default": "#4DB8FF"},
 "wire_style": "orthogonal", "wire_tangent": 0.5, "wire_corner_radius": 3,
 "wire_width": 1.0, "exec_wire_width": 1.5, "wire_glow": 0, "wire_glow_width": 0.0,
 "select_color": "#FFD166", "select_glow_px": 0, "hover_color": "#FFFFFF", "dim_opacity": 0.25,   # selection = 1px inverted border + header invert
 "comment": {"fill": "#FFD16614", "border": "#FFD16680", "text": "#FFD166", "title_height": 16},
 "chrome": {"bg": "#0A0E0B", "panel": "#0F1511", "border": "#24352B", "text": "#B8E6B0",
            "accent": "#FFD166", "hover": "#16201A", "input_bg": "#070A08", "radius": 0},
}
```
Look: near-black green-tinted bg, dotted grid, mono everywhere, flat bright-colored header bars with dark text (header color = type, so the eye scans types at a glance), square pins, thin right-angle wires. Fits ~2x the nodes of A at the same zoom. LOD kicks in later (labels stay legible at 0.5x).

Why these 3 differ: A = dark/soft/gradient/bezier, B = light/serif/hairline/hard-shadow/ortho, C = dark mono/flat/tiny/ortho. Different palette family, typeface class, density (A:20px rows, B:17, C:13), and shape language (rounded/square-diamond/square-flat).

---------------------------------------------------------------------
## Main window layout
```
+------------------------------------------------------------------+
| Toolbar: [Open] [Paste] [Render*] | [Fit F] [100%] [-][+] | [Search Ctrl+F....] | Theme [v] | [Export] [Code] |
+----------------------+-------------------------------+-----------+
| Input dock (LEFT,    |   Graph view (central)        | Code dock |
| collapsible, 320px)  |   QGraphicsView               | (RIGHT,   |
| mono QPlainTextEdit  |   grid bg, minimap bottom-    | 380px,    |
| + [Render][Clear]    |   right overlay, zoom badge   | tabs:     |
| line/char count      |   top-left, search bar overlay| C++ |AS|  |
|                      |                               | Verse|Raw)|
+----------------------+-------------------------------+-----------+
| Status: 12 nodes . 14 wires . 2 warnings | sel: Branch | x 1240 y -80 | 85% |
+------------------------------------------------------------------+
```
- Input dock LEFT (not top): current top-dock steals vertical space the graph needs; graphs are wide. Auto-collapses to a 28px rail after a successful render (click/Ctrl+Shift+I to reopen); starts expanded when empty.
- *Render is automatic on paste (debounced 300 ms); button stays for manual re-parse.
- Code dock hidden by default; toggled by toolbar `Code` or Ctrl+K. Docks are `QDockWidget`s, tabbable and floatable, layout saved via `saveState()` in `QSettings`.
- Status bar: counts, parser warnings (click opens warnings list), selection name, scene coords under cursor, zoom %. Parser errors never as modal dialogs: inline red strip above input text.
- Shortcuts: Ctrl+V paste+render, F fit all, Shift+F fit selection, Ctrl+0 100%, Ctrl+F search, Ctrl+E export, Ctrl+K code dock, Ctrl+Shift+T cycle theme, Ctrl+A/Z/Y kept.

## UI chrome QSS guidance
- Base: `app.setStyle("Fusion")` + a `QPalette` built from `theme["chrome"]` (fixes native widgets QSS misses), then one QSS string from `string.Template` with `$bg $panel $border $text $accent $hover $input_bg $radius $font_ui`. Regenerate on theme switch. One `build_qss(theme)` function in `app/config/qss.py`.
- Style: `QMainWindow, QDockWidget, QToolBar, QStatusBar, QPlainTextEdit, QLineEdit, QComboBox, QToolButton, QPushButton, QScrollBar, QToolTip, QTabBar::tab, QMenu`. Never style graph items via QSS (they paint from tokens).
- Dock title: `QDockWidget::title { background:$panel; border-bottom:1px solid $border; padding:4px 8px; }`.
- Toolbar buttons: flat, `$radius` corners, hover `$hover`, checked = 2px `$accent` underline (not fill). Icons: monochrome SVG tinted by `$text` (use `QIcon` + `QPainter.CompositionMode_SourceIn`), 18px.
- Scrollbars: 10px, no arrows, handle `$border`, hover `$accent`. QToolTip: `$panel` bg, 1px `$border`.
- Input/code text edits use `font_mono`, 9.5pt, tab=4 spaces, no wrap by default (Blueprint text is huge lines: show horizontal scrollbar, wrap toggle in context menu).
- Contrast: all chrome text >= 4.5:1 on `panel`; `text_dim` used only for non-essential hints. Focus ring 2px `$accent` on every focusable widget (keyboard users).

## Interaction polish
- Hover: node border -> `hover_color`; its pins' wires restyle to full opacity + width*1.5, every unrelated node/wire fades to `dim_opacity` (150 ms `QVariantAnimation`). Hovering a wire highlights both endpoints and shows tooltip `Branch.then -> Do Once.execute (exec)`.
- Pin hover: scale 1.25x, tooltip with `PinToolTip` text, category, default value.
- Selection: click, rubber-band (`RubberBandDrag`), Ctrl/Shift multi. A = 2-stroke glow (wide low-alpha stroke under the 1.5px `select_color` stroke); B = red pencil border; C = invert header. Selecting a node also lights its connected wires. Double-click a wire's endpoint: jump to the other node.
- Zoom to cursor: `setTransformationAnchor(AnchorUnderMouse)`, factor `1.15 ** (angleDelta.y()/120)`, clamp 0.08..4.0; Ctrl+wheel = zoom, plain wheel = pan in "trackpad mode" (setting). Middle-drag or Space+drag pans; kinetic pan optional.
- Fit-to-view: `F` -> `fitInView(items_rect.adjusted(-40,-40,40,40), KeepAspectRatio)`, animated 200 ms; also auto-fit once after each new render.
- Search (Ctrl+F overlay, top-center): matches title, class name, pin name, default value; live count `3/12`, Enter/Shift+Enter cycle, centers + pulses the node (border flash x2); Esc closes. Non-matches dim like hover.
- Minimap: 180x120 overlay bottom-right, flat render of node rects in header colors + viewport rect; click/drag to navigate; toggle `M`. Hidden under 8 nodes.
- Perf: `setRenderHints(Antialiasing|TextAntialiasing)`, `DeviceCoordinateCache` on nodes, `setViewportUpdateMode(SmartViewportUpdate)`, wires as ONE `QGraphicsPathItem` each, glow only when zoom > 0.4 (LOD: < 0.4 hide pin labels, < 0.2 hide pins and use straight wires).
- Dragging a node redraws only attached wires (via `itemChange(ItemPositionHasChanged)`), grid snaps to `grid_spacing` while Shift held.
- Theme switch: 150 ms crossfade (grab pixmap overlay, fade out). Remember choice in `QSettings`. Respect OS dark/light on first run: dark -> Editor, light -> Drafting.

## Pseudocode view (Blueprint -> text)
Right-dock tabs `C++ | AngelScript | Verse | Raw`. Read-only `QPlainTextEdit`, syntax highlighted (small `QSyntaxHighlighter`), `Copy` button, banner "Pseudocode. Not compilable." Selecting a node in the graph highlights the matching line and vice versa (keep `node -> line range` map).
Algorithm: for each event node, walk `then`/`execute` exec links depth-first; pure nodes inline as expressions (memoize into locals when fan-out > 1); Branch -> `if/else`; Sequence -> ordered blocks; DoOnce/Gate -> static bool guard; ForEach/Loop -> loops; Set/Get variable -> assignment/identifier; CallFunction -> `Target.Function(args)`; unconnected input -> its default value; cycles/unsupported nodes -> `// TODO: <class>` never silently dropped.
```
// C++                                   // AngelScript                          // Verse
void AFPChar::Tick(float DeltaSeconds)   override void Tick(float DeltaSeconds)  OnTick<override>(DeltaSeconds:float):void =
{                                        {                                         if (GetVelocity().Length() > 10.0):
  if (GetVelocity().Size() > 10.f)         if (GetVelocity().Size() > 10.0)          StartCameraShake(Shake)
  {                                        {                                         else:
    StartCameraShake(Shake);                 StartCameraShake(Shake);                StopCameraShake(Shake)
  } else { StopCameraShake(Shake); }       } else { StopCameraShake(Shake); }
}                                        }
```
Ship C++ first (names map 1:1 from `K2Node_CallFunction` + `MemberParent`), AngelScript second (nearly same), Verse last (no direct Blueprint analog: label experimental).

## Empty state, drag-drop, clipboard
- Empty state (graph view, nothing loaded): theme grid + 3 ghost nodes at 25% opacity linked by a ghost wire, centered card: **"Paste Blueprint text (Ctrl+V)"**, subline "or drop a .txt file here, or Open...", buttons `[Paste from clipboard] [Open file] [Load example]`. Example = bundled sample graph (the Tick/Branch/Camera Shake one). Rendered in current theme so users see the theme change live. Parse failure state: same card with "Couldn't read any nodes" + first parser error + "Expected text starting with `Begin Object Class=`".
- Drag-drop: accept on whole window (`dragEnterEvent`: `text/plain` or `.txt .t3d .bp .md` file urls, <= 20 MB). While dragging: dashed `accent` frame over the view + "Drop to render". One file = replace; many = open each in a tab (later). Dropping plain text works too. Read as UTF-8, fall back to utf-16 (UE exports can be).
- Clipboard auto-detect: on `QClipboard.dataChanged` while the window is active AND on window activation, test cheaply (`startswith("Begin Object")` and `K2Node_|MaterialExpression|EdGraph` in first 4 KB). If match and different hash from last render: non-modal toast "Blueprint on clipboard. [Render] [Ignore]" (auto-dismiss 6 s); pref "auto-render on detect" (default off). Never poll in background, never read the clipboard when inactive, never upload anything: all parsing local, say so in About.

## Missing functionality, prioritized (top 8)
1. Core viewer parity on QGraphicsView: pan/zoom-to-cursor, node drag with wire follow, rubber-band select, fit-to-view, undo/redo. (Replaces Tk canvas; blocks everything else.)
2. Theme system: the 3 token dicts + `set_theme`, QSS builder, OS-dark default, persisted. (Cheap, high visible win; forces renderer to stop hardcoding.)
3. Empty state + drag-drop + clipboard detect + auto-render on paste. (Biggest first-use friction today: user must find the text box and press Render.)
4. Correct rendering fidelity: per-type pin colors (full `pin_colors` table), hollow/filled by link state, exec arrows, hidden/advanced pins collapsed, one shared `pin_spacing` (fixes wire/pin y-mismatch), Material vs Blueprint wire colors, comment boxes (`EdGraphNode_Comment` with `NodeWidth/NodeHeight`), reroute (knot) nodes.
5. Search + minimap + wire/pin hover tooltips + click-to-select-connected. (Navigating 100+ node graphs.)
6. Blueprint -> C++ pseudocode dock (then AngelScript, then Verse), node<->line cross-highlight.
7. Export: PNG at 1x/2x/4x with transparent-bg option, SVG (`QSvgGenerator`), copy image to clipboard, theme-aware (B is the print/docs theme). Keep existing custom bg/wire color options as overrides.
8. Robustness: parse-error panel with line numbers, status-bar warnings, recent files, large-graph LOD, window/dock state persistence, app icon, keyboard-only navigation (Tab cycles nodes, arrows move selection) + accessible names on toolbar buttons.

Later/maybe: multi-graph tabs, diff two pastes, auto-layout for graphs missing `NodePosX/Y`, wire "flow" animation along exec chain, reading `.uasset` directly (no: out of scope).
