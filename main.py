"""Start Kerstro Automatos 2.0 or execute a scheduled Kerstro prompt."""

import argparse
import base64
from pathlib import Path

from kerstro.runtime import Runtime, run

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt-b64", default="")
    arguments = parser.parse_args()
    if arguments.prompt_b64:
        prompt = base64.b64decode(arguments.prompt_b64).decode("utf-8")
        Runtime(enable_voice=False).run_once(prompt)
    else:
        setup_marker = Path(__file__).resolve().parent / ".kerstro-setup-complete"
        if not setup_marker.exists():
            from frontend.setup_window import run_setup

            if not run_setup(setup_marker.parent):
                raise SystemExit(0)
        run()
