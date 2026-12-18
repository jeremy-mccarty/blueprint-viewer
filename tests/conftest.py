import os
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Keep QSettings (theme, recent, prefs) out of the real user config.
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="bv-test-cfg-")
