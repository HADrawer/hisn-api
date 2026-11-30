from sklearn.ensemble import IsolationForest
import numpy as np

def analyze_daily(minutes):
    """Analyze one child's daily totals. Never interpret an anomaly as proof of harm."""
    values = np.asarray(minutes, dtype=float)
    if len(values) < 15:
        return {'status':'insufficient_data', 'minimum_days':15}
    train, latest = values[:-1], values[-1]
    model = IsolationForest(random_state=42, contamination=0.1).fit(train.reshape(-1,1))
    score = float(-model.decision_function([[latest]])[0])
    baseline = float(np.median(train))
    change = (latest-baseline)/baseline if baseline else 0.0
    risk = 'high' if score > 0 and change > 1 else 'medium' if score > 0 and change > .5 else 'low'
    return {'status':'ready','baseline_minutes':baseline,'observed_minutes':float(latest),'anomaly_score':score,'risk':risk,'explanation':'An unusual change is not proof of harm. Consider a supportive conversation.','limitations':'Based only on daily totals; context and activity quality are not measured.'}
