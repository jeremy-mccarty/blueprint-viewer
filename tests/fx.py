"""Shared fixtures (tester-owned). Import into test modules: from fx import *"""
from pathlib import Path
import pytest

FIX = Path(__file__).parent / "fixtures"


@pytest.fixture
def bp_text():
    return (FIX / "sample_bp.txt").read_text()


@pytest.fixture
def mat_text():
    return (FIX / "sample_mat.txt").read_text()
