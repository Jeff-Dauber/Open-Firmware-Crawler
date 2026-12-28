"""Enable `python -m tools.agent_lib --selftest` execution."""
from . import main

if __name__ == "__main__":
    raise SystemExit(main())
