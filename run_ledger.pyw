"""Window-only launcher when Python's .pyw association is installed."""
from shared_ledger.app import main

if __name__ == '__main__':
    raise SystemExit(main())
