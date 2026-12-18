# Status

## Bugs
- [tester] parser.py material nodes: inner `Begin Object Class=/Script/Engine.MaterialExpressionX Name="..."` has Name on the SAME line as Class, but the line scan only looks for Name on following lines. Repro: tests/fixtures/sample_mat.txt node 2 (no `MaterialExpression=` line) -> class_name "MaterialGraphNode" instead of MaterialExpressionMultiply. Fallback regex `MaterialExpression="...'(name)'"` also leaves trailing `'` in display_name (node 1 -> "MaterialExpressionConstant_0'"). xfail test: tests/test_parser.py::test_material_inner_class_and_clean_name.
