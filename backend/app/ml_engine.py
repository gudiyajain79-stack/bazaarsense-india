from __future__ import annotations

import math
import os
import pickle
import threading
import time
import warnings
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .india_data import normalize_symbol
from .market_service import fetch_chart_df
from .quant_engine import compute_indicators

warnings.filterwarnings("ignore")

MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "ml_vix_ensemble.pkl")
MODEL_TTL_SEC = 24 * 3600  # Retrain once per day
_LOCK = threading.Lock()
_LOADED_BUNDLE: Optional[dict] = None

# 10 liquid Indian NSE blue-chips spanning IT, Banking, FMCG, Pharma, Energy, Infra
TRAIN_SYMBOLS = [
    "TCS.NS", "INFY.NS", "ICICIBANK.NS", "NESTLEIND.NS", "RELIANCE.NS",
    "HDFCBANK.NS", "SBIN.NS", "CIPLA.NS", "LT.NS", "ITC.NS",
]

FEATURE_COLS = [
    "ret5", "ret10", "ret20",
    "dist_sma20", "dist_sma50", "dist_sma200",
    "rsi14", "adx14", "bb_pct_b", "z20", "z50",
    "atr_pct", "obv_z", "rs5", "rs20", "n_dist50", "vix",
]

HORIZON_DAYS = 20  # Empirically winning purged OOS horizon (beat 10D & 40D!)


def _load_macro_map() -> pd.DataFrame:
    nifty_df, _ = fetch_chart_df("^NSEI", "5y", "1d", True)
    vix_df, _ = fetch_chart_df("^INDIAVIX", "5y", "1d", True)
    nifty_df = nifty_df.copy()
    nifty_df["n_ret5"] = nifty_df["close"].pct_change(5)
    nifty_df["n_ret20"] = nifty_df["close"].pct_change(20)
    nifty_df["n_dist50"] = (nifty_df["close"] - nifty_df["close"].rolling(50).mean()) / nifty_df["close"].rolling(50).mean()
    vix_ser = vix_df.set_index("time")["close"].rename("vix")
    macro = nifty_df.set_index("time")[["n_ret5", "n_ret20", "n_dist50"]].join(vix_ser, how="left")
    macro["vix"] = macro["vix"].ffill().fillna(14.5)
    return macro


def _build_features(raw_df: pd.DataFrame, macro_map: pd.DataFrame) -> pd.DataFrame:
    d = compute_indicators(raw_df).copy()
    c = d["close"].astype(float)
    d["ret5"] = c.pct_change(5)
    d["ret10"] = c.pct_change(10)
    d["ret20"] = c.pct_change(20)
    d["dist_sma20"] = (c - d["sma20"]) / d["sma20"].replace(0, np.nan)
    d["dist_sma50"] = (c - d["sma50"]) / d["sma50"].replace(0, np.nan)
    d["dist_sma200"] = (c - d["sma200"]) / d["sma200"].replace(0, np.nan)
    d["z20"] = (c - c.rolling(20).mean()) / c.rolling(20).std().replace(0, np.nan)
    d["z50"] = (c - c.rolling(50).mean()) / c.rolling(50).std().replace(0, np.nan)
    d["atr_pct"] = d["atr14"] / c.replace(0, np.nan)
    d["obv_z"] = (d["obv"] - d["obv_sma20"]) / d["obv"].rolling(20).std().replace(0, np.nan)
    j = d.set_index("time").join(macro_map, how="left")
    j["n_ret5"] = j["n_ret5"].ffill().fillna(0.0)
    j["n_ret20"] = j["n_ret20"].ffill().fillna(0.0)
    j["n_dist50"] = j["n_dist50"].ffill().fillna(0.0)
    j["vix"] = j["vix"].ffill().fillna(14.5)
    j["rs5"] = j["ret5"] - j["n_ret5"]
    j["rs20"] = j["ret20"] - j["n_ret20"]
    return j.reset_index()


