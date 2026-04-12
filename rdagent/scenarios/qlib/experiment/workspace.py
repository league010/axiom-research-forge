import re
from pathlib import Path
from typing import Any

import pandas as pd

from rdagent.components.coder.model_coder.conf import MODEL_COSTEER_SETTINGS
from rdagent.core.experiment import FBWorkspace
from rdagent.log import rdagent_logger as logger
from rdagent.utils.env import QlibCondaConf, QlibCondaEnv, QlibLocalConf, QlibLocalEnv, QTDockerEnv


class QlibFBWorkspace(FBWorkspace):
    def __init__(self, template_folder_path: Path, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.inject_code_from_folder(template_folder_path)

    def _build_qlib_env(self):
        if MODEL_COSTEER_SETTINGS.env_type == "docker":
            qtde = QTDockerEnv()
            qtde.prepare()
            return qtde
        if MODEL_COSTEER_SETTINGS.env_type == "local":
            qtde = QlibLocalEnv(conf=QlibLocalConf())
            qtde.prepare()
            return qtde
        if MODEL_COSTEER_SETTINGS.env_type == "conda":
            qtde = QlibCondaEnv(conf=QlibCondaConf())
            qtde.prepare()
            if getattr(qtde.conf, "bin_path", ""):
                return qtde

            logger.warning(
                "Qlib conda environment is unavailable or conda is not on PATH; "
                "falling back to the local Qlib virtualenv."
            )
            fallback_env = QlibLocalEnv(conf=QlibLocalConf())
            fallback_env.prepare()
            return fallback_env

        logger.error(f"Unknown env_type: {MODEL_COSTEER_SETTINGS.env_type}")
        return None

    def execute(self, qlib_config_name: str = "conf.yaml", run_env: dict = {}, *args, **kwargs) -> str:
        qtde = self._build_qlib_env()
        if qtde is None:
            return None, "Unknown environment type"

        # Run the Qlib backtest
        qlib_entry = (
            f"python run_qlib.py {qlib_config_name}"
            if (self.workspace_path / "run_qlib.py").exists()
            else f"qrun {qlib_config_name}"
        )

        execute_qlib_log = qtde.check_output(
            local_path=str(self.workspace_path),
            entry=qlib_entry,
            env=run_env,
        )
        logger.log_object(execute_qlib_log, tag="Qlib_execute_log")

        execute_log = qtde.check_output(
            local_path=str(self.workspace_path),
            entry="python read_exp_res.py",
            env=run_env,
        )

        quantitative_backtesting_chart_path = self.workspace_path / "ret.pkl"
        if quantitative_backtesting_chart_path.exists():
            ret_df = pd.read_pickle(quantitative_backtesting_chart_path)
            logger.log_object(ret_df, tag="Quantitative Backtesting Chart")
        else:
            logger.error("No result file found.")
            return None, execute_qlib_log

        qlib_res_path = self.workspace_path / "qlib_res.csv"
        if qlib_res_path.exists():
            # Here, we ensure that the qlib experiment has run successfully before extracting information from execute_qlib_log using regex; otherwise, we keep the original experiment stdout.
            pattern = r"(Epoch\d+: train -[0-9\.]+, valid -[0-9\.]+|best score: -[0-9\.]+ @ \d+ epoch)"
            matches = re.findall(pattern, execute_qlib_log)
            execute_qlib_log = "\n".join(matches)
            return pd.read_csv(qlib_res_path, index_col=0).iloc[:, 0], execute_qlib_log
        else:
            logger.error(f"File {qlib_res_path} does not exist.")
            return None, execute_qlib_log
