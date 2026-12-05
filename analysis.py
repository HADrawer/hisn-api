from sklearn.ensemble import IsolationForest
import numpy as np
from datetime import date, timedelta
from math import isfinite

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


def summarize_history(history):
    """Explain synthetic daily usage; missing days are never silently treated as zero."""
    values = sorted(history, key=lambda item: item[0])
    days = set()
    for day, minutes in values:
        if not isinstance(day, date) or day in days or not isinstance(minutes, (int, float)) or not isfinite(minutes) or minutes < 0:
            raise ValueError('Invalid daily usage history')
        days.add(day)
    if len(values) < 15:
        return {'status':'insufficient_data', 'minimum_days':15}
    if any(values[i][0] != values[i - 1][0] + timedelta(days=1) for i in range(1, len(values))):
        return {'status':'incomplete_history', 'minimum_days':15}
    durations = [float(minutes) for _, minutes in values]
    current = sum(durations[-7:]) / 7
    previous = sum(durations[-14:-7]) / 7
    change = None if previous == 0 else (current - previous) / previous * 100
    model = analyze_daily(durations)
    trend_level = 'high' if change is not None and change >= 100 else 'medium' if change is not None and change >= 50 else 'low'
    levels = ('low', 'medium', 'high')
    indicator = max((trend_level, model['risk']), key=levels.index)
    return {'status':'ready', 'current_week_daily_average':round(current, 1),
            'previous_week_daily_average':round(previous, 1),
            'weekly_change_percent':round(change, 1) if change is not None else None,
            'indicator':indicator, 'rule_indicator':trend_level, 'model':model,
            'guidance':'Consider a supportive conversation about digital routines.',
            'limitations':'Usage indicators are not proof of harm and do not measure context or content.'}
