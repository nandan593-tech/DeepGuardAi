from typing import Dict, Iterable, Tuple

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    confusion_matrix,
    roc_auc_score,
    roc_curve,
)


def compute_metrics(
    labels: Iterable[int],
    scores: Iterable[float],
    threshold: float = 0.65,
) -> Dict[str, object]:
    y = np.asarray(list(labels), dtype=int)
    s = np.asarray(list(scores), dtype=float)
    if y.size == 0 or s.size != y.size:
        raise ValueError("Labels and scores must have the same nonzero length")
    if not set(np.unique(y)).issubset({0, 1}):
        raise ValueError("Labels must contain binary 0/1 values")

    predictions = (s >= threshold).astype(int)
    cm = confusion_matrix(y, predictions, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()
    specificity = float(tn / (tn + fp)) if tn + fp else 0.0
    fpr = float(fp / (fp + tn)) if fp + tn else 0.0
    fnr = float(fn / (fn + tp)) if fn + tp else 0.0

    if len(np.unique(y)) > 1:
        fpr_curve, tpr_curve, _ = roc_curve(y, s)
        fnr_curve = 1.0 - tpr_curve
        difference = fpr_curve - fnr_curve
        eer = None
        for index in range(len(difference)):
            if difference[index] == 0:
                eer = float((fpr_curve[index] + fnr_curve[index]) / 2.0)
                break
            if index + 1 < len(difference) and difference[index] * difference[index + 1] < 0:
                fraction = -difference[index] / (
                    difference[index + 1] - difference[index]
                )
                interpolated_fpr = fpr_curve[index] + fraction * (
                    fpr_curve[index + 1] - fpr_curve[index]
                )
                interpolated_fnr = fnr_curve[index] + fraction * (
                    fnr_curve[index + 1] - fnr_curve[index]
                )
                eer = float((interpolated_fpr + interpolated_fnr) / 2.0)
                break
        if eer is None:
            index = int(np.argmin(np.abs(difference)))
            eer = float((fpr_curve[index] + fnr_curve[index]) / 2.0)
        auc = float(roc_auc_score(y, s))
    else:
        eer = None
        auc = None

    return {
        "accuracy": float(accuracy_score(y, predictions)),
        "balanced_accuracy": float(balanced_accuracy_score(y, predictions)),
        "precision": float(precision_score(y, predictions, zero_division=0)),
        "recall": float(recall_score(y, predictions, zero_division=0)),
        "f1": float(f1_score(y, predictions, zero_division=0)),
        "equal_error_rate": eer,
        "roc_auc": auc,
        "false_positive_rate": fpr,
        "false_negative_rate": fnr,
        "specificity": specificity,
        "confusion_matrix": {
            "labels": ["genuine", "synthetic"],
            "matrix": cm.tolist(),
            "true_positives": int(tp),
            "true_negatives": int(tn),
            "false_positives": int(fp),
            "false_negatives": int(fn),
        },
    }
