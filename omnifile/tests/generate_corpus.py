"""Generate the synthetic OmniFile test corpus.

Usage: python tests/generate_corpus.py <output_dir>
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from tests.helpers import make_corpus


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Usage: python tests/generate_corpus.py <output_dir>")
        return 2
    directory = Path(argv[1]).resolve()
    items = make_corpus(directory)
    manifest = {
        "license": "CC0-1.0",
        "synthetic": True,
        "generator": "tests/generate_corpus.py",
        "files": {
            name: str(path.relative_to(directory)) for name, path in items.items()
        },
    }
    (directory / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"Generated {len(items)} files in {directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
