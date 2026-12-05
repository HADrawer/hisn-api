"""Fixed fictional values only. Never accept or infer real device records."""
from datetime import date, timedelta
import re


def history_fixture(index: int):
    if not isinstance(index, int) or not 0 <= index < 60:
        raise ValueError('Invalid fixture index')
    if index < 40:
        minutes = 60 + (index % 7) * 5
        scenario = 'nighttime_example' if index % 10 == 0 else 'normal'
    elif index < 59:
        minutes = 95 + (index - 40) * 3
        scenario = 'gradual_increase'
    else:
        minutes, scenario = 360, 'spike'
    return {'batch_id':f'synthetic-history-v1-{index:02}',
            'day':date(2020, 2, 1) + timedelta(days=index), 'minutes':minutes,
            'night_minutes':30 if scenario == 'nighttime_example' else 0,
            'scenario':scenario}


def fixture_for_batch(batch_id: str):
    fixed = {'synthetic-batch-1':(date(2020, 1, 1), 42), 'synthetic-batch-2':(date(2020, 1, 2), 84)}
    if batch_id in fixed:
        return fixed[batch_id]
    match = re.fullmatch(r'synthetic-history-v1-(\d{2})', batch_id)
    if not match or int(match.group(1)) >= 60:
        return None
    row = history_fixture(int(match.group(1)))
    return row['day'], row['minutes']


def evaluate_history():
    """Rolling fictional evaluation; no claims about clinical performance."""
    from analysis import summarize_history
    rows = [history_fixture(i) for i in range(60)]
    groups = {}
    for index in range(14, len(rows)):
        result = summarize_history([(r['day'], r['minutes']) for r in rows[:index + 1]])
        group = groups.setdefault(rows[index]['scenario'], {'days':0, 'model_flagged':0, 'rule_flagged':0})
        group['days'] += 1
        group['model_flagged'] += int(result['model']['risk'] != 'low')
        group['rule_flagged'] += int(result['rule_indicator'] != 'low')
    return {'synthetic':True, 'scenarios':groups,
            'limitations':'Illustrative fictional labels are not evidence of harm; nighttime labels are not separately analyzed.'}
