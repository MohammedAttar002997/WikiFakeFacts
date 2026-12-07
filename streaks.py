"""Daily play streaks with streak freezes. Pure (no Flask, no database): worked out from the days a player finished a
quiz, so nothing is stored and tests call it directly.

The rule:
- Every 7 days played in a row earns a streak freeze; a player holds at most MAX_FREEZES.
- When a player misses days, held freezes cover them one freeze per missed day, and the streak goes on. A frozen day
  keeps the streak alive but doesn't add to it.
- Without enough freezes the streak breaks (the freezes still held are kept for the next one).
- Today never counts as missed: the streak is still alive while the player can play today.
"""
from collections import namedtuple
from datetime import timedelta

FREEZE_EVERY = 7   # Days played in a row that earn a freeze
MAX_FREEZES = 2

Streak = namedtuple('Streak', 'current best freezes frozen_days')
# current: days played in the streak that's still alive (0 when broken)
# best: the longest streak ever, in days played
# freezes: freezes held right now
# frozen_days: the days a freeze saved in the current streak, oldest first


def streak_status(play_dates, today, max_freezes=MAX_FREEZES):
    """The rule above; `max_freezes` is how many the player can hold (plans.MAX_FREEZES: more on Plus)."""
    days = sorted(set(play_dates))
    held = run = best = 0
    frozen = []
    previous = None
    for day in days:
        missed = (day - previous).days - 1 if previous else None
        if missed is None or missed > held:
            run, frozen = 1, []          # The first day, or a gap the freezes can't cover
        else:
            held -= missed
            frozen += [previous + timedelta(days=i) for i in range(1, missed + 1)]
            run += 1
        if run % FREEZE_EVERY == 0:
            held = min(held + 1, max_freezes)
        best = max(best, run)
        previous = day
    if not days:
        return Streak(0, 0, 0, [])
    missed_now = (today - days[-1]).days - 1  # Full days missed since the last play, not counting today
    if missed_now <= 0:
        return Streak(run, best, held, frozen)
    if missed_now <= held:
        frozen += [days[-1] + timedelta(days=i) for i in range(1, missed_now + 1)]
        return Streak(run, best, held - missed_now, frozen)
    return Streak(0, best, held, [])