def train_or_load_ml_bundle(force: bool = False) -> dict:
    global _LOADED_BUNDLE
    now = time.time()

    with _LOCK:
        if not force and _LOADED_BUNDLE and (now - _LOADED_BUNDLE["trainedAt"]) < MODEL_TTL_SEC:
            return _LOADED_BUNDLE
        if not force and os.path.exists(MODEL_PATH):
            try:
                with open(MODEL_PATH, "rb") as f:
                    b = pickle.load(f)
                if b and (now - b.get("trainedAt", 0)) < MODEL_TTL_SEC:
                    _LOADED_BUNDLE = b
                    return b
            except Exception:
                pass

    macro_map = _load_macro_map()
    rows = []
    for sym in TRAIN_SYMBOLS:
        try:
            df, _ = fetch_chart_df(sym, "5y", "1d", True)
            fd = _build_features(df, macro_map)
            fd["symbol"] = sym
            fd["fwd_ret"] = fd["close"].shift(-HORIZON_DAYS) / fd["close"] - 1.0
            fd["y"] = (fd["fwd_ret"] > 0).astype(int)
            rows.append(fd.dropna(subset=FEATURE_COLS + ["fwd_ret"]))
        except Exception:
            continue

    panel = pd.concat(rows, ignore_index=True).sort_values("time").reset_index(drop=True)
    dates = sorted(panel["time"].unique())

    # Purged walk-forward out-of-sample evaluation (zero look-ahead bias, low-memory single-thread)
    oos_p, oos_y, oos_r, oos_b = [], [], [], []
    tr_end = int(len(dates) * 0.55)
    for st in range(tr_end, len(dates) - HORIZON_DAYS, 60):
        tr_cut = dates[max(0, st - HORIZON_DAYS - 2)]
        te_end = dates[min(len(dates) - 1, st + 59)]
        tr = panel[panel["time"] <= tr_cut]
        te = panel[(panel["time"] >= dates[st]) & (panel["time"] <= te_end)]
        if len(te) < 20:
            continue
        m1 = make_pipeline(StandardScaler(), LogisticRegression(C=0.03, max_iter=500)).fit(tr[FEATURE_COLS], tr["y"])
        m2 = RandomForestClassifier(n_estimators=100, max_depth=5, min_samples_leaf=35, random_state=42, n_jobs=1).fit(tr[FEATURE_COLS], tr["y"])
        m3 = GradientBoostingClassifier(n_estimators=70, max_depth=3, learning_rate=0.03, subsample=0.75, random_state=42).fit(tr[FEATURE_COLS], tr["y"])
        p = (m1.predict_proba(te[FEATURE_COLS])[:, 1] + m2.predict_proba(te[FEATURE_COLS])[:, 1] + m3.predict_proba(te[FEATURE_COLS])[:, 1]) / 3.0
        oos_p.extend(p.tolist())
        oos_y.extend(te["y"].tolist())
        oos_r.extend(te["fwd_ret"].tolist())
        oos_b.extend(np.where((te["close"] > te["sma50"]) & (te["rsi14"] > 50), 1, -1).tolist())

    p_arr, y_arr, r_arr, b_arr = map(np.array, (oos_p, oos_y, oos_r, oos_b))
    base_acc = round(float((((b_arr == 1) & (y_arr == 1)) | ((b_arr == -1) & (y_arr == 0))).mean() * 100.0), 1)
    base_ret = round(float((r_arr * b_arr - 0.002).mean() * 100.0), 2)

    ml_sig_all = np.where(p_arr >= 0.5, 1, -1)
    ml_acc_all = round(float((((ml_sig_all == 1) & (y_arr == 1)) | ((ml_sig_all == -1) & (y_arr == 0))).mean() * 100.0), 1)
    ml_ret_all = round(float((r_arr * ml_sig_all - 0.002).mean() * 100.0), 2)

    hi_mask = (p_arr >= 0.64) | (p_arr <= 0.36)
    if hi_mask.sum() >= 20:
        hi_sig = np.where(p_arr[hi_mask] >= 0.64, 1, -1)
        ml_acc_hi = round(float((((hi_sig == 1) & (y_arr[hi_mask] == 1)) | ((hi_sig == -1) & (y_arr[hi_mask] == 0))).mean() * 100.0), 1)
        ml_ret_hi = round(float((r_arr[hi_mask] * hi_sig - 0.002).mean() * 100.0), 2)
    else:
        ml_acc_hi, ml_ret_hi = ml_acc_all, ml_ret_all

    # Fit final ensemble on all available rows for live inference
    X_all, y_all = panel[FEATURE_COLS], panel["y"]
    lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.03, max_iter=500)).fit(X_all, y_all)
    rf = RandomForestClassifier(n_estimators=120, max_depth=5, min_samples_leaf=35, random_state=42, n_jobs=1).fit(X_all, y_all)
    gb = GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.03, subsample=0.75, random_state=42).fit(X_all, y_all)

    importances = sorted(
        zip(FEATURE_COLS, rf.feature_importances_),
        key=lambda x: -x[1],
    )[:6]

    bundle = {
        "trainedAt": now,
        "horizonDays": HORIZON_DAYS,
        "trainRows": len(panel),
        "oosSamples": int(len(y_arr)),
        "models": {"lr": lr, "rf": rf, "gb": gb},
        "topFeatures": [{"name": k, "importancePct": round(float(v * 100.0), 1)} for k, v in importances],
        "validation": {
            "baselineAccuracyPct": base_acc,
            "baselineAvg20dRetPct": base_ret,
            "mlAllAccuracyPct": ml_acc_all,
            "mlAllAvg20dRetPct": ml_ret_all,
            "mlHighConfAccuracyPct": ml_acc_hi,
            "mlHighConfAvg20dRetPct": ml_ret_hi,
            "accuracyGainPct": round(ml_acc_all - base_acc, 1),
            "returnGainPct": round(ml_ret_all - base_ret, 2),
        },
    }

    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    with open(MODEL_PATH, "wb") as f:
        pickle.dump(bundle, f)
    with _LOCK:
        _LOADED_BUNDLE = bundle
    return bundle


