"""Shared fixtures. Tests run against a throwaway SQLite database built by the real migrations, and every AI or
network call is stubbed, so the suite is free and offline."""
import os
import sys
import tempfile

import pytest
from sqlalchemy import event

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

# Must be set before the app is imported: the database URL is read at import time
_db_dir = tempfile.mkdtemp(prefix='wikifakefacts-tests-')
os.environ['DATABASE_URL'] = 'sqlite:///' + os.path.join(_db_dir, 'test.sqlite').replace('\\', '/')

import app as app_module  # noqa: E402
from app import app as flask_app, db, init_database  # noqa: E402
from data import AIAnalysis, GeneratedQuiz, wikipedia_url  # noqa: E402
from models import User  # noqa: E402

# Tests post forms directly, so CSRF checks are off here; test_csrf.py turns them back on
# Custom quizzes are closed by default (CUSTOM_QUIZ); the tests cover the feature, and test_custom_quiz_closed.py the rest
flask_app.config.update(TESTING=True, WTF_CSRF_ENABLED=False, CUSTOM_QUIZ='open')
with flask_app.app_context():
    init_database()


def fake_quiz(n, topic, difficulty, language, custom_content=None):
    """n rounds where 'R{i} FAKE' is the fake fact; mirrors get_ai_response's return value."""
    rounds = [{f'R{i} true A': True, f'R{i} FAKE': False, f'R{i} true B': True, f'R{i} true C': True} for i in range(n)]
    return GeneratedQuiz(rounds=rounds, source='Stub', topic='Stub Topic',
                         explanations=[f'Why round {i} is fake.' for i in range(n)],
                         quotes=[f'Quote proving round {i}.' for i in range(n)],
                         source_url=None if custom_content else wikipedia_url(topic))


def fake_analysis(history_json, language):
    return AIAnalysis(overall_summary=f'Summary in {language}', strongest_area='Strong', weakest_area='Weak',
                      learning_path=['Step one'], topic_insights=[])


class AIStub:
    """Records calls and lets a test swap behaviour (e.g. make the analysis fail)."""

    def __init__(self):
        self.quiz_calls = []
        self.analysis_calls = []
        self.analysis_error = None

    def quiz(self, n, topic, difficulty, language, custom_content=None):
        self.quiz_calls.append({'n': n, 'topic': topic, 'difficulty': difficulty, 'language': language,
                                'custom_content': custom_content})
        return fake_quiz(n, topic, difficulty, language, custom_content)

    def analysis(self, history_json, language):
        if self.analysis_error:
            raise self.analysis_error
        self.analysis_calls.append(language)
        return fake_analysis(history_json, language)


@pytest.fixture(autouse=True)
def ai(monkeypatch):
    stub = AIStub()
    monkeypatch.setattr(app_module, 'get_ai_response', stub.quiz)
    monkeypatch.setattr(app_module, 'get_ai_analysis', stub.analysis)
    monkeypatch.setattr(app_module, 'extract_text_from_url', lambda url: 'Volcanoes erupt magma. ' * 60)
    # "Any topic" asks Wikipedia; in tests nothing resolves unless a test says so (test_any_topic.py)
    monkeypatch.setattr(app_module, 'resolve_topic', lambda title: None)
    monkeypatch.setattr(app_module, 'suggest_topics', lambda query: [])
    monkeypatch.setattr(app_module, 'check_topic_audience', lambda title: 'children')
    return stub


@pytest.fixture(autouse=True)
def clean_db():
    """Empty every table (keeping the migration version) so each test starts fresh."""
    yield
    with flask_app.app_context():
        db.session.remove()
        with db.engine.begin() as conn:
            for table in reversed(db.metadata.sorted_tables):
                conn.execute(table.delete())
    app_module.forget_home_numbers()
    app_module.topic_views._rounds_cache.update(at=0.0, topics=None)  # Remembered between requests


@pytest.fixture
def app():
    return flask_app


@pytest.fixture
def app_ctx():
    with flask_app.app_context():
        yield


@pytest.fixture
def queries(app_ctx):
    """Every SQL statement run, so a test can say a page left the database alone."""
    ran = []

    def note(_conn, _cursor, statement, *_rest):
        ran.append(statement)
    event.listen(db.engine, 'before_cursor_execute', note)
    yield ran
    event.remove(db.engine, 'before_cursor_execute', note)


@pytest.fixture
def make_user():
    def make(name='Tester'):
        with flask_app.app_context():
            user = User(username=name)
            db.session.add(user)
            db.session.commit()
            return user.id
    return make


@pytest.fixture
def login(make_user):
    """A test client signed in as `name` (created if needed), with an interface language."""
    def make(name='Tester', language='en', create=True):
        if create:
            with flask_app.app_context():
                if not User.query.filter_by(username=name).first():
                    make_user(name)
        client = flask_app.test_client()
        sign_in_as(client, name)
        with client.session_transaction() as sess:
            sess['language'] = language
        return client
    return make


def sign_in_as(client, name):
    """Sign `client` in as the player called `name`, the way /setup does (needed again after their PIN changes)."""
    with flask_app.app_context():
        user = User.query.filter_by(username=name).one()
        user_id, token = user.id, app_module.pin_token(user)
    with client.session_transaction() as sess:
        sess['user_id'] = user_id
        sess['pin_token'] = token


def play_quiz(client, picks, category='1', length='1', difficulty='2'):
    """Start a normal quiz and answer it with `picks` (statements); returns the results page HTML."""
    client.post('/start_quiz', data={'category': category, 'length': length, 'difficulty': difficulty,
                                     'language': 'en'})
    for pick in picks:
        client.post('/quiz', data={'option': pick})
    return client.get('/results').get_data(as_text=True)


def answers(right, total):
    """Picks that get the first `right` of `total` rounds correct."""
    return [f'R{i} FAKE' if i < right else f'R{i} true A' for i in range(total)]


def signed_in_name(client):
    """Name of the player `client` is signed in as, or None (resolving the session the way the app does)."""
    with client.session_transaction() as sess:
        user_id, token = sess.get('user_id'), sess.get('pin_token')
    if user_id is None:
        return None
    with flask_app.app_context():
        user = db.session.get(User, user_id)
        return user.username if user and app_module.pin_token(user) == token else None
