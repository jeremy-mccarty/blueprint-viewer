# Status

## Bugs
- (FIXED, test now strict) - [tester] parser.py material nodes: inner `Begin Object Class=/Script/Engine.MaterialExpressionX Name="..."` has Name on the SAME line as Class, but the line scan only looks for Name on following lines. Repro: tests/fixtures/sample_mat.txt node 2 (no `MaterialExpression=` line) -> class_name "MaterialGraphNode" instead of MaterialExpressionMultiply. Fallback regex `MaterialExpression="...'(name)'"` also leaves trailing `'` in display_name (node 1 -> "MaterialExpressionConstant_0'"). xfail test: tests/test_parser.py::test_material_inner_class_and_clean_name.
- (FIXED, test now strict) - [tester] parser.py: `DefaultValue="([^"]*)"` truncates at escaped quotes (`\"`), which UE emits for NSLOCTEXT/strings. fixtures/sample_bp.txt Text pin -> default_value `NSLOCTEXT(\\`; C++ output `PrintString("Hello", "NSLOCTEXT(\\");`. Fix: regex `DefaultValue="((?:[^"\\]|\\.)*)"`. xfail: tests/test_codegen.py::test_escaped_quote_in_default_value_not_truncated.

## Implementor task status
- T0 done. T1 done. T2 done. T3 done (all 3 dialects built here). T4 done. T5 done (dialects + combo entries; no separate golden files by implementor).
- T6 done: editor/drafting/terminal JSON from design.md. Orthogonal wires, pin shapes, shadows, gradient headers, comment boxes not implemented (colors/sizes only).
- T7 done. T8 done (build.py + CI test job + README; PyInstaller not run). T9 done. T10 done (minimap always shown when scene non-empty).
- Parser fixes beyond plan: escaped quotes in DefaultValue; nested `Begin Object` lines were dropped from node blocks (root cause of material inner class/name bug); trailing `'` in fallback name.
