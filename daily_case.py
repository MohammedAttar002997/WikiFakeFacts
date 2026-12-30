"""Rules of the daily case (/case): three suspects each state a fact, one of them lies, and the player has a few
questions to find out who. Plain functions, no database; the pages are in views/case.py, the AI in case_ai.py."""
from datetime import date as day, timedelta

QUESTIONS = 3
MAX_QUESTION = 200  # Characters
DAYS_AHEAD = 2  # Cases are ready this many days before their date, so a bad day for the AI is never noticed
NO_REPEAT_DAYS = 45  # A topic doesn't come back sooner
RUN_SECONDS = 100  # The timer starts no new try after this
TRIES_AT_ONCE = 4
MAX_TRIES = 12  # … or after this many (about half of the tries pass every check)
ASK_SECONDS = 60  # How long an unfinished question blocks the next one, should its request die
ARCHIVE_DAYS = 60  # Earlier cases stay playable this long
KEEP_TALK_DAYS = 7  # Then the typed questions are forgotten; who caught the liar is kept


def shift(date, days):
    """A YYYY-MM-DD date moved by some days."""
    return (day.fromisoformat(date) + timedelta(days=days)).isoformat()


def dates_wanted(today):
    return [shift(today, n) for n in range(DAYS_AHEAD + 1)]


def earlier_dates(today):
    """The dates whose cases can still be played, newest first (without today)."""
    return [shift(today, -n) for n in range(1, ARCHIVE_DAYS + 1)]


def topics_to_try(topics, recent, today_quiz_topics):
    """Topics a new case may be about: not used lately, and not a daily challenge of the coming days."""
    avoid = {*recent, *today_quiz_topics}
    return sorted(t for t in topics if t not in avoid) or sorted(topics)


def clean_question(text):
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in str(text or '')).split())[:MAX_QUESTION]


def with_suspect(talk, suspect):
    """[[question, answer]] of one suspect, from a play's [[suspect, question, answer]]."""
    return [[question, answer] for who, question, answer in talk if who == suspect]


def streak(caught_dates, today):
    """Days in a row, up to today (or yesterday, when today's case is still open), on which the liar was caught."""
    current, n = today if today in caught_dates else shift(today, -1), 0
    while current in caught_dates:
        current, n = shift(current, -1), n + 1
    return n
