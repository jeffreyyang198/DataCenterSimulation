"""Run the integrated project validation workflow."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    checks = [
        (
            "Main repository test suite",
            ROOT,
            ["-m", "pytest", "tests", "-q"],
        ),
        (
            "Electricity regression and uncertainty tests",
            ROOT / "electricity_prediction",
            [
                "-m", "unittest",
                "test_multivariate",
                "test_watershed_context",
                "test_final_predictor",
                "-v",
            ],
        ),
        (
            "Original dashboard smoke test",
            ROOT,
            ["-m", "scripts.smoke_test_dashboard"],
        ),
        (
            "Alternative dashboard startup",
            ROOT,
            [
                "-c",
                # src/dashboard_my_copy was renamed to src/dashboard_website (PR #9).
                "from src.dashboard_website.app import create_app; "
                "app = create_app(); "
                "print('Alternative dashboard startup: PASS')",
            ],
        ),
    ]

    results = []

    for name, directory, arguments in checks:
        print("\n" + "=" * 65, flush=True)
        print(name, flush=True)
        print("=" * 65, flush=True)

        result = subprocess.run(
            [sys.executable, *arguments],
            cwd=directory,
            check=False,
        )

        results.append((name, result.returncode))

    print("\nVALIDATION SUMMARY")
    print("-" * 65)

    for name, code in results:
        status = "PASS" if code == 0 else "FAIL"
        print(f"{status:6} {name}")

    if any(code != 0 for _, code in results):
        return 1

    print("\nALL INTEGRATED VALIDATION CHECKS PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(main())