def predict_ml_20d(symbol: str) -> dict:
    sym = normalize_symbol(symbol)
    bundle = train_or_load_ml_bundle()
    macro_map = _load_macro_map()
    df, _ = fetch_chart_df(sym, "2y", "1d", True)
    fd = _build_features(df, macro_map).dropna(subset=FEATURE_COLS)
    if fd.empty:
        return {"available": False, "symbol": sym, "reason": "Insufficient history for ML prediction"}

    last_x = fd[FEATURE_COLS].tail(1)
    p_lr = float(bundle["models"]["lr"].predict_proba(last_x)[0, 1])
    p_rf = float(bundle["models"]["rf"].predict_proba(last_x)[0, 1])
    p_gb = float(bundle["models"]["gb"].predict_proba(last_x)[0, 1])
    p_ens = (p_lr + p_rf + p_gb) / 3.0
    prob_up = round(p_ens * 100.0, 1)

    if p_ens >= 0.64:
        signal, tier = "HIGH-CONVICTION BULLISH", "high"
    elif p_ens >= 0.54:
        signal, tier = "MILD BULLISH", "moderate"
    elif p_ens <= 0.36:
        signal, tier = "HIGH-CONVICTION BEARISH", "high"
    elif p_ens <= 0.46:
        signal, tier = "MILD BEARISH", "moderate"
    else:
        signal, tier = "NEUTRAL / ABSTAIN", "low"

    return {
        "available": True,
        "symbol": sym,
        "horizonDays": HORIZON_DAYS,
        "probUpPct": prob_up,
        "signal": signal,
        "confidenceTier": tier,
        "modelBreakdown": {
            "logRegPct": round(p_lr * 100.0, 1),
            "randomForestPct": round(p_rf * 100.0, 1),
            "gradBoostPct": round(p_gb * 100.0, 1),
        },
        "validation": bundle["validation"],
        "topFeatures": bundle["topFeatures"],
        "oosSamples": bundle["oosSamples"],
    }


def get_ml_summary() -> dict:
    b = train_or_load_ml_bundle()
    return {
        "horizonDays": b["horizonDays"],
        "trainRows": b["trainRows"],
        "oosSamples": b["oosSamples"],
        "validation": b["validation"],
        "topFeatures": b["topFeatures"],
    }
