import os
import pathlib
import sys
import tempfile

os.environ["BRIDGE_API_KEY"] = "test-key-0123456789abcdef"
os.environ.setdefault("DATA_DIR", tempfile.mkdtemp(prefix="bridge-test-"))
os.environ.pop("PUBLIC_BASE_URL", None)

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
