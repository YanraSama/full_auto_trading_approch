import pandas as pd
import xgboost as xgb
from sklearn.model_selection import TimeSeriesSplit
from sklearn.metrics import accuracy_score, roc_auc_score, classification_report, confusion_matrix
import joblib
import numpy as np
import optuna
import csv

# Réduit les logs Optuna (optionnel)
optuna.logging.set_verbosity(optuna.logging.WARNING)


def learning_data_classifier(CSV_FILE, LEARNING_OUT, n_trials=40):
    # ====================== CHARGEMENT ======================
    df = pd.read_csv(CSV_FILE, sep=";", encoding="utf-8-sig", low_memory=False)
    print(f"Nombre de trades : {len(df)}")

    if len(df) == 0:
        print(f"❌ df vide dans {CSV_FILE}")
        meta_package = {"model": None, "features": [], "optimal_threshold": 0.5}
        joblib.dump(meta_package, LEARNING_OUT)
        return None

    df_train = df.dropna(subset=["target"]).reset_index(drop=True)

    if len(df_train) == 0:
        print(f"❌ Dataset vide après dropna dans {CSV_FILE}")
        meta_package = {"model": None, "features": [], "optimal_threshold": 0.5}
        joblib.dump(meta_package, LEARNING_OUT)
        return None

    df_train["target"] = df_train["target"].astype(int)

    print(f"\nDataset d'entraînement : {len(df_train)} lignes")
    print("Distribution target :\n", df_train["target"].value_counts(normalize=True) * 100)

    MIN_SAMPLES = 30
    if len(df_train) < MIN_SAMPLES:
        print(f"⚠️ Seulement {len(df_train)} samples — trop peu (min={MIN_SAMPLES})")
        meta_package = {"model": None, "features": [], "optimal_threshold": 0.5}
        joblib.dump(meta_package, LEARNING_OUT)
        return None

    feature_cols = [
        "day_of_week", "hour", "minutes", "trend",
        "rr", "side", "anticipation", "chart_patern", "strat_trend",
        "patern_candle", "analyse_area", "hedge_strat", "sma_50",
        "sma_200", "alignement_tendances", "bollinger", "width_BB",
        "vol_rel", "atr", "rsi",
    ]
    feature_cols = [f for f in feature_cols if f in df_train.columns]
    print(f"\nFeatures utilisées ({len(feature_cols)}) : {feature_cols}")

    X = df_train[feature_cols].fillna(0)
    y = df_train["target"]
    rr_values = df_train["rr"].fillna(2.0).values if "rr" in df_train.columns else np.full(len(df_train), 2.0)

    # ====================== OBJECTIF OPTUNA ======================
    def objective(trial):
        params = {
            "n_estimators": trial.suggest_int("n_estimators", 300, 1000),
            "learning_rate": trial.suggest_float("learning_rate", 0.02, 0.10, log=True),
            "max_depth": trial.suggest_int("max_depth", 3, 6),
            "min_child_weight": trial.suggest_int("min_child_weight", 3, 12),
            "subsample": trial.suggest_float("subsample", 0.70, 0.95),
            "colsample_bytree": trial.suggest_float("colsample_bytree", 0.65, 0.90),
            "reg_alpha": trial.suggest_float("reg_alpha", 0.05, 5.0, log=True),
            "reg_lambda": trial.suggest_float("reg_lambda", 0.5, 8.0, log=True),
            "gamma": trial.suggest_float("gamma", 0.0, 1.5),
            "tree_method": "hist",
            "eval_metric": "logloss",
            "random_state": 42,
            "n_jobs": -1,
        }
        seuil = trial.suggest_float("seuil", 0.35, 0.70)

        tscv = TimeSeriesSplit(n_splits=4)
        fold_profits = []
        fold_aucs = []

        for fold_i, (train_idx, test_idx) in enumerate(tscv.split(X)):
            X_tr, X_te = X.iloc[train_idx], X.iloc[test_idx]
            y_tr, y_te = y.iloc[train_idx], y.iloc[test_idx]
            rr_te = rr_values[test_idx]

            # folds trop petits → ignore
            if y_tr.nunique() < 2 or y_te.nunique() < 2 or len(y_te) < 10:
                continue

            ratio = (y_tr == 0).sum() / max((y_tr == 1).sum(), 1)
            params["scale_pos_weight"] = ratio

            model = xgb.XGBClassifier(**params, early_stopping_rounds=40)
            model.fit(
                X_tr, y_tr,
                eval_set=[(X_te, y_te)],
                verbose=False,
            )

            proba = model.predict_proba(X_te)[:, 1]
            pred = (proba >= seuil).astype(int)

            profit = np.sum(np.where(pred == 1, np.where(y_te.values == 1, rr_te, -1.0), 0.0))
            fold_profits.append(profit)
            fold_aucs.append(roc_auc_score(y_te, proba))

            # pruning Optuna
            trial.report(np.mean(fold_profits), fold_i)
            if trial.should_prune():
                raise optuna.TrialPruned()

        if not fold_profits:
            return -999.0

        # Objectif principal = profit moyen ; petit bonus AUC pour stabilité
        return float(np.mean(fold_profits) + 0.1 * np.mean(fold_aucs))

    print(f"\n🔍 Optuna — {n_trials} trials...")
    study = optuna.create_study(direction="maximize", study_name="xgb_trading")
    study.optimize(objective, n_trials=n_trials, show_progress_bar=False)

    best_params = dict(study.best_params)
    best_seuil = best_params.pop("seuil")
    print(f"\n✅ Meilleur score Optuna : {study.best_value:.4f}")
    print(f"✅ Seuil optimal         : {best_seuil:.3f}")
    print(f"✅ Best params           : {best_params}")

    # ====================== RÉENTRAÎNEMENT FINAL ======================
    # Dernier fold chronologique comme validation
    tscv = TimeSeriesSplit(n_splits=5)
    splits = list(tscv.split(X))
    train_idx, test_idx = splits[-1]

    X_train, X_test = X.iloc[train_idx], X.iloc[test_idx]
    y_train, y_test = y.iloc[train_idx], y.iloc[test_idx]
    rr_test = rr_values[test_idx]

    ratio = (y_train == 0).sum() / max((y_train == 1).sum(), 1)
    best_params["scale_pos_weight"] = ratio
    best_params["tree_method"] = "hist"
    best_params["eval_metric"] = "logloss"
    best_params["random_state"] = 42
    best_params["n_jobs"] = -1

    final_model = xgb.XGBClassifier(**best_params, early_stopping_rounds=40)
    final_model.fit(
        X_train, y_train,
        eval_set=[(X_test, y_test)],
        verbose=False,
    )

    proba = final_model.predict_proba(X_test)[:, 1]
    pred = (proba >= best_seuil).astype(int)

    print(f"\n=== RÉSULTATS DERNIER FOLD (seuil={best_seuil:.3f}) ===")
    print(f"Accuracy : {accuracy_score(y_test, pred):.4f}")
    try:
        print(f"AUC      : {roc_auc_score(y_test, proba):.4f}")
    except Exception:
        print("AUC      : N/A")
    print(classification_report(y_test, pred, zero_division=0))
    print("Matrice de confusion :\n", confusion_matrix(y_test, pred))

    profit_final = np.sum(np.where(pred == 1, np.where(y_test.values == 1, rr_test, -1.0), 0.0))
    print(f"Profit cumulé (test) : {profit_final:.1f} R")

    importances = pd.Series(final_model.feature_importances_, index=feature_cols).sort_values(ascending=False)
    print("\nTop Features :")
    print(importances.head(15))

    # ====================== SAUVEGARDE ======================
    meta_package = {
        "model": final_model,
        "features": feature_cols,
        "optimal_threshold": float(best_seuil),
        "best_params": best_params,
        "optuna_score": float(study.best_value),
    }
    joblib.dump(meta_package, LEARNING_OUT)
    print(f"\n✅ Package sauvegardé : {LEARNING_OUT}")

    return float(best_seuil)


# learning_data_classifier("datas_models_1.csv", "xgboost_model_v3_package.pkl", n_trials=40)