"""Start Kerstro 2.0 or execute a scheduled Kerstro prompt."""

import argparse
import base64
import os
from pathlib import Path
import sys

from kerstro.runtime import Runtime, run


def main(argv: list[str] | None = None) -> None:
    if getattr(sys, "frozen", False):
        if sys.stdout is None:
            sys.stdout = open(os.devnull, "w", encoding="utf-8")
        if sys.stderr is None:
            sys.stderr = open(os.devnull, "w", encoding="utf-8")
    parser = argparse.ArgumentParser(description="Start Kerstro chat and voice.")
    parser.add_argument("--prompt-b64", default="")
    parser.add_argument("--desktop", action="store_true", help=argparse.SUPPRESS)
    voice = parser.add_mutually_exclusive_group()
    voice.add_argument("--voice", dest="enable_voice", action="store_true")
    voice.add_argument("--text-only", dest="enable_voice", action="store_false")
    parser.set_defaults(enable_voice=True)
    arguments = parser.parse_args(argv)
    if arguments.desktop:
        from frontend.desktop_app import run as run_desktop

        raise SystemExit(run_desktop())
    if arguments.prompt_b64:
        prompt = base64.b64decode(arguments.prompt_b64).decode("utf-8")
        Runtime(enable_voice=False).run_once(prompt)
    else:
        setup_marker = Path(__file__).resolve().parent / ".kerstro-setup-complete"
        if not setup_marker.exists():
            from frontend.setup_window import run_setup

            if not run_setup(setup_marker.parent):
                raise SystemExit(0)
        run(enable_voice=arguments.enable_voice)


if __name__ == "__main__":
    main()
