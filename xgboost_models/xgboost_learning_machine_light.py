import numpy as np
import pandas as pd
import joblib
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import roc_auc_score

PARAMS = dict(
    n_estimators=250, learning_rate=0.05, max_depth=3,
    min_child_weight=10, subsample=0.8, colsample_bytree=0.7,
    reg_alpha=1.0, reg_lambda=5.0, gamma=1.0,
    tree_method="hist", eval_metric="logloss", random_state=42, n_jobs=-1,
)
MIN_AUC = 0.55          # en dessous : pas de modèle, donc pas de trade


def choose_threshold(proba, y, rr, grid=np.arange(0.40, 0.701, 0.025), min_trades=20):
    best_t, best_p = 0.5, -np.inf
    for t in grid:
        sel = proba >= t
        if sel.sum() < min_trades:
            continue
        profit = np.where(y[sel] == 1, rr[sel], -1.0).sum()
        if profit > best_p:
            best_t, best_p = t, profit
    return best_t, best_p


def fit_small(X, y, rr_values, feature_cols, LEARNING_OUT):
    n_splits = 3 if len(X) < 600 else 5
    oof = np.full(len(X), np.nan)
    aucs = []

    for tr, te in TimeSeriesSplit(n_splits=n_splits).split(X):
        if y.iloc[tr].nunique() < 2 or y.iloc[te].nunique() < 2:
            continue
        m = xgb.XGBClassifier(**PARAMS)
        m.fit(X.iloc[tr], y.iloc[tr], verbose=False)       # pas d'early stopping sur le test
        p = m.predict_proba(X.iloc[te])[:, 1]
        oof[te] = p
        aucs.append(roc_auc_score(y.iloc[te], p))

    mask = ~np.isnan(oof)
    if not aucs or mask.sum() < 100 or np.mean(aucs) < MIN_AUC:
        print(f"⚠️ Pas de signal exploitable (AUC moyen : {np.mean(aucs) if aucs else 'n/a'})")
        joblib.dump({"model": None, "features": [], "optimal_threshold": 0.5}, LEARNING_OUT)
        return None

    seuil, profit = choose_threshold(oof[mask], y.values[mask], rr_values[mask])
    print(f"AUC moyen {np.mean(aucs):.3f} (± {np.std(aucs):.3f}) | seuil {seuil:.3f} | profit hors-échantillon {profit:.1f} R")

    final_model = xgb.XGBClassifier(**PARAMS).fit(X, y, verbose=False)   # toutes les données
    joblib.dump({"model": final_model, "features": feature_cols,
                 "optimal_threshold": float(seuil)}, LEARNING_OUT)
    return float(seuil)

df_train = pd.read_csv(f"datas_models_86.csv", sep=";", encoding="utf-8-sig", low_memory=False)

feature_cols = [
        'day_of_week', 'hour', 'minutes', 'trend',
        'rr', 'side', 'anticipation', 'chart_patern', 'strat_trend',
        'patern_candle', 'analyse_area', 'hedge_strat', 'sma_50',
        'sma_200', 'alignement_tendances', 'vol_rel', 'bollinger', 'width_BB', 
        'atr', 'rsi',
    ]

X = df_train[feature_cols].fillna(0)
y = df_train["target"]
rr_values = df_train['rr'].fillna(2.0).values

fit_small(X, y, rr_values, feature_cols, "xgboost_model_v3_package.pkl")