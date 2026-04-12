from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from rdagent.crypto.config import CRYPTO_SETTINGS
from rdagent.crypto.service.repositories.base import infer_record_id, split_namespace_list
from rdagent.crypto.service.repositories.sql import build_sql_metadata_repository
from rdagent.crypto.utils import read_json, write_json


class MetadataStore(ABC):
    @abstractmethod
    def load_records(self, namespace: str) -> list[dict[str, Any]]:
        raise NotImplementedError

    @abstractmethod
    def save_records(self, namespace: str, payload: list[dict[str, Any]]) -> None:
        raise NotImplementedError

    @abstractmethod
    def append_record(self, namespace: str, record: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def update_record(
        self,
        namespace: str,
        record_id_key: str,
        record_id: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        raise NotImplementedError

    @abstractmethod
    def get_record(self, namespace: str, record_id_key: str, record_id: str) -> dict[str, Any]:
        raise NotImplementedError

    def append_records(self, namespace: str, records: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for record in records:
            self.append_record(namespace, record)
        return records


class FileMetadataStore(MetadataStore):
    def __init__(self, base_dir: Path | None = None) -> None:
        self.base = base_dir or CRYPTO_SETTINGS.metadata_dir
        self.base.mkdir(parents=True, exist_ok=True)

    def _path(self, namespace: str) -> Path:
        return self.base / f"{namespace}.json"

    def load_records(self, namespace: str) -> list[dict[str, Any]]:
        return read_json(self._path(namespace), [])

    def save_records(self, namespace: str, payload: list[dict[str, Any]]) -> None:
        write_json(self._path(namespace), payload)

    def append_record(self, namespace: str, record: dict[str, Any]) -> dict[str, Any]:
        records = self.load_records(namespace)
        record_id = infer_record_id(namespace, record)
        filtered = [existing for existing in records if str(infer_record_id(namespace, existing)) != record_id]
        filtered.append(record)
        self.save_records(namespace, filtered)
        return record

    def update_record(
        self,
        namespace: str,
        record_id_key: str,
        record_id: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        records = self.load_records(namespace)
        for idx, record in enumerate(records):
            if str(record.get(record_id_key)) == str(record_id):
                records[idx] = {**record, **patch}
                self.save_records(namespace, records)
                return records[idx]
        raise KeyError(f"{namespace}:{record_id}")

    def get_record(self, namespace: str, record_id_key: str, record_id: str) -> dict[str, Any]:
        for record in self.load_records(namespace):
            if str(record.get(record_id_key)) == str(record_id):
                return record
        raise KeyError(f"{namespace}:{record_id}")


class SqlMetadataStore(MetadataStore):
    def __init__(self, url: str) -> None:
        self.repository = build_sql_metadata_repository(
            url,
            explicit_namespaces=split_namespace_list(CRYPTO_SETTINGS.metadata_explicit_namespaces),
            dual_write=CRYPTO_SETTINGS.metadata_dual_write,
        )
        self.engine = self.repository.engine
        self.metadata = self.repository.metadata
        self.records = self.repository.legacy_table

    def load_records(self, namespace: str) -> list[dict[str, Any]]:
        return self.repository.load_records(namespace)

    def save_records(self, namespace: str, payload: list[dict[str, Any]]) -> None:
        self.repository.save_records(namespace, payload)

    def append_record(self, namespace: str, record: dict[str, Any]) -> dict[str, Any]:
        return self.repository.append_record(namespace, record)

    def update_record(
        self,
        namespace: str,
        record_id_key: str,
        record_id: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        return self.repository.update_record(namespace, record_id_key, record_id, patch)

    def get_record(self, namespace: str, record_id_key: str, record_id: str) -> dict[str, Any]:
        return self.repository.get_record(namespace, record_id_key, record_id)


class QueueStateStore:
    def __init__(self, url: str) -> None:
        try:
            import redis
        except ImportError as exc:  # pragma: no cover - exercised only when optional deps missing
            raise ImportError("redis-py is required for CRYPTO Redis integration.") from exc
        self.client = redis.Redis.from_url(url, decode_responses=True)

    def ping(self) -> bool:
        try:
            return bool(self.client.ping())
        except Exception:
            return False

    def enqueue_task(self, queue_name: str, task_id: str) -> bool:
        self.client.rpush(queue_name, task_id)
        return True

    def dequeue_task(self, queue_name: str, timeout: int = 1) -> str | None:
        result = self.client.blpop(queue_name, timeout=timeout)
        if result is None:
            return None
        _, task_id = result
        return str(task_id)

    def publish_worker_status(self, worker_name: str, payload: dict[str, Any], ttl_seconds: int = 30) -> None:
        self.client.setex(f"crypto:workers:{worker_name}", ttl_seconds, json.dumps(payload, ensure_ascii=False))

    def load_worker_statuses(self) -> list[dict[str, Any]]:
        keys = sorted(self.client.keys("crypto:workers:*"))
        payloads: list[dict[str, Any]] = []
        for key in keys:
            raw = self.client.get(key)
            if raw is None:
                continue
            payloads.append(json.loads(raw))
        return payloads

    def queue_length(self, queue_name: str) -> int:
        return int(self.client.llen(queue_name))


class NullStateStore:
    def ping(self) -> bool:
        return False

    def enqueue_task(self, queue_name: str, task_id: str) -> bool:
        return False

    def dequeue_task(self, queue_name: str, timeout: int = 1) -> str | None:
        return None

    def publish_worker_status(self, worker_name: str, payload: dict[str, Any], ttl_seconds: int = 30) -> None:
        return None

    def load_worker_statuses(self) -> list[dict[str, Any]]:
        return []

    def queue_length(self, queue_name: str) -> int:
        return 0


def build_metadata_store() -> MetadataStore:
    backend = CRYPTO_SETTINGS.metadata_backend.lower().strip()
    if backend == "file":
        return FileMetadataStore()
    if backend == "postgres":
        return SqlMetadataStore(CRYPTO_SETTINGS.postgres_url)
    if backend == "auto":
        try:
            return SqlMetadataStore(CRYPTO_SETTINGS.postgres_url)
        except Exception:
            return FileMetadataStore()
    raise ValueError(f"Unsupported CRYPTO_METADATA_BACKEND={CRYPTO_SETTINGS.metadata_backend!r}")


def build_state_store():
    try:
        store = QueueStateStore(CRYPTO_SETTINGS.redis_url)
    except Exception:
        return NullStateStore()
    return store if store.ping() else NullStateStore()
