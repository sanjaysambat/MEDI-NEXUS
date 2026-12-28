from pathlib import Path
import sys

_API_V2_ROOT = str(Path(__file__).resolve().parent / "api_v2")
if _API_V2_ROOT not in sys.path:
    sys.path.insert(0, _API_V2_ROOT)

from app.main import app  # noqa: F401, E402
