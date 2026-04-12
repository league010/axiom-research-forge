from __future__ import annotations

import sys

from qlib.cli.run import workflow
from qlib_windows_compat import patch_mlflow_recorder


patch_mlflow_recorder()


if __name__ == "__main__":
    config_path = sys.argv[1] if len(sys.argv) > 1 else "conf.yaml"
    workflow(config_path=config_path)
