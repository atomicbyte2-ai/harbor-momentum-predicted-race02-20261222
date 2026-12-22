"""Harbor Momentum sandbox entrypoint (Python 3.13, stdlib only).

The make.fun sandbox is network-isolated and takes no secrets: this program
only copies PREDICTED.json, which sits beside this file in the repository,
into the output directory. The live paper-trading bot is bot.py and runs on
the entrant's own machine against predicted.gg.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys


def main() -> int:
    here = Path(__file__).resolve().parent
    output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    output_dir.mkdir(parents=True, exist_ok=True)
    src = here / "PREDICTED.json"
    dst = output_dir / "PREDICTED.json"
    try:
        raw = src.read_bytes()
        if len(raw) > 16_384:
            print("PREDICTED.json exceeds 16384 bytes", file=sys.stderr)
            return 1
        json.loads(raw.decode("utf-8"))  # fail loudly on a corrupt bind file
        shutil.copyfile(src, dst)
    except OSError as exc:
        print(f"PREDICTED.json could not be copied: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
