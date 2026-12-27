from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone

db = SQLAlchemy()


def utcnow():
    """The current UTC time without tzinfo, as stored in the database (the stdlib utcnow() is deprecated)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    pin_hash = db.Column(db.String(255), nullable=True)  # Null for players created before PINs existed
    created_at = db.Column(db.DateTime, default=utcnow)
    favorite_topic = db.Column(db.String(100), nullable=True)  # One of CATEGORIES' names, shown on the profile
    # Profile photo as a 256×256 WebP; deferred so looking up a player doesn't load the image
    avatar = db.deferred(db.Column(db.LargeBinary, nullable=True))
    avatar_updated_at = db.Column(db.DateTime, nullable=True)  # Set while there's a photo; versions its URL
    challenges_seen_at = db.Column(db.DateTime, nullable=True)  # Last visit to /challenges; newer challengers are new
    tour_done_at = db.Column(db.DateTime, nullable=True)  # Finished or skipped Finn's tour; None: show it on /setup
    finn_outfit = db.Column(db.String(100), nullable=True)  # What their Finn wears, like 'hat=navy;scarf=blue' (outfits.py)
    plus_until = db.Column(db.DateTime, nullable=True)  # Plus until then (plans.py); None or past: the free plan
    scores = db.relationship('Score', backref='user', lazy=True)

class Score(db.Model):
    # One score per quiz, however many times its last answer is sent
    __table_args__ = (db.UniqueConstraint('quiz_session_id', name='uq_score_quiz_session_id'),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False, default='Medium')
    score = db.Column(db.Integer, nullable=False)
    total_questions = db.Column(db.Integer, nullable=False)
    percentage = db.Column(db.Float, nullable=False)
    timestamp = db.Column(db.DateTime, default=utcnow)
    quiz_session_id = db.Column(db.Integer, db.ForeignKey('quiz_session.id'), nullable=True)  # For the answer review

class QuizSession(db.Model):
    # One attempt per player at each daily challenge (rows outside the daily challenge have no challenge id)
    __table_args__ = (db.UniqueConstraint('user_id', 'daily_challenge_id', name='uq_quiz_session_user_daily'),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False, default='Medium')
    questions_json = db.Column(db.Text, nullable=False) # Store the generated questions as JSON
    explanations_json = db.Column(db.Text, nullable=True)  # Why each round's fake fact is false
    quotes_json = db.Column(db.Text, nullable=True)  # Sentence of the source behind each round's answer, or null
    source_url = db.Column(db.String(500), nullable=True)  # Wikipedia article the quiz was made from
    answers_json = db.Column(db.Text, nullable=True)  # Statement the player picked in each round
    current_question_index = db.Column(db.Integer, default=0)
    score = db.Column(db.Integer, default=0)
    total_questions = db.Column(db.Integer, nullable=False)
    is_completed = db.Column(db.Boolean, default=False)
    daily_challenge_id = db.Column(db.Integer, db.ForeignKey('daily_challenge.id'), nullable=True)
    time_limit = db.Column(db.Integer, nullable=True)  # Seconds per round in timed mode, None otherwise
    round_started_at = db.Column(db.DateTime, nullable=True)  # When the current round was first shown (timed mode)
    share_code = db.Column(db.String(16), unique=True, nullable=True)  # Unguessable id for the public result link
    challenge_of_id = db.Column(db.Integer, db.ForeignKey('quiz_session.id'), nullable=True)  # Quiz this one replays
    rematch_for_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)  # Player this quiz was sent to
    event_week = db.Column(db.String(8), nullable=True, index=True)  # Weekly event it was played for, like '2026-W45'
    practice = db.Column(db.Boolean, nullable=True)  # Made of the player's earlier mistakes (practice.py); no score

class DailyChallenge(db.Model):
    """One shared quiz per day and language; every player gets the same questions."""
    __table_args__ = (db.UniqueConstraint('date', 'language'),)
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String(10), nullable=False)  # UTC date, YYYY-MM-DD
    language = db.Column(db.String(50), nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    questions_json = db.Column(db.Text, nullable=False)
    explanations_json = db.Column(db.Text, nullable=False)
    quotes_json = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    source = db.Column(db.String(50), nullable=True)
    created_at = db.Column(db.DateTime, default=utcnow)

class CustomContent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    content_type = db.Column(db.String(20), nullable=False)  # 'file' or 'url'
    source = db.Column(db.String(500), nullable=True)  # filename or URL
    created_at = db.Column(db.DateTime, default=utcnow)
    user = db.relationship('User', backref='custom_contents')

class PlayerAnalysis(db.Model):
    """Last AI analysis per player, reused until they finish another quiz or switch language."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), unique=True, nullable=False)
    language = db.Column(db.String(50), nullable=False)
    last_score_id = db.Column(db.Integer, nullable=False)  # Newest score included in the analysis
    analysis_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=utcnow)

