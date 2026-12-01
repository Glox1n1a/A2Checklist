"""Frozen helper entry point. It does not import Qt or use system Python."""
from aion_checklist.updates.helper import main

if __name__ == '__main__':
    raise SystemExit(main())
