"""Loomix Harness command line. Keep the original entry point compatible."""
import os
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.dont_write_bytecode = True  # A cache beside the scripts would count as a change of an installed copy.
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from loom import main

    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    sys.exit(main())
