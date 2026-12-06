"""Compatibility entrypoint for Kerstro's chat overlay."""

if __package__:
    from .chat_overlay import run
else:
    from chat_overlay import run


if __name__ == "__main__":
    raise SystemExit(run())
