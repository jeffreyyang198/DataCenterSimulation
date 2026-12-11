"""Compatibility imports for the electricity research notebooks."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.model.electricity.multivariate_models import *

if __name__ == "__main__":
    print(run()[0].round(3).to_string(index=False))
