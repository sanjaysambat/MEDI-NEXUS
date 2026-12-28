"""MediNexus AI API v2 - Pure NumPy/SciPy Reproducible Estimators & Clinical Evaluation Metrics.

Implements exact L2-regularized class-balanced Logistic Regression (with 3-fold Platt sigmoid
calibration), closed-form Ridge Regression, stratified splitting, AUROC, AUPRC, Brier score,
MAE, and MSE without depending on external Cython extensions blocked by strict host policies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy.linalg import solve
from scipy.optimize import minimize


def _sigmoid(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -35.0, 35.0)))


def train_test_split(
    X: np.ndarray,
    y: np.ndarray,
    *,
    test_size: float = 0.25,
    random_state: int = 42,
    stratify: np.ndarray | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(random_state)
    n = len(X)
    if stratify is not None:
        train_idx_parts: list[np.ndarray] = []
        test_idx_parts: list[np.ndarray] = []
        for cls_val in np.unique(stratify):
            cls_idx = np.where(stratify == cls_val)[0]
            rng.shuffle(cls_idx)
            n_test_c = max(1, int(round(len(cls_idx) * test_size)))
            test_idx_parts.append(cls_idx[:n_test_c])
            train_idx_parts.append(cls_idx[n_test_c:])
        train_idx = np.concatenate(train_idx_parts)
        test_idx = np.concatenate(test_idx_parts)
        rng.shuffle(train_idx)
        rng.shuffle(test_idx)
    else:
        idx = np.arange(n)
        rng.shuffle(idx)
        n_test = max(1, int(round(n * test_size)))
        test_idx = idx[:n_test]
        train_idx = idx[n_test:]
    return X[train_idx], X[test_idx], y[train_idx], y[test_idx]


def roc_auc_score(y_true: np.ndarray, y_score: np.ndarray) -> float:
    y_t = np.asarray(y_true, dtype=int)
    y_s = np.asarray(y_score, dtype=float)
    pos = y_s[y_t == 1]
    neg = y_s[y_t == 0]
    if len(pos) == 0 or len(neg) == 0:
        raise ValueError("ROC AUC requires both positive and negative classes")
    diff = pos[:, None] - neg[None, :]
    wins = (diff > 0).sum() + 0.5 * (diff == 0).sum()
    return float(wins / (len(pos) * len(neg)))


def average_precision_score(y_true: np.ndarray, y_score: np.ndarray) -> float:
    y_t = np.asarray(y_true, dtype=int)
    y_s = np.asarray(y_score, dtype=float)
    n_pos = int((y_t == 1).sum())
    if n_pos == 0:
        return 0.0
    order = np.argsort(-y_s, kind="mergesort")
    y_sorted = y_t[order]
    tp = np.cumsum(y_sorted)
    ranks = np.arange(1, len(y_sorted) + 1)
    precisions = tp / ranks
    return float(np.sum(precisions[y_sorted == 1]) / n_pos)


def brier_score_loss(y_true: np.ndarray, y_prob: np.ndarray) -> float:
    return float(np.mean((np.asarray(y_true, dtype=float) - np.asarray(y_prob, dtype=float)) ** 2))


def mean_absolute_error(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean(np.abs(np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float))))


def mean_squared_error(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    return float(np.mean((np.asarray(y_true, dtype=float) - np.asarray(y_pred, dtype=float)) ** 2))


def _fit_logistic_l2(
    Xs: np.ndarray,
    y: np.ndarray,
    *,
    c_reg: float = 1.0,
    class_weight_balanced: bool = True,
) -> tuple[np.ndarray, float]:
    n, d = Xs.shape
    if class_weight_balanced:
        n_pos = max(1.0, float((y == 1).sum()))
        n_neg = max(1.0, float((y == 0).sum()))
        sample_w = np.where(y == 1, n / (2.0 * n_pos), n / (2.0 * n_neg))
    else:
        sample_w = np.ones(n, dtype=float)

    l2 = 1.0 / max(1e-6, c_reg * n)

    def obj_and_grad(params: np.ndarray) -> tuple[float, np.ndarray]:
        w = params[:d]
        b = params[d]
        logits = Xs @ w + b
        probs = _sigmoid(logits)
        eps = 1e-12
        loss = -np.mean(sample_w * (y * np.log(probs + eps) + (1.0 - y) * np.log(1.0 - probs + eps)))
        loss += 0.5 * l2 * float(np.dot(w, w))
        err = sample_w * (probs - y) / n
        grad_w = Xs.T @ err + l2 * w
        grad_b = float(np.sum(err))
        return float(loss), np.concatenate([grad_w, [grad_b]])

    res = minimize(obj_and_grad, np.zeros(d + 1, dtype=float), jac=True, method="L-BFGS-B", options={"maxiter": 600})
    return res.x[:d], float(res.x[d])


@dataclass
class StandardizedLogisticCalibratedModel:
    """Standardized L2 Logistic Regression with 3-fold Platt Sigmoid calibration."""

    mean_: np.ndarray | None = None
    scale_: np.ndarray | None = None
    coef_: np.ndarray | None = None
    intercept_: float = 0.0
    platt_a_: float = 1.0
    platt_b_: float = 0.0

    def fit(self, X: np.ndarray, y: np.ndarray, *, seed: int = 42) -> "StandardizedLogisticCalibratedModel":
        X_arr = np.asarray(X, dtype=float)
        y_arr = np.asarray(y, dtype=float)
        self.mean_ = X_arr.mean(axis=0)
        self.scale_ = np.where(X_arr.std(axis=0) < 1e-8, 1.0, X_arr.std(axis=0))
        Xs = (X_arr - self.mean_) / self.scale_

        # 3-fold out-of-fold logits for Platt sigmoid calibration
        rng = np.random.default_rng(seed)
        perm = rng.permutation(len(Xs))
        folds = np.array_split(perm, 3)
        oof_logits = np.zeros(len(Xs), dtype=float)
        for val_idx in folds:
            tr_mask = np.ones(len(Xs), dtype=bool)
            tr_mask[val_idx] = False
            w_f, b_f = _fit_logistic_l2(Xs[tr_mask], y_arr[tr_mask])
            oof_logits[val_idx] = Xs[val_idx] @ w_f + b_f

        # Platt scaling on out-of-fold logits (unweighted to preserve base rate calibration)
        a_arr, b_cal = _fit_logistic_l2(
            oof_logits.reshape(-1, 1), y_arr, c_reg=1e4, class_weight_balanced=False
        )
        self.platt_a_ = float(a_arr[0])
        self.platt_b_ = float(b_cal)

        # Final standardized weights on full training data
        w_full, b_full = _fit_logistic_l2(Xs, y_arr)
        self.coef_ = w_full
        self.intercept_ = b_full
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        assert self.mean_ is not None and self.scale_ is not None and self.coef_ is not None
        Xs = (np.asarray(X, dtype=float) - self.mean_) / self.scale_
        raw_logit = Xs @ self.coef_ + self.intercept_
        cal_prob = _sigmoid(self.platt_a_ * raw_logit + self.platt_b_)
        return np.column_stack([1.0 - cal_prob, cal_prob])


@dataclass
class StandardizedRidgeModel:
    """Standardized closed-form Ridge regression estimator."""

    alpha: float = 1.0
    standardize: bool = True
    mean_: np.ndarray | None = None
    scale_: np.ndarray | None = None
    y_mean_: float = 0.0
    coef_: np.ndarray | None = None

    def fit(self, X: np.ndarray, y: np.ndarray) -> "StandardizedRidgeModel":
        X_arr = np.asarray(X, dtype=float)
        y_arr = np.asarray(y, dtype=float)
        self.y_mean_ = float(y_arr.mean())
        if self.standardize:
            self.mean_ = X_arr.mean(axis=0)
            self.scale_ = np.where(X_arr.std(axis=0) < 1e-8, 1.0, X_arr.std(axis=0))
        else:
            self.mean_ = X_arr.mean(axis=0)
            self.scale_ = np.ones(X_arr.shape[1], dtype=float)
        Xc = (X_arr - self.mean_) / self.scale_
        yc = y_arr - self.y_mean_
        d = Xc.shape[1]
        gram = Xc.T @ Xc + self.alpha * np.eye(d, dtype=float)
        self.coef_ = np.asarray(solve(gram, Xc.T @ yc, assume_a="pos"), dtype=float)
        return self

    def predict(self, X: np.ndarray) -> np.ndarray:
        assert self.mean_ is not None and self.scale_ is not None and self.coef_ is not None
        Xc = (np.asarray(X, dtype=float) - self.mean_) / self.scale_
        return Xc @ self.coef_ + self.y_mean_
