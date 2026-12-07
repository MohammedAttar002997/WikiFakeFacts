"""Badges and daily play streaks, worked out from a player's finished quizzes."""

from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from default_text import TOPICS
from models import db, utcnow, PlayerFake, Score, QuizSession, UserBadge
from streaks import streak_status
import packs
import plans

TOPIC_CATEGORY = {topic: category for category, topics in TOPICS.items() for topic in topics}

# Shown in this order on My Progress
BADGES = [
    {'key': 'first_quiz', 'icon': '🎯', 'name': 'First steps', 'description': 'Finish your first quiz.'},
    {'key': 'quiz_10', 'icon': '🧠', 'name': 'Quiz regular', 'description': 'Finish 10 quizzes.'},
    {'key': 'quiz_50', 'icon': '🏛️', 'name': 'Fact-checker', 'description': 'Finish 50 quizzes.'},
    {'key': 'perfect', 'icon': '💯', 'name': 'Perfect round', 'description': 'Spot every fake in a quiz of 5 or more rounds.'},
    {'key': 'hard_ace', 'icon': '⚡', 'name': 'Sharp mind', 'description': 'Score 80% or more on a Hard quiz.'},
    {'key': 'streak_3', 'icon': '🔥', 'name': 'On a roll', 'description': 'Play 3 days in a row.'},
    {'key': 'streak_7', 'icon': '📆', 'name': 'Week warrior', 'description': 'Play 7 days in a row.'},
    {'key': 'explorer', 'icon': '🧭', 'name': 'Explorer', 'description': 'Play a quiz in every category.'},
    {'key': 'daily', 'icon': '🌅', 'name': 'Daily player', 'description': 'Finish a daily challenge.'},
    {'key': 'event', 'icon': '🎪', 'name': 'Event regular', 'description': 'Finish 3 quizzes of one weekly event.'},
    {'key': 'custom', 'icon': '📄', 'name': 'Bring your own', 'description': 'Finish a quiz made from your own content.'},
    {'key': 'comeback', 'icon': '📈', 'name': 'Comeback', 'description': 'Score 80% or more on a topic where you once scored under 50%.'},
    {'key': 'fake_writer', 'icon': '✍️', 'name': 'Fake writer', 'description': 'Share your first player fake.'},
    {'key': 'master_faker', 'icon': '🎭', 'name': 'Master faker', 'description': 'Fool 10 players with your fakes.'},
    {'key': 'pack_master', 'icon': '📚', 'name': 'Pack master', 'description': 'Play every topic of a topic pack.'},
]
MASTER_FAKER_FOOLED = 10  # Players fooled, over all of a player's fakes
BADGES_BY_KEY = {b['key']: b for b in BADGES}


def compute_streaks(play_dates, today=None, max_freezes=plans.MAX_FREEZES[plans.FREE]):
    """(current, best) runs of days with at least one finished quiz. Streak freezes (streaks.py) cover missed days,
    so a run goes on over a day a freeze saved; the current streak is alive while the player can still play today."""
    status = streak_status(play_dates, today or utcnow().date(), max_freezes)
    return status.current, status.best


