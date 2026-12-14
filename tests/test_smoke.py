"""Smoke test: proves pytest runs and the `counter` package is importable."""

from pathlib import Path

import counter


def test_counter_package_is_imported_from_src() -> None:
    # The editable install must point at our source folder, not at a copy.
    package_dir = Path(counter.__file__).resolve().parent
    assert package_dir.name == "counter"
    assert package_dir.parent.name == "src"
