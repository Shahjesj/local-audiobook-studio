"""Entry point: `python -m audiobook_studio` opens the GUI,
`python -m audiobook_studio --input book.txt ...` runs the CLI.
"""

import sys

from .cli import main as cli_main


def main() -> None:
    # Any CLI-looking argument -> CLI mode; otherwise launch the GUI.
    if len(sys.argv) > 1:
        raise SystemExit(cli_main())
    from .gui import launch

    launch()


if __name__ == "__main__":
    main()
