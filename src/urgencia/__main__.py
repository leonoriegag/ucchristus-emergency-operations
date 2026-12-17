"""Module entrypoint for `python -m urgencia`."""

import sys

from urgencia.cli import main

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
