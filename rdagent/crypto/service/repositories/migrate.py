from __future__ import annotations

import argparse
import os

from rdagent.crypto.config import CRYPTO_SETTINGS

from .sql import build_sql_metadata_repository


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Create or refresh the crypto metadata schema.")
    parser.add_argument("--url", default=os.environ.get("CRYPTO_POSTGRES_URL", CRYPTO_SETTINGS.postgres_url))
    parser.add_argument("--no-backfill", action="store_true", help="Only create tables; skip legacy backfill.")
    args = parser.parse_args(argv)

    repository = build_sql_metadata_repository(
        args.url,
        explicit_namespaces=CRYPTO_SETTINGS.metadata_explicit_namespaces,
        dual_write=CRYPTO_SETTINGS.metadata_dual_write,
    )
    repository.ensure_schema()
    if not args.no_backfill:
        repository.backfill_explicit_namespaces()
    print("crypto metadata schema is ready")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
