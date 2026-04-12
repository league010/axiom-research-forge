from __future__ import annotations

import os
import pickle
import shutil
from pathlib import Path
from uuid import uuid4

from qlib.utils.serial import Serializable
from qlib.workflow.recorder import MLflowRecorder, Recorder


_ORIGINAL_SAVE_OBJECTS = Recorder.save_objects
_ORIGINAL_LOAD_OBJECT = MLflowRecorder.load_object
_ORIGINAL_LIST_ARTIFACTS = MLflowRecorder.list_artifacts


def _artifact_root(recorder: MLflowRecorder) -> Path | None:
    try:
        artifact_uri = recorder.client.get_run(recorder.id).info.artifact_uri
    except Exception:
        artifact_uri = None

    if not artifact_uri:
        return None

    if artifact_uri.startswith("file:"):
        local_path = artifact_uri[len("file:") :]
        if local_path.startswith("///"):
            local_path = local_path[2:]
        elif local_path.startswith("//"):
            local_path = local_path[1:]
        return Path(local_path.replace("/", os.sep))

    return Path(artifact_uri)


def _safe_save_objects(self, local_path=None, artifact_path=None, **kwargs):
    if local_path is not None or not kwargs:
        return _ORIGINAL_SAVE_OBJECTS(self, local_path=local_path, artifact_path=artifact_path, **kwargs)

    temp_root = Path(os.environ.get("TMPDIR") or os.environ.get("TEMP") or Path.cwd() / "runtime_tmp")
    temp_root.mkdir(parents=True, exist_ok=True)
    temp_dir = temp_root / f"qlib_artifacts_{uuid4().hex}"
    temp_dir.mkdir(parents=True, exist_ok=True)
    try:
        for name, data in kwargs.items():
            target = temp_dir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            Serializable.general_dump(data, target)
            self.client.log_artifact(self.id, target, artifact_path)
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _safe_load_object(self, name, unpickler=pickle.Unpickler):
    try:
        return _ORIGINAL_LOAD_OBJECT(self, name, unpickler=unpickler)
    except Exception as exc:
        artifact_root = _artifact_root(self)
        if artifact_root is None:
            raise exc

        artifact_path = artifact_root / Path(name)
        if not artifact_path.exists():
            raise exc

        with artifact_path.open("rb") as f:
            return unpickler(f).load()


def _safe_list_artifacts(self, artifact_path=None):
    try:
        return _ORIGINAL_LIST_ARTIFACTS(self, artifact_path)
    except Exception:
        artifact_root = _artifact_root(self)
        if artifact_root is None:
            raise

        target = artifact_root / artifact_path if artifact_path else artifact_root
        if not target.exists():
            return []

        prefix = Path(artifact_path) if artifact_path else Path()
        return sorted((prefix / child.name).as_posix() for child in target.iterdir())


def patch_mlflow_recorder() -> None:
    Recorder.save_objects = _safe_save_objects
    MLflowRecorder.save_objects = _safe_save_objects
    Recorder.load_object = _safe_load_object
    MLflowRecorder.load_object = _safe_load_object
    Recorder.list_artifacts = _safe_list_artifacts
    MLflowRecorder.list_artifacts = _safe_list_artifacts