class UserBadge(db.Model):
    """A badge a player has earned (see badges.py for the definitions)."""
    __table_args__ = (db.UniqueConstraint('user_id', 'badge'),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    badge = db.Column(db.String(50), nullable=False)
    earned_at = db.Column(db.DateTime, default=utcnow)

class PinAttempt(db.Model):
    """Wrong-PIN guesses per (lowercase) name, so the sign-in lockout survives app restarts."""
    name = db.Column(db.String(80), primary_key=True)
    failures = db.Column(db.Integer, nullable=False, default=0)
    first_failure = db.Column(db.DateTime, nullable=False, default=utcnow)

class ChatbotSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    session_id = db.Column(db.String(100), unique=True, nullable=False)
    conversation_json = db.Column(db.Text, nullable=False, default='[]')
    created_at = db.Column(db.DateTime, default=utcnow)
    updated_at = db.Column(db.DateTime, default=utcnow, onupdate=utcnow)
class RateLimit(db.Model):
    """Requests per key (like 'chat:203.0.113.9') in the current window, shared by every server instance."""
    key = db.Column(db.String(120), primary_key=True)
    hits = db.Column(db.Integer, nullable=False, default=0)
    window_start = db.Column(db.DateTime, nullable=False, default=utcnow)

class LiveMatch(db.Model):
    """A live head-to-head: two players answer the same rounds at the same time (rules in live.py). Every request
    reads the row, moves the match on to the current time and writes it back only if `version` is unchanged, so
    two requests at once can't both apply."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, nullable=False)  # Unguessable id in the invite link
    host_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    guest_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True)
    topic = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False)
    language = db.Column(db.String(50), nullable=False)
    source = db.Column(db.String(50), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    questions_json = db.Column(db.Text, nullable=False)
    explanations_json = db.Column(db.Text, nullable=False)
    quotes_json = db.Column(db.Text, nullable=True)
    state = db.Column(db.String(10), nullable=False, default='waiting')
    current_round = db.Column(db.Integer, nullable=False, default=0)
    round_started_at = db.Column(db.DateTime, nullable=True)
    answers_json = db.Column(db.Text, nullable=False, default='{"host": [], "guest": []}')
    version = db.Column(db.Integer, nullable=False, default=0)
    scores_saved = db.Column(db.Boolean, nullable=False, default=False)  # Results added to both players' stats
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class RoundReport(db.Model):
    """A player saying a round they played was wrong, with a copy of the round as they saw it (the quiz can be
    deleted later). Read with `flask reports`."""
    __table_args__ = (db.UniqueConstraint('user_id', 'quiz_session_id', 'round_index', name='uq_round_report'),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    quiz_session_id = db.Column(db.Integer, db.ForeignKey('quiz_session.id'), nullable=True)
    round_index = db.Column(db.Integer, nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    statements_json = db.Column(db.Text, nullable=False)  # {statement: is_real} of the round
    explanation = db.Column(db.Text, nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    reason = db.Column(db.String(20), nullable=False)  # 'fake_is_true', 'real_is_false' or 'other'
    comment = db.Column(db.String(300), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    status = db.Column(db.String(10), nullable=True)  # None (open), 'checked' or 'hidden', set on /admin
    fingerprint = db.Column(db.String(40), nullable=True, index=True)  # hidden_rounds.fingerprint of the round
    handled_at = db.Column(db.DateTime, nullable=True)

class HiddenRound(db.Model):
    """A round the owner hid from /admin after a report; it's never served again (rules in hidden_rounds.py)."""
    id = db.Column(db.Integer, primary_key=True)
    fingerprint = db.Column(db.String(40), unique=True, nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    statements_json = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class ReadyQuiz(db.Model):
    """A quiz made ahead of time by /cron/refill (rules in ready_pool.py), waiting for the first player who asks for
    its kind. Taken quizzes keep their row (used_at set) for a while, so the daily cap counts them."""
    __table_args__ = (db.Index('ix_ready_quiz_kind', 'category', 'difficulty', 'rounds', 'language', 'used_at'),)
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False)
    rounds = db.Column(db.Integer, nullable=False)
    language = db.Column(db.String(50), nullable=False)
    topic = db.Column(db.String(100), nullable=False)
    source = db.Column(db.String(50), nullable=True)
    source_url = db.Column(db.String(500), nullable=True)
    questions_json = db.Column(db.Text, nullable=False)
    explanations_json = db.Column(db.Text, nullable=False)
    quotes_json = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    used_at = db.Column(db.DateTime, nullable=True)  # When a player got it; None while it's in stock
    quiz_session_id = db.Column(db.Integer, db.ForeignKey('quiz_session.id'), nullable=True)  # The game it became

class QuizDemand(db.Model):
    """When each kind of quiz was last asked for on the setup page; the refill only makes kinds people play."""
    __table_args__ = (db.UniqueConstraint('category', 'difficulty', 'rounds', 'language', name='uq_quiz_demand'),)
    id = db.Column(db.Integer, primary_key=True)
    category = db.Column(db.String(50), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False)
    rounds = db.Column(db.Integer, nullable=False)
    language = db.Column(db.String(50), nullable=False)
    last_wanted = db.Column(db.DateTime, nullable=False, default=utcnow)

class PushSubscription(db.Model):
    """A device where a player switched on daily-challenge reminders (rules in reminders.py)."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    endpoint = db.Column(db.String(500), unique=True, nullable=False)  # Address at the browser's push service
    p256dh = db.Column(db.String(200), nullable=False)  # The browser's keys for encrypting the message
    auth = db.Column(db.String(100), nullable=False)
    language = db.Column(db.String(5), nullable=False)  # Interface language when it was switched on
    last_sent = db.Column(db.String(10), nullable=True)  # UTC date of the last reminder, YYYY-MM-DD
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class CronRun(db.Model):
    """When each timer (/cron/refill, /cron/daily-reminder) last called the site, so /admin can tell when one has
    stopped (health.py)."""
    name = db.Column(db.String(30), primary_key=True)
    last_run = db.Column(db.DateTime, nullable=False)
    last_result = db.Column(db.String(300), nullable=True)

class PlayerFake(db.Model):
    """A fake a player wrote for a round they played, to hide among its three true facts (player_fakes.py). Public
    in the feed (/fakes) and by link (/f/<code>) unless the owner hid it from /admin."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(16), unique=True, nullable=False)  # Unguessable id in the link
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    topic = db.Column(db.String(100), nullable=False)
    real_facts_json = db.Column(db.Text, nullable=False)  # The round's three true facts, as a JSON list
    fake = db.Column(db.String(300), nullable=False)
    correction = db.Column(db.Text, nullable=True)  # What's actually true, from the AI check
    source_url = db.Column(db.String(500), nullable=True)
    status = db.Column(db.String(10), nullable=True)  # None (public) or 'hidden'
    plays = db.Column(db.Integer, nullable=False, default=0)
    fooled = db.Column(db.Integer, nullable=False, default=0)  # Plays that picked a true fact
    reports = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)

