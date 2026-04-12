from __future__ import annotations

from pathlib import Path
import os

import pandas as pd
import qlib
from qlib_windows_compat import patch_mlflow_recorder

patch_mlflow_recorder()

qlib.init(
    provider_uri=os.environ.get("provider_uri"),
    region=os.environ.get("region", "us"),
    kernels=1,
    joblib_backend="threading",
)

from qlib.workflow import R


def _latest_recorder():
    latest = None
    for experiment in R.list_experiments():
        for recorder_id in R.list_recorders(experiment_name=experiment):
            if recorder_id is None:
                continue
            recorder = R.get_recorder(recorder_id=recorder_id, experiment_name=experiment)
            end_time = recorder.info.get("end_time")
            if end_time is None:
                continue
            if latest is None or end_time > latest.info.get("end_time"):
                latest = recorder
    return latest


recorder = _latest_recorder()
if recorder is None:
    raise RuntimeError("No completed Qlib recorder was found.")

metrics = pd.Series(recorder.list_metrics())
output_path = Path(__file__).resolve().parent / "qlib_res.csv"
metrics.to_csv(output_path)

portfolio_artifacts = recorder.list_artifacts("portfolio_analysis")
report_name = next(
    (name.split("/")[-1] for name in portfolio_artifacts if "report_normal_" in name and name.endswith(".pkl")),
    None,
)
if report_name is None:
    raise RuntimeError("No portfolio_analysis/report_normal_*.pkl artifact was found.")

report_df = recorder.load_object(f"portfolio_analysis/{report_name}")
report_df.to_pickle("ret.pkl")
