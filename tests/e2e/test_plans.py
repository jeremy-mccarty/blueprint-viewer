"""Run every JSON plan in tests/e2e/plans against a real app process (offscreen) via tools/bvctl.py."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import bvctl  # noqa: E402

PLANS = sorted((Path(__file__).parent / "plans").glob("*.json"))


@pytest.mark.e2e
@pytest.mark.parametrize("plan_file", PLANS, ids=lambda p: p.stem)
def test_plan(plan_file, tmp_path):
    import json
    plan = json.loads(plan_file.read_text())
    with bvctl.Session(f"pytest-{plan_file.stem}") as s:
        fails = bvctl.run_plan(s, plan)
    assert not fails, "\n".join(fails)
