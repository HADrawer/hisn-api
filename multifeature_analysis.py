"""Reproducible synthetic benchmark, not a model of individual wellbeing."""
from datetime import date, timedelta
from math import isfinite
import numpy as np
from sklearn.ensemble import IsolationForest


def feature_vector(row, baseline):
    day, minutes, night, sessions, shares = (row['day'], row['minutes'], row['night_minutes'],
                                            row['sessions'], row['app_shares'])
    if (not isinstance(day, date) or not all(isfinite(v) for v in [minutes, night, baseline])
            or minutes < 0 or night < 0 or night > minutes or baseline <= 0
            or not isinstance(sessions, int) or sessions <= 0 or len(shares) != 3
            or any(not isfinite(v) or v < 0 for v in shares) or abs(sum(shares) - 1) > .001):
        raise ValueError('Incomplete or invalid synthetic activity')
    return [minutes, night, sessions, minutes / sessions, (minutes - baseline) / baseline,
            int(day.weekday() >= 5), *shares]


def synthetic_data():
    rng = np.random.default_rng(9741)
    rows = []
    start = date(2024, 1, 1)
    for index in range(100):
        day = start + timedelta(days=index)
        minutes = float(95 + (15 if day.weekday() >= 5 else 0) + rng.normal(0, 7))
        night, sessions = float(max(0, rng.normal(4, 2))), int(rng.integers(4, 8))
        shares = [.50, .30, .20]
        label, scenario = False, 'ordinary'
        if index >= 60 and index % 2:
            label = True
            scenario = ('spike', 'late_night', 'long_sessions', 'distribution')[(index // 2) % 4]
            if scenario == 'spike': minutes *= 3
            elif scenario == 'late_night': night = minutes * .7
            elif scenario == 'long_sessions': sessions = 1
            else: shares = [.03, .04, .93]
        rows.append({'day':day, 'minutes':minutes, 'night_minutes':night, 'sessions':sessions,
                     'app_shares':shares, 'label':label, 'scenario':scenario})
    return rows


def evaluate_synthetic():
    rows = synthetic_data()
    vectors = []
    for index, row in enumerate(rows):
        prior = [r['minutes'] for r in rows[max(0, index-7):index]]
        baseline = sum(prior) / len(prior) if prior else 95.0
        vectors.append(feature_vector(row, baseline))
    # Fit only on training rows. Each evaluation baseline uses earlier days only.
    model = IsolationForest(n_estimators=100, contamination=.05, random_state=42)
    model.fit(vectors[:60])
    predictions = model.predict(vectors[60:])
    truth = [row['label'] for row in rows[60:]]
    tp = int(sum(pred == -1 and label for pred, label in zip(predictions, truth)))
    fp = int(sum(pred == -1 and not label for pred, label in zip(predictions, truth)))
    tn = int(sum(pred == 1 and not label for pred, label in zip(predictions, truth)))
    fn = int(sum(pred == 1 and label for pred, label in zip(predictions, truth)))
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    return {'synthetic':True, 'training_days':60, 'evaluation_days':40,
            'confusion_matrix':{'tp':tp, 'fp':fp, 'tn':tn, 'fn':fn},
            'precision':round(precision, 3), 'recall':round(recall, 3),
            'f1':round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0,
            'false_positive_rate':round(fp / (fp + tn), 3) if fp + tn else 0,
            'limitations':'Artificial scenarios only; not clinical validation or evidence of harm.'}