class PlayerFakePlay(db.Model):
    """A signed-in player's answer to a player fake: one each, so plays and reports can't be repeated."""
    __table_args__ = (db.UniqueConstraint('fake_id', 'user_id', name='uq_player_fake_play'),)
    id = db.Column(db.Integer, primary_key=True)
    fake_id = db.Column(db.Integer, db.ForeignKey('player_fake.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    picked = db.Column(db.String(300), nullable=False)
    correct = db.Column(db.Boolean, nullable=False)
    reported = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class ClassRoom(db.Model):
    """A classroom game (rules in classroom.py): a teacher's quiz that students join with `code` and a nickname.
    Deleted, with its players, ROOM_HOURS after it was opened."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(8), unique=True, nullable=False)
    host_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    topic = db.Column(db.String(100), nullable=False)
    difficulty = db.Column(db.String(50), nullable=False)
    language = db.Column(db.String(50), nullable=False)
    source_url = db.Column(db.String(500), nullable=True)
    questions_json = db.Column(db.Text, nullable=False)
    explanations_json = db.Column(db.Text, nullable=False)
    state = db.Column(db.String(10), nullable=False, default='lobby')  # 'lobby', 'playing' or 'finished'
    current_round = db.Column(db.Integer, nullable=False, default=0)
    round_started_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow, index=True)
    # The setup page's choices, for "play again" (category, surprise, rounds); None for rooms from before it existed
    settings_json = db.Column(db.Text, nullable=True)
    next_code = db.Column(db.String(8), nullable=True)  # The room "play again" opened; students' pages follow it

class ClassPlayer(db.Model):
    """A student in a classroom game: just a nickname and their answers, found again by the token in their session."""
    __table_args__ = (db.UniqueConstraint('room_id', 'nickname', name='uq_class_player_nickname'),)
    id = db.Column(db.Integer, primary_key=True)
    room_id = db.Column(db.Integer, db.ForeignKey('class_room.id'), nullable=False, index=True)
    token = db.Column(db.String(32), nullable=False)
    nickname = db.Column(db.String(20), nullable=False)
    answers_json = db.Column(db.Text, nullable=False, default='{}')  # {round: {pick, ms, correct, points}}
    score = db.Column(db.Integer, nullable=False, default=0)
    joined_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class LeagueEntry(db.Model):
    """A player in a week's league (rules in leagues.py): which tier and which group of it. Made when they finish
    their first game of the week; their points are worked out from that week's scores, not stored."""
    __table_args__ = (db.UniqueConstraint('user_id', 'week', name='uq_league_entry_user_week'),
                      db.Index('ix_league_entry_group', 'week', 'tier', 'group_no'))
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    week = db.Column(db.String(8), nullable=False)  # ISO week, like '2026-W47'
    tier = db.Column(db.Integer, nullable=False, default=0)  # Index into leagues.TIERS
    group_no = db.Column(db.Integer, nullable=False, default=0)
    joined_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class Follow(db.Model):
    """One player following another (friends.py): one-way, nothing to accept."""
    __table_args__ = (db.UniqueConstraint('follower_id', 'followed_id', name='uq_follow'),)
    id = db.Column(db.Integer, primary_key=True)
    follower_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    followed_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class Feedback(db.Model):
    """A message from the feedback page (views/feedback.py), read on /admin."""
    __table_args__ = (db.UniqueConstraint('form_id', name='uq_feedback_form'),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=True, index=True)  # None: not signed in
    kind = db.Column(db.String(20), nullable=False)  # A key of views.feedback.KINDS
    message = db.Column(db.Text, nullable=False)
    language = db.Column(db.String(5), nullable=False)  # The screen's language when it was sent
    form_id = db.Column(db.String(32), nullable=False)  # Random per page view, so a double click saves it once
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    handled_at = db.Column(db.DateTime, nullable=True)  # When the owner ticked it off

class DailyCase(db.Model):
    """The case of one day (views/case.py): three suspects, one liar. Written ahead by /cron/daily-case."""
    __table_args__ = (db.UniqueConstraint('date', name='uq_daily_case_date'),)
    id = db.Column(db.Integer, primary_key=True)
    date = db.Column(db.String(10), nullable=False)  # YYYY-MM-DD (UTC)
    topic = db.Column(db.String(100), nullable=False)
    case_json = db.Column(db.Text, nullable=False)  # The case with who lies (case_ai.py), never sent to a player as is
    texts_json = db.Column(db.Text, nullable=False)  # {language: case_ai.CaseText}, what players read
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class CasePlay(db.Model):
    """A player's go at a daily case, one each."""
    __table_args__ = (db.UniqueConstraint('case_id', 'user_id', name='uq_case_play'),)
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey('daily_case.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False, index=True)
    asked = db.Column(db.Integer, nullable=False, default=0)  # Questions used
    talk_json = db.Column(db.Text, nullable=False, default='[]')  # [[suspect, question, answer]], emptied after a week
    busy_until = db.Column(db.DateTime, nullable=True)  # Set while a question is being answered
    accused = db.Column(db.Integer, nullable=True)  # The suspect accused; None while the case is open
    correct = db.Column(db.Boolean, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    finished_at = db.Column(db.DateTime, nullable=True)

class ErrorLog(db.Model):
    """Unexpected errors, kept because Vercel's own logs only last minutes. Only the newest few hundred are kept,
    and nothing about the player: just the page, the error and where in the code it happened."""
    id = db.Column(db.Integer, primary_key=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    method = db.Column(db.String(10), nullable=False)
    path = db.Column(db.String(200), nullable=False)
    error = db.Column(db.Text, nullable=False)
    traceback = db.Column(db.Text, nullable=False)

class KnowledgeChunk(db.Model):
    """A passage of a topic's saved article (knowledge_base.json) with its embedding, for the fallback search when
    Wikipedia is down. Filled by rag_indexer.py."""
    id = db.Column(db.Integer, primary_key=True)  # Article order within a topic
    topic = db.Column(db.String(100), nullable=False, index=True)
    model = db.Column(db.String(100), nullable=False)  # Searches only use chunks embedded with the current model
    content = db.Column(db.Text, nullable=False)
    embedding = db.Column(db.LargeBinary, nullable=False)  # float32 vector
