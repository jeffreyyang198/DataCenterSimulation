"""Compatibility entry point for water scarcity regression."""

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.model.water.wsf_regression import (
    run_wsf_regression,
    main,
)

if __name__ == "__main__":
    main()
