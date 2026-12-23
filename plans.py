"""Free and Plus: what each plan allows. Pure (no Flask, no database), so tests call it directly; app.py counts the
uses (in RateLimit, under 'quota:' keys) and asks here whether one more is allowed.

Plus is a date on the player (User.plus_until): Plus until then, free before it's set and after it has passed. For
now the owner switches it on by hand on /admin; payments come later. Paying never changes a score, a rating or a
league: only things that cost an AI call each time, longer quizzes and comfort features.
"""
from datetime import timedelta

FREE, PLUS = 'free', 'plus'

# Uses allowed on the free plan per window; Plus has no limit on these. Each one costs an AI call.
QUOTAS = {
    'custom': (3, timedelta(days=30)),   # Quizzes made from the player's own files, links or text
    'why': (5, timedelta(days=1)),       # "Why was I wrong?" answers from Finn
    'coach': (1, timedelta(days=1)),     # Fresh AI coach analyses on My Progress
}
PLUS_ONLY = {'long'}                     # 10-round quizzes: twice the AI work of a 5-round one
LONG_LENGTH = '3'                        # The setup form's id for "Long (10 rounds)"
MAX_FREEZES = {FREE: 2, PLUS: 5}         # Streak freezes a player can hold (streaks.py)


# Who can make custom quizzes (the CUSTOM_QUIZ setting): nobody yet, Plus players, or everyone (free within QUOTAS)
CUSTOM_MODES = ('soon', 'plus', 'open')


def custom_mode(setting):
    """The CUSTOM_QUIZ setting as one of CUSTOM_MODES; missing or misspelled keeps the feature closed."""
    setting = (setting or '').strip().lower()
    return setting if setting in CUSTOM_MODES else 'soon'


def custom_access(mode, plan):
    """'open' when a player on `plan` can make custom quizzes, otherwise why not: 'soon' or 'plus'."""
    return 'open' if mode == 'plus' and plan == PLUS else mode


def plan_of(plus_until, now):
    """FREE or PLUS for a player whose Plus runs until `plus_until` (None: never had it)."""
    return PLUS if plus_until and plus_until > now else FREE


def limit(plan, feature):
    """(uses, window) allowed on `plan`, or None when there is no limit."""
    return QUOTAS.get(feature) if plan == FREE else None


def left(plan, feature, used):
    """Uses left in the current window, or None when there is no limit."""
    quota = limit(plan, feature)
    return None if quota is None else max(quota[0] - used, 0)


def may_use(plan, feature, used=0):
    """Whether the player may use `feature` once more, having used it `used` times in the current window."""
    if feature in PLUS_ONLY:
        return plan == PLUS
    remaining = left(plan, feature, used)
    return remaining is None or remaining > 0


def max_freezes(plan):
    return MAX_FREEZES[plan]
