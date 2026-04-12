from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy import create_engine, delete, func, insert, inspect, select

from .base import infer_record_id, split_namespace_list
from .schema import build_sql_metadata


class SqlMetadataRepository:
    def __init__(
        self,
        url: str,
        *,
        explicit_namespaces: Sequence[str] | None = None,
        dual_write: bool = True,
    ) -> None:
        self.engine = create_engine(url, future=True)
        self.metadata, self.legacy_table, self.explicit_tables = build_sql_metadata(explicit_namespaces)
        self.explicit_namespaces = tuple(self.explicit_tables.keys())
        self.dual_write = dual_write
        self.metadata.create_all(self.engine)

    def ensure_schema(self) -> None:
        self.metadata.create_all(self.engine)

    def list_table_names(self) -> list[str]:
        return inspect(self.engine).get_table_names()

    def has_explicit_namespace(self, namespace: str) -> bool:
        return namespace in self.explicit_tables

    def _serialize(self, payload: dict[str, Any]) -> str:
        return json.dumps(payload, ensure_ascii=False, default=str)

    def _deserialize(self, payload: str) -> dict[str, Any]:
        return json.loads(payload)

    def _namespace_records(
        self,
        namespace: str,
        *,
        explicit: bool,
    ) -> list[dict[str, Any]]:
        if explicit and namespace not in self.explicit_tables:
            return []

        table = self.explicit_tables[namespace] if explicit else self.legacy_table
        statement = select(table.c.payload).order_by(table.c.updated_at.asc(), table.c.record_id.asc())
        if not explicit:
            statement = statement.where(table.c.namespace == namespace)

        with self.engine.begin() as connection:
            rows = connection.execute(statement).all()
        return [self._deserialize(row[0]) for row in rows]

    def _legacy_record(self, namespace: str, record_id: str) -> dict[str, Any] | None:
        statement = select(self.legacy_table.c.payload).where(
            (self.legacy_table.c.namespace == namespace) & (self.legacy_table.c.record_id == str(record_id)),
        )
        with self.engine.begin() as connection:
            row = connection.execute(statement).first()
        if row is None:
            return None
        return self._deserialize(row[0])

    def _explicit_record(self, namespace: str, record_id: str) -> dict[str, Any] | None:
        if namespace not in self.explicit_tables:
            return None
        table = self.explicit_tables[namespace]
        statement = select(table.c.payload).where(table.c.record_id == str(record_id))
        with self.engine.begin() as connection:
            row = connection.execute(statement).first()
        if row is None:
            return None
        return self._deserialize(row[0])

    def _legacy_upsert(self, namespace: str, record: dict[str, Any]) -> None:
        record_id = infer_record_id(namespace, record)
        now = str(record.get("updated_at") or record.get("created_at") or "")
        if not now:
            from rdagent.crypto.contracts import utc_now_iso

            now = utc_now_iso()

        with self.engine.begin() as connection:
            connection.execute(
                delete(self.legacy_table).where(
                    (self.legacy_table.c.namespace == namespace) & (self.legacy_table.c.record_id == record_id),
                ),
            )
            connection.execute(
                insert(self.legacy_table).values(
                    namespace=namespace,
                    record_id=record_id,
                    payload=self._serialize(record),
                    created_at=str(record.get("created_at") or now),
                    updated_at=str(record.get("updated_at") or now),
                ),
            )

    def _explicit_upsert(self, namespace: str, record: dict[str, Any]) -> None:
        if namespace not in self.explicit_tables:
            return
        table = self.explicit_tables[namespace]
        record_id = infer_record_id(namespace, record)
        now = str(record.get("updated_at") or record.get("created_at") or "")
        if not now:
            from rdagent.crypto.contracts import utc_now_iso

            now = utc_now_iso()

        with self.engine.begin() as connection:
            connection.execute(delete(table).where(table.c.record_id == record_id))
            connection.execute(
                insert(table).values(
                    record_id=record_id,
                    payload=self._serialize(record),
                    created_at=str(record.get("created_at") or now),
                    updated_at=str(record.get("updated_at") or now),
                ),
            )

    def _replace_records(self, namespace: str, records: list[dict[str, Any]]) -> None:
        if namespace in self.explicit_tables:
            with self.engine.begin() as connection:
                connection.execute(delete(self.explicit_tables[namespace]))
        with self.engine.begin() as connection:
            connection.execute(delete(self.legacy_table).where(self.legacy_table.c.namespace == namespace))
        for record in records:
            self.append_record(namespace, record)

    def _merge_records(self, namespace: str, records: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
        merged: dict[str, dict[str, Any]] = {}
        for record in records:
            merged[infer_record_id(namespace, record)] = dict(record)
        return list(merged.values())

    def load_records(self, namespace: str) -> list[dict[str, Any]]:
        explicit_records = self._namespace_records(namespace, explicit=True)
        if explicit_records:
            return explicit_records
        return self._namespace_records(namespace, explicit=False)

    def save_records(self, namespace: str, payload: list[dict[str, Any]]) -> None:
        records = self._merge_records(namespace, payload)
        if namespace in self.explicit_tables:
            with self.engine.begin() as connection:
                connection.execute(delete(self.explicit_tables[namespace]))
            if self.dual_write:
                with self.engine.begin() as connection:
                    connection.execute(delete(self.legacy_table).where(self.legacy_table.c.namespace == namespace))
            for record in records:
                self._explicit_upsert(namespace, record)
                if self.dual_write:
                    self._legacy_upsert(namespace, record)
            return

        with self.engine.begin() as connection:
            connection.execute(delete(self.legacy_table).where(self.legacy_table.c.namespace == namespace))
        for record in records:
            self._legacy_upsert(namespace, record)

    def append_record(self, namespace: str, record: dict[str, Any]) -> dict[str, Any]:
        if namespace in self.explicit_tables:
            self._explicit_upsert(namespace, record)
            if self.dual_write:
                self._legacy_upsert(namespace, record)
            return record

        self._legacy_upsert(namespace, record)
        return record

    def update_record(
        self,
        namespace: str,
        record_id_key: str,
        record_id: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        record = self.get_record(namespace, record_id_key, record_id)
        merged = {**record, **patch}
        self.append_record(namespace, merged)
        return merged

    def get_record(self, namespace: str, record_id_key: str, record_id: str) -> dict[str, Any]:
        record = self._explicit_record(namespace, record_id) if namespace in self.explicit_tables else None
        if record is None:
            record = self._legacy_record(namespace, record_id)
        if record is None:
            raise KeyError(f"{namespace}:{record_id}")
        if str(record.get(record_id_key)) != str(record_id):
            raise KeyError(f"{namespace}:{record_id}")
        return record

    def count_rows(self, namespace: str, *, explicit: bool = True) -> int:
        if explicit and namespace in self.explicit_tables:
            table = self.explicit_tables[namespace]
            statement = select(func.count()).select_from(table)
        else:
            statement = select(func.count()).select_from(self.legacy_table).where(
                self.legacy_table.c.namespace == namespace,
            )
        with self.engine.begin() as connection:
            result = connection.execute(statement).scalar_one()
        return int(result)

    def backfill_explicit_namespaces(self) -> dict[str, int]:
        summary: dict[str, int] = {}
        for namespace in self.explicit_namespaces:
            legacy_records = self._namespace_records(namespace, explicit=False)
            explicit_records = self._namespace_records(namespace, explicit=True)
            if not legacy_records and not explicit_records:
                continue
            merged: dict[str, dict[str, Any]] = {}
            for record in legacy_records:
                merged[infer_record_id(namespace, record)] = dict(record)
            for record in explicit_records:
                merged[infer_record_id(namespace, record)] = dict(record)
            merged_records = list(merged.values())
            if merged_records:
                self.save_records(namespace, merged_records)
                summary[namespace] = len(merged_records)
        return summary


def build_sql_metadata_repository(
    url: str,
    *,
    explicit_namespaces: str | Sequence[str] | None = None,
    dual_write: bool = True,
) -> SqlMetadataRepository:
    if isinstance(explicit_namespaces, str):
        explicit_namespace_values = split_namespace_list(explicit_namespaces)
    else:
        explicit_namespace_values = explicit_namespaces
    return SqlMetadataRepository(
        url,
        explicit_namespaces=explicit_namespace_values,
        dual_write=dual_write,
    )
