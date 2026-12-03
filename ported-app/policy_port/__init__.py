"""Port-in adapters for the claim-chain policy boundary."""

import sys
from pathlib import Path

_FRAMEWORK = Path("/framework")
if _FRAMEWORK.is_dir() and str(_FRAMEWORK) not in sys.path:
    sys.path.insert(0, str(_FRAMEWORK))

from . import adapter

__all__ = ["adapter"]
