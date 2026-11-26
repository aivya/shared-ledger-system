"""Source entry point; uses the same application as the zipapp package."""

from shared_ledger.app import main

if __name__ == "__main__":
    raise SystemExit(main())
