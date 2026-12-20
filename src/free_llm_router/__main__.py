"""Allow running via `python3 -m free_llm_router`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
