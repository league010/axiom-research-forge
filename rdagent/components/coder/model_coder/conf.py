import os
import shutil
from pathlib import Path
from typing import Optional

from pydantic_settings import SettingsConfigDict

from rdagent.components.coder.CoSTEER.config import CoSTEERSettings
from rdagent.utils.env import Env, QlibCondaConf, QlibCondaEnv, QlibLocalConf, QlibLocalEnv, QTDockerEnv


class ModelCoSTEERSettings(CoSTEERSettings):
    model_config = SettingsConfigDict(env_prefix="MODEL_CoSTEER_")

    env_type: str = "conda"  # or "docker" or "local"
    """Environment to run model code in coder and runner: 'conda', 'docker', or 'local' workspace venv"""


def get_model_env(
    conf_type: Optional[str] = None,
    extra_volumes: dict = {},
    running_timeout_period: int = 600,
    enable_cache: Optional[bool] = None,
) -> Env:
    conf = ModelCoSTEERSettings()

    def _conda_available() -> bool:
        conda_exe = os.environ.get("RDAGENT_CONDA_EXE", QlibCondaConf().conda_exe)
        return bool(shutil.which(conda_exe) or Path(conda_exe).exists())

    resolved_env_type = conf.env_type
    if resolved_env_type == "conda" and not _conda_available():
        resolved_env_type = "local"

    if resolved_env_type == "docker":
        env = QTDockerEnv()
    elif resolved_env_type == "conda":
        env = QlibCondaEnv(conf=QlibCondaConf())
    elif resolved_env_type == "local":
        env = QlibLocalEnv(conf=QlibLocalConf())
    else:
        raise ValueError(f"Unknown env type: {conf.env_type}")

    env.conf.extra_volumes = extra_volumes.copy()
    env.conf.running_timeout_period = running_timeout_period
    if enable_cache is not None:
        env.conf.enable_cache = enable_cache
    env.prepare()
    return env


MODEL_COSTEER_SETTINGS = ModelCoSTEERSettings()
