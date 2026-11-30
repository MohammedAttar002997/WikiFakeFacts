"""Streak freezes (streaks.py): earned every 7 days played in a row, used up one per missed day."""
from datetime import date, timedelta

from conftest import answers, play_quiz
from streaks import MAX_FREEZES, streak_status

TODAY = date(2026, 12, 1)


def ago(*days):
    return [TODAY - timedelta(days=d) for d in days]


def test_seven_days_in_a_row_earn_a_freeze():
    assert streak_status(ago(*range(6)), TODAY).freezes == 0
    status = streak_status(ago(*range(7)), TODAY)
    assert (status.current, status.freezes) == (7, 1)


def test_a_freeze_covers_a_missed_day_and_is_used_up():
    # Played 7 days in a row (days 9..3 ago), missed day 2 ago, played yesterday
    status = streak_status(ago(*range(3, 10), 1), TODAY)
    assert status.current == 8 and status.freezes == 0  # the frozen day keeps the streak but doesn't count
    assert status.frozen_days == ago(2)


def test_without_a_freeze_a_missed_day_breaks_the_streak():
    status = streak_status(ago(*range(3, 9), 1), TODAY)  # Only 6 days in a row: no freeze yet
    assert (status.current, status.best, status.frozen_days) == (1, 6, [])


def test_two_missed_days_need_two_freezes():
    fourteen = list(range(4, 18))  # 14 days in a row: two freezes
    status = streak_status(ago(*fourteen, 1), TODAY)
    assert status.current == 15 and status.freezes == 0 and status.frozen_days == ago(3, 2)
    status = streak_status(ago(*range(5, 12), 1), TODAY)  # 7 days: one freeze, but three days missed
    assert status.current == 1


def test_freezes_are_capped():
    assert streak_status(ago(*range(30)), TODAY).freezes == MAX_FREEZES


def test_days_missed_up_to_today_use_freezes_but_today_never_counts_as_missed():
    status = streak_status(ago(*range(2, 9)), TODAY)  # Last played 2 days ago; yesterday is missed
    assert status.current == 7 and status.freezes == 0 and status.frozen_days == ago(1)
    status = streak_status(ago(*range(1, 7)), TODAY)  # Last played yesterday: alive, nothing frozen
    assert status.current == 6 and status.frozen_days == []


def test_my_progress_shows_the_freezes(login, app_ctx):
    client = login('Player')
    play_quiz(client, answers(1, 3))
    html = client.get('/analysis').get_data(as_text=True)
    assert '0 streak freezes' in html and 'Play 7 days in a row to earn a streak freeze' in html
