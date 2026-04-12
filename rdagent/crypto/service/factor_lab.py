from __future__ import annotations

import math
from typing import Any
from uuid import uuid4

import numpy as np

from rdagent.crypto.contracts import utc_now_iso


class FactorLabService:
    def __init__(self, platform) -> None:
        self.platform = platform
        self.repo = platform.repo

    def create_proposal(self, payload: dict[str, Any]) -> dict[str, Any]:
        idea = str(payload.get("idea_text") or payload.get("symbolic_text") or "").strip()
        symbolic = str(payload.get("symbolic_text") or "").strip() or self._symbolic_from_text(idea)
        record = {
            "proposal_id": payload.get("proposal_id") or uuid4().hex,
            "title": payload.get("title") or symbolic[:80] or "factor-proposal",
            "idea_text": idea,
            "symbolic_text": symbolic,
            "expression_tree": self._expression_tree(symbolic),
            "source": payload.get("source", "manual"),
            "review_state": payload.get("review_state", "draft"),
            "shortlist_state": payload.get("shortlist_state", "candidate"),
            "quality_score": payload.get("quality_score", 0.0),
            "created_at": payload.get("created_at") or utc_now_iso(),
            "metadata": payload.get("metadata") or {},
        }
        return self.repo.append_record("factor_proposals", record)

    def list_proposals(self) -> list[dict[str, Any]]:
        rows = self.repo.load_records("factor_proposals")
        return sorted(rows, key=lambda item: item.get("created_at") or "", reverse=True)

    def orthogonalization(self, payload: dict[str, Any]) -> dict[str, Any]:
        vectors = payload.get("vectors") or []
        labels = payload.get("labels") or [f"factor_{idx+1}" for idx in range(len(vectors))]
        matrix = np.array(vectors, dtype=float)
        if matrix.ndim == 1:
            matrix = matrix.reshape(1, -1)
        if matrix.size == 0 or matrix.shape[1] == 0:
            return {"status": "insufficient_data", "labels": labels, "correlation_matrix": [], "eigenvalues": [], "explained_variance_ratio": [], "scree_points": [], "orthogonalized": []}
        corr = np.corrcoef(matrix)
        corr = np.nan_to_num(corr, nan=0.0)
        eigenvalues, eigenvectors = np.linalg.eigh(corr)
        order = np.argsort(eigenvalues)[::-1]
        eigenvalues = eigenvalues[order]
        eigenvectors = eigenvectors[:, order]
        total = float(np.sum(np.maximum(eigenvalues, 0.0))) or 1.0
        explained = [float(max(value, 0.0) / total) for value in eigenvalues]
        orthogonalized = (eigenvectors.T @ matrix).tolist()
        return {
            "status": "ok",
            "labels": labels,
            "correlation_matrix": corr.round(8).tolist(),
            "eigenvalues": [float(value) for value in eigenvalues.tolist()],
            "explained_variance_ratio": explained,
            "scree_points": [{"component": idx + 1, "eigenvalue": float(value), "explained_variance_ratio": explained[idx]} for idx, value in enumerate(eigenvalues.tolist())],
            "orthogonalized": orthogonalized,
        }

    @staticmethod
    def _symbolic_from_text(text: str) -> str:
        lowered = text.lower()
        if "funding" in lowered and "momentum" in lowered:
            return "zscore(funding_rate) * rank(ret_4 / vol_16)"
        if "reversal" in lowered:
            return "-rank(ret_4)"
        return "rank(ret_4 / vol_16)"

    @staticmethod
    def _expression_tree(symbolic: str) -> dict[str, Any]:
        operators = []
        for op in ["*", "/", "+", "-"]:
            if op in symbolic:
                operators.append(op)
        return {"symbolic": symbolic, "operators": operators, "tokens": [token for token in symbolic.replace("(", " ").replace(")", " ").replace("*", " ").replace("/", " ").replace("+", " ").replace("-", " ").split() if token]}
