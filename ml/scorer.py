from pathlib import Path
from typing import Any
import lightgbm as lgb
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_BOOSTER_PATH = BASE_DIR / "artifacts" / "vigilantx_lgb_booster.txt"
DEFAULT_MODEL_PATH = BASE_DIR / "artifacts" / "vigilantx_lgb_model.joblib"
DEFAULT_SAMPLE_PATH = BASE_DIR / "artifacts" / "vigilantx_sample.csv"

REQUIRED_FEATURES = [
    "step",
    "hour_of_day",
    "amount",
    "oldbalanceOrg",
    "newbalanceOrig",
    "balance_diff_orig",
    "oldbalanceDest",
    "newbalanceDest",
    "balance_diff_dest",
    "type_encoded",
]


class RiskScorer:
    def __init__(
        self,
        booster_path: Path = DEFAULT_BOOSTER_PATH,
        model_path: Path = DEFAULT_MODEL_PATH,
        threshold: float = 0.5,
    ) -> None:
        self.threshold = float(threshold)
        self.features = list(REQUIRED_FEATURES)

        if booster_path.exists():
            self.booster = lgb.Booster(model_file=str(booster_path))
            feature_names = self.booster.feature_name()
            if feature_names and len(feature_names) == len(REQUIRED_FEATURES):
                self.features = list(feature_names)
        else:
            import joblib

            bundle = joblib.load(model_path)
            if isinstance(bundle, dict):
                sklearn_model = bundle["model"]
                self.features = list(bundle.get("features", REQUIRED_FEATURES))
                self.booster = getattr(sklearn_model, "booster_", sklearn_model)
            else:
                self.booster = getattr(bundle, "booster_", bundle)

    def _prepare_df(self, tx: dict[str, Any] | pd.DataFrame) -> pd.DataFrame:
        if isinstance(tx, dict):
            row = dict(tx)
            if "hour_of_day" not in row and "step" in row:
                row["hour_of_day"] = int(row["step"]) % 24
            if "balance_diff_orig" not in row and {"oldbalanceOrg", "newbalanceOrig"} <= row.keys():
                row["balance_diff_orig"] = float(row["oldbalanceOrg"]) - float(row["newbalanceOrig"])
            if "balance_diff_dest" not in row and {"newbalanceDest", "oldbalanceDest"} <= row.keys():
                row["balance_diff_dest"] = float(row["newbalanceDest"]) - float(row["oldbalanceDest"])
            df = pd.DataFrame([row])
        else:
            df = tx.copy()
            if "hour_of_day" not in df.columns and "step" in df.columns:
                df["hour_of_day"] = df["step"] % 24
            if "balance_diff_orig" not in df.columns and {"oldbalanceOrg", "newbalanceOrig"} <= set(df.columns):
                df["balance_diff_orig"] = df["oldbalanceOrg"] - df["newbalanceOrig"]
            if "balance_diff_dest" not in df.columns and {"newbalanceDest", "oldbalanceDest"} <= set(df.columns):
                df["balance_diff_dest"] = df["newbalanceDest"] - df["oldbalanceDest"]

        for col in self.features:
            if col not in df.columns:
                df[col] = 0
        return df[self.features]

    def get_top_drivers(self, X_row: np.ndarray, top_k: int = 3) -> list[dict[str, Any]]:
        contribs = np.asarray(self.booster.predict(X_row, pred_contrib=True)[0][:-1], dtype=float)
        k = max(1, min(int(top_k), len(contribs), len(self.features)))
        indices = np.argsort(np.abs(contribs))[::-1][:k]
        drivers: list[dict[str, Any]] = []
        for raw_idx in indices:
            idx = int(raw_idx)
            drivers.append(
                {
                    "feature": self.features[idx],
                    "value": float(X_row[0, idx]),
                    "contribution": round(float(contribs[idx]), 4),
                }
            )
        return drivers

    def score_transaction(self, tx: dict[str, Any]) -> dict[str, Any]:
        X_df = self._prepare_df(tx)
        X_arr = X_df.to_numpy(dtype=float)
        raw_pred = float(self.booster.predict(X_arr)[0])
        risk_score = max(0.0, min(1.0, raw_pred))
        is_flagged = int(risk_score >= self.threshold)
        top_drivers = self.get_top_drivers(X_arr, top_k=3)

        prepared_row: dict[str, Any] = X_df.iloc[0].to_dict()
        prepared_row["risk_score"] = round(risk_score, 6)
        prepared_row["is_flagged"] = is_flagged
        prepared_row["top_drivers"] = top_drivers
        return prepared_row


if __name__ == "__main__":
    scorer = RiskScorer(threshold=0.5)
    sample_df = pd.read_csv(DEFAULT_SAMPLE_PATH)
    first_tx = sample_df.iloc[0].to_dict()
    result = scorer.score_transaction(first_tx)
    print("Risk Score:", result["risk_score"], "| Flagged:", result["is_flagged"])
    print("Top Drivers:", result["top_drivers"])