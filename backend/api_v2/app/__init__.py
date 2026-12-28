"""MediNexus AI API v2 Package."""

import sys
from pathlib import Path

# Ensure api_v2 directory is present in sys.path so 'app.*' imports resolve cleanly
# whether running from backend root or via api_v2 app dir.
_api_v2_root = str(Path(__file__).resolve().parent.parent)
if _api_v2_root not in sys.path:
    sys.path.insert(0, _api_v2_root)

__version__ = "2.0.0"

