from datetime import date, timedelta
import pytest


def test_history_requires_complete_days_and_valid_values():
    from analysis import summarize_history
    start = date(2025, 1, 1)
    history = [(start + timedelta(days=i), 60) for i in range(30)]
    assert summarize_history(history[:14])['status'] == 'insufficient_data'
    assert summarize_history(history[:20] + history[21:])['status'] == 'incomplete_history'
    with pytest.raises(ValueError):
        summarize_history(history[:-1] + [(history[-1][0], -1)])


def test_synthetic_trend_combines_model_and_explainable_comparison():
    from analysis import summarize_history
    start = date(2025, 1, 1)
    history = [(start + timedelta(days=i), 120 if i >= 23 else 60) for i in range(30)]
    result = summarize_history(history)
    assert result['status'] == 'ready'
    assert result['weekly_change_percent'] == 100
    assert result['previous_week_daily_average'] == 60
    assert result['current_week_daily_average'] == 120
    assert result['model']['status'] == 'ready'
    assert result['indicator'] in ('low', 'medium', 'high')
    assert 'not proof of harm' in result['limitations']


def test_zero_baseline_is_not_misreported_as_zero_percent():
    from analysis import summarize_history
    start = date(2025, 1, 1)
    history = [(start + timedelta(days=i), 10 if i >= 23 else 0) for i in range(30)]
    assert summarize_history(history)['weekly_change_percent'] is None
