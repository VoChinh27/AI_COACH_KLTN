from math import isfinite, sqrt
from statistics import StatisticsError, correlation, mean, stdev
from itertools import groupby


def number(value):
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if isfinite(result) else None


def ratio(numerator, denominator, scale=100):
    return scale * numerator / denominator if denominator else None


def mean_available(values):
    values = [value for value in (number(v) for v in values) if value is not None]
    return mean(values) if values else None


def _correlation(a, b, ranks=False):
    if len(a) < 3:
        return None
    try:
        return correlation(_ranks(a), _ranks(b)) if ranks else correlation(a, b)
    except StatisticsError:
        return None


def _ranks(values):
    ranks = [0.] * len(values)
    position = 1
    for _, group in groupby(sorted(range(len(values)), key=values.__getitem__), key=values.__getitem__):
        indices = list(group)
        end = position + len(indices) - 1
        for index in indices:
            ranks[index] = (position + end) / 2
        position = end + 1
    return ranks


def agreement(pairs):
    """Compare AI with the mean of two coach ratings, using the same complete pairs throughout."""
    n = len(pairs)
    if not n:
        return dict.fromkeys(("mae", "rmse", "bias", "pearson", "spearman", "icc", "within", "loa"))
    reference, ai = zip(*pairs)
    delta = [p - r for r, p in pairs]
    bias = mean(delta)
    mae = mean(abs(d) for d in delta)
    rmse = sqrt(mean(d * d for d in delta))
    icc, loa = None, None
    if n >= 2:
        # ICC(A,1), two-way absolute agreement for the two fixed measurement methods.
        columns = [mean(reference), mean(ai)]
        grand = mean(columns)
        targets = [(r + p) / 2 for r, p in pairs]
        ms_target = 2 * sum((x - grand) ** 2 for x in targets) / (n - 1)
        ms_method = n * sum((x - grand) ** 2 for x in columns)
        ms_error = sum((value - targets[i] - columns[j] + grand) ** 2
                       for i, row in enumerate(pairs) for j, value in enumerate(row)) / (n - 1)
        denominator = ms_target + ms_error + 2 * (ms_method - ms_error) / n
        icc = (ms_target - ms_error) / denominator if denominator > 0 else None
        spread = 1.96 * stdev(delta)
        loa = (bias - spread, bias + spread)
    return {"mae": mae, "rmse": rmse, "bias": bias, "pearson": _correlation(reference, ai),
            "spearman": _correlation(reference, ai, True), "icc": icc,
            "within": ratio(sum(abs(d) <= 10 for d in delta), n), "loa": loa}


def feedback_metrics(rows):
    eligible = [r for r in rows if r["A"] == r["B"] and r["A"] in ("Cao", "Thấp", "Đạt")
                and r["AI_measured"].strip().lower() == "true"]
    pred = [r for r in eligible if r["alert_type"] == "Lỗi kỹ thuật"]
    truth = [r for r in eligible if r["A"] != "Đạt"]
    tp = sum(r["direction"] == r["A"] and r["A"] != "Đạt" for r in pred)
    fp, fn = len(pred) - tp, len(truth) - tp
    return {"n": len(eligible), "total": len(rows), "tp": tp, "fp": fp, "fn": fn,
            "precision": ratio(tp, len(pred)), "recall": ratio(tp, len(truth)),
            "f1": ratio(2 * tp, 2 * tp + fp + fn),
            "measurement": sum(r["alert_type"].startswith("Lỗi đo") for r in eligible)}

