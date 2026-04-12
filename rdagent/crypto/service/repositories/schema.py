from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Column, MetaData, String, Table, Text

from .base import EXPLICIT_NAMESPACES, LEGACY_NAMESPACE


def build_sql_metadata(explicit_namespaces: Sequence[str] | None = None) -> tuple[MetaData, Table, dict[str, Table]]:
    metadata = MetaData()
    legacy_table = Table(
        LEGACY_NAMESPACE,
        metadata,
        Column("namespace", String(64), primary_key=True),
        Column("record_id", String(128), primary_key=True),
        Column("payload", Text, nullable=False),
        Column("created_at", String(64), nullable=False),
        Column("updated_at", String(64), nullable=False),
    )

    namespaces = tuple(explicit_namespaces or EXPLICIT_NAMESPACES)
    explicit_tables: dict[str, Table] = {}
    for namespace in namespaces:
        explicit_tables[namespace] = Table(
            namespace,
            metadata,
            Column("record_id", String(128), primary_key=True),
            Column("payload", Text, nullable=False),
            Column("created_at", String(64), nullable=False),
            Column("updated_at", String(64), nullable=False),
        )

    return metadata, legacy_table, explicit_tables
