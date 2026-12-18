import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Keep QSettings (theme, recent, prefs) out of the real user config.
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="bv-test-cfg-")


import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def _brace_style(request):
    """Product default is Allman; the older codegen tests assert attached (LLVM) braces, so pin those.
    Tests in test_allman.py (and any test marked `allman`) run with the product default."""
    from app.codegen import dialects
    wants_default = request.module.__name__.endswith("test_allman") or request.node.get_closest_marker("allman")
    dialects.set_brace_style("allman" if wants_default else "attached")
    yield
    dialects.set_brace_style("allman")


def pytest_configure(config):
    config.addinivalue_line("markers", "allman: run with the default Allman brace style")


@pytest.fixture(autouse=True)
def _isolated_settings(tmp_path):
    """Fresh QSettings location per test: saved dialect/style/layout must never leak between tests."""
    from PySide6.QtCore import QSettings
    for fmt in (QSettings.NativeFormat, QSettings.IniFormat):
        QSettings.setPath(fmt, QSettings.UserScope, str(tmp_path))
    yield
