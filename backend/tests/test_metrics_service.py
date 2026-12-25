from app.services.metrics_service import compute_metrics


def test_compute_metrics_known_binary_fixture():
    metrics = compute_metrics(
        labels=[0, 0, 1, 1],
        scores=[0.1, 0.8, 0.7, 0.2],
        threshold=0.65,
    )
    cm = metrics["confusion_matrix"]
    assert cm["true_positives"] == 1
    assert cm["true_negatives"] == 1
    assert cm["false_positives"] == 1
    assert cm["false_negatives"] == 1
    assert metrics["accuracy"] == 0.5
    assert metrics["specificity"] == 0.5
    assert metrics["equal_error_rate"] == 0.5


def test_compute_metrics_rejects_empty_data():
    try:
        compute_metrics([], [])
    except ValueError:
        assert True
    else:
        assert False