def earned_badge_keys(scores, daily_completed, today=None, most_event_quizzes=0, fakes_written=0, players_fooled=0,
                      own_content_topics=None):
    """Every badge the given scores qualify for. `scores` must be oldest first; `most_event_quizzes` is the most
    quizzes the player has finished in any one weekly event; `fakes_written` and `players_fooled` count the
    player's public player fakes and how many players those fooled in all; `own_content_topics` are the topics of
    quizzes made from the player's own uploads (when not given, any topic outside the built-in list counts, as it
    did before players could type any Wikipedia topic)."""
    earned = set()
    if fakes_written:
        earned.add('fake_writer')
    if players_fooled >= MASTER_FAKER_FOOLED:
        earned.add('master_faker')
    if not scores:
        return earned
    earned.add('first_quiz')
    if len(scores) >= 10:
        earned.add('quiz_10')
    if len(scores) >= 50:
        earned.add('quiz_50')
    if any(s.total_questions >= 5 and s.score == s.total_questions for s in scores):
        earned.add('perfect')
    if any(s.difficulty.startswith('Hard') and s.percentage >= 80 for s in scores):
        earned.add('hard_ace')

    _, best = compute_streaks([s.timestamp.date() for s in scores], today)
    if best >= 3:
        earned.add('streak_3')
    if best >= 7:
        earned.add('streak_7')

    if {TOPIC_CATEGORY[s.topic] for s in scores if s.topic in TOPIC_CATEGORY} >= set(TOPICS):
        earned.add('explorer')
    if daily_completed:
        earned.add('daily')
    if packs.finished_any({s.topic for s in scores}):
        earned.add('pack_master')
    if most_event_quizzes >= 3:
        earned.add('event')
    if own_content_topics is None:
        own_content_topics = {s.topic for s in scores if s.topic not in TOPIC_CATEGORY}
    if any(s.topic in own_content_topics for s in scores):
        earned.add('custom')

    struggled = set()
    for s in scores:
        if s.topic in struggled and s.percentage >= 80:
            earned.add('comeback')
            break
        if s.percentage < 50:
            struggled.add(s.topic)
    return earned


def award_badges(user):
    """Save any badges the player newly qualifies for and return their definitions."""
    scores = Score.query.filter_by(user_id=user.id).order_by(Score.timestamp, Score.id).all()
    daily_completed = QuizSession.query.filter(QuizSession.user_id == user.id, QuizSession.is_completed.is_(True),
                                               QuizSession.daily_challenge_id.isnot(None)).first() is not None
    event_counts = (db.session.query(func.count(QuizSession.id))
                    .filter(QuizSession.user_id == user.id, QuizSession.is_completed.is_(True),
                            QuizSession.event_week.isnot(None))
                    .group_by(QuizSession.event_week).all())
    most_event_quizzes = max((count for (count,) in event_counts), default=0)
    fakes_written, players_fooled = (db.session.query(func.count(PlayerFake.id), func.coalesce(func.sum(PlayerFake.fooled), 0))
                                     .filter(PlayerFake.user_id == user.id, PlayerFake.status.is_(None)).one())
    # Quizzes from uploads have no Wikipedia article; a topic typed on the setup page does
    own_content_topics = {topic for (topic,) in db.session.query(QuizSession.topic).filter(
        QuizSession.user_id == user.id, QuizSession.is_completed.is_(True), QuizSession.source_url.is_(None))
        if topic not in TOPIC_CATEGORY}
    have = {b.badge for b in UserBadge.query.filter_by(user_id=user.id)}
    earned = earned_badge_keys(scores, daily_completed, most_event_quizzes=most_event_quizzes,
                               fakes_written=fakes_written, players_fooled=players_fooled,
                               own_content_topics=own_content_topics)
    new_keys = [b['key'] for b in BADGES if b['key'] in earned - have]
    if not new_keys:
        return []
    for key in new_keys:
        db.session.add(UserBadge(user_id=user.id, badge=key))
    try:
        db.session.commit()
    except IntegrityError:
        # Already awarded by a parallel request
        db.session.rollback()
        return []
    return [BADGES_BY_KEY[key] for key in new_keys]


def player_streak_status(user):
    """The player's full streak status (streaks.Streak): current, best, freezes held and the days they saved."""
    timestamps = [t for (t,) in db.session.query(Score.timestamp).filter_by(user_id=user.id)]
    plan = plans.plan_of(user.plus_until, utcnow())
    return streak_status([t.date() for t in timestamps if t], utcnow().date(), plans.max_freezes(plan))


def player_streaks(user):
    """(current, best) streaks for a player."""
    status = player_streak_status(user)
    return status.current, status.best
