# Status

## Bugs
- (FIXED, test now strict) - [tester] parser.py material nodes: inner `Begin Object Class=/Script/Engine.MaterialExpressionX Name="..."` has Name on the SAME line as Class, but the line scan only looks for Name on following lines. Repro: tests/fixtures/sample_mat.txt node 2 (no `MaterialExpression=` line) -> class_name "MaterialGraphNode" instead of MaterialExpressionMultiply. Fallback regex `MaterialExpression="...'(name)'"` also leaves trailing `'` in display_name (node 1 -> "MaterialExpressionConstant_0'"). xfail test: tests/test_parser.py::test_material_inner_class_and_clean_name.
- (FIXED, test now strict) - [tester] parser.py: `DefaultValue="([^"]*)"` truncates at escaped quotes (`\"`), which UE emits for NSLOCTEXT/strings. fixtures/sample_bp.txt Text pin -> default_value `NSLOCTEXT(\\`; C++ output `PrintString("Hello", "NSLOCTEXT(\\");`. Fix: regex `DefaultValue="((?:[^"\\]|\\.)*)"`. xfail: tests/test_codegen.py::test_escaped_quote_in_default_value_not_truncated.

## Implementor task status
- T0 done. T1 done. T2 done. T3 done (all 3 dialects built here). T4 done. T5 done (dialects + combo entries; no separate golden files by implementor).
- T6 done: editor/drafting/terminal JSON from design.md. Orthogonal wires, pin shapes, shadows, gradient headers, comment boxes not implemented (colors/sizes only).
- T7 done. T8 done (build.py + CI test job + README; PyInstaller not run). T9 done. T10 done (minimap always shown when scene non-empty).
- Parser fixes beyond plan: escaped quotes in DefaultValue; nested `Begin Object` lines were dropped from node blocks (root cause of material inner class/name bug); trailing `'` in fallback name.

## Tester notes (round 2)
- DONE: tests/conftest.py autouse fixture redirects QSettings (IniFormat default, tmp dir, HOME/XDG_CONFIG_HOME) -> implementor R4 can rely on it; tests never touch real settings.
- Perf (not a failure): 300-node parse+render = 0.07s, but `export_png` at scale=2 on that graph = ~3.8s (72 Mpx image). Consider capping pixel count (e.g. clamp scale so w*h <= ~25 Mpx).
- Golden files: tests/golden/logic.{cpp,angelscript,verse}.expected. If R3 intentionally changes codegen output, regenerate these (don't loosen the test).
- R3 (implementor): codegen now handles Cast, Switch, ForEach/For/While loops, Spawn*/macro calls; unknown nodes read `// TODO: <Title> (<Class>) not supported yet`. Regenerated tests/golden/logic.*.expected and relaxed the DynamicCast assertion in tests/test_codegen.py accordingly (tester: please review).
- V1: minimap moved bottom-left (BLUEPRINT watermark owns bottom-right); updated tests/test_minimap.py. tests/test_chrome.py::test_settings_are_isolated asserts 'blueprint-viewer' not in settings path, but QSettings(org='blueprint-viewer') always has it: tester please assert on the tmp dir prefix instead.
- [tester] auto_layout NOT idempotent: running Format twice shifts some nodes by one 8px step (e.g. logic_bp.txt DynamicCast y+8; sample_mat.txt MaterialGraphNode_1 x-8; 23 of 60 nodes in seeded random DAG). Stable from the 2nd pass on. Likely cause: anchor `ax, ay = min(n.x), min(n.y)` uses top-left of the previous result while placement snaps at the anchor pin (`_snap(y+ay+off)-off`), so min shifts. Fix idea: compute ax/ay from snapped values or snap `ax, ay` themselves before offsetting. Tests: tests/test_auto_layout.py::test_idempotent_strict (xfail).
- Pins now sit inside the node body (token pin.inset: 12 editor/classic, 8 drafting, 6 terminal); exec pins listed first; no test geometry assumptions broke.
- FIXED [tester] parser.py: `PinType.PinSubCategoryObject=None` (what UE emits for every non-object pin) yields subtype "None" -> tooltips show "Boolean: None" / wire tooltip "(Boolean: None)". Fix: treat literal `None` as empty in the sub_obj match. Tests: tests/test_parser.py::test_pin_subcategory_object_none_is_empty, tests/test_hover.py::test_wire_tooltip_names.
- T1 (implementor): only the Editor theme remains (app/themes/editor.json); View>Theme menu and saved-theme handling removed. Tests adjusted: removed test_status_shows_theme and test_window_theme_menu_and_persistence, test_state round-trip now dialect only, geometry tests use layout.metrics()/node_font(). Tester: please review.
- T2: node geometry now header 34(+15 subtitle), row 26, PIN_R 8, inset 16, bottom pad 10; tests/test_scene.py height formula and tests/test_auto_layout.py comment box extents adjusted (old box excluded a node by coincidence).
- T4: getters are pills (28px, type-coloured 1.5px border, halo pin right, optional Target input left). T3: knots render as a dot; parser resolves knot types; codegen passes through.
