"""The 'Why was I wrong?' button: Finn explains a round the player missed (why_wrong.py, app.why_wrong)."""
import pytest

import app as app_module
from conftest import answers, play_quiz
from models import QuizSession
from translations import translate
from why_wrong import fake_of, missed_round

FACTS = [('True A', True), ('Fake', False), ('True B', True)]


@pytest.mark.parametrize('row, explained', [
    ({'facts': FACTS, 'picked': 'True A', 'correct': False, 'timed_out': False}, True),
    ({'facts': FACTS, 'picked': 'Fake', 'correct': True, 'timed_out': False}, False),   # got it right
    ({'facts': FACTS, 'picked': None, 'correct': False, 'timed_out': True}, False),     # time ran out: no pick
    ({'facts': FACTS, 'picked': None, 'correct': False, 'timed_out': False}, False),    # not answered
])
def test_only_rounds_with_a_wrong_pick_are_explained(row, explained):
    assert (missed_round([row], 0) is row) is explained


def test_rounds_outside_the_review_are_not_explained():
    row = {'facts': FACTS, 'picked': 'True A'}
    assert missed_round([row], 1) is None and missed_round([row], -1) is None and missed_round([], 0) is None
    assert fake_of(row) == 'Fake'


@pytest.fixture
def finn(monkeypatch):
    calls = []

    def explain(topic, facts, picked, fake, explanation, quote, language='English'):
        calls.append({'picked': picked, 'fake': fake, 'language': language})
        return 'Your pick was true. The fake changed the number.'
    monkeypatch.setattr(app_module, 'explain_mistake', explain)
    return calls


def played(client, right=1, total=3, language=None):
    play_quiz(client, answers(right, total))  # Starts the quiz in English, which also sets the session's language
    if language:
        with client.session_transaction() as sess:
            sess['language'] = language
    return QuizSession.query.one()


def test_finn_explains_a_missed_round(login, app_ctx, finn):
    client = login('Player')
    quiz = played(client, language='de')  # Round 1 right, rounds 2 and 3 missed
    response = client.post(f'/review/{quiz.id}/why/1')
    assert response.get_json() == {'answer': 'Your pick was true. The fake changed the number.'}
    assert finn == [{'picked': 'R1 true A', 'fake': 'R1 FAKE', 'language': 'Deutsch (German)'}]


def test_right_rounds_and_other_players_quizzes_get_no_answer(login, app_ctx, finn):
    quiz = played(login('Player'))
    assert login('Player', create=False).post(f'/review/{quiz.id}/why/0').status_code == 404  # Round 1 was right
    assert login('Other').post(f'/review/{quiz.id}/why/1').status_code == 404
    assert finn == []


def test_too_many_questions_wait(login, app_ctx, finn, monkeypatch):
    monkeypatch.setitem(app_module.RATE_LIMITS, 'why', (1, app_module.timedelta(hours=1)))
    client = login('Player')
    quiz = played(client)
    assert client.post(f'/review/{quiz.id}/why/1').status_code == 200
    assert client.post(f'/review/{quiz.id}/why/2').status_code == 429


def test_a_failure_gets_a_translated_message(login, app_ctx, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError('upstream says no')
    monkeypatch.setattr(app_module, 'explain_mistake', broken)
    client = login('Player')
    quiz = played(client, language='fr')
    response = client.post(f'/review/{quiz.id}/why/1')
    assert response.status_code == 503
    assert response.get_json()['error'] == translate("Finn couldn't answer right now. Please try again in a moment.", 'fr')


def test_the_button_shows_on_missed_rounds_only(login, app_ctx):
    client = login('Player')
    html = play_quiz(client, answers(1, 3))
    quiz = QuizSession.query.one()
    assert f'data-why-url="/review/{quiz.id}/why/1"' in html and f'data-why-url="/review/{quiz.id}/why/2"' in html
    assert f'/review/{quiz.id}/why/0"' not in html and 'Why was I wrong?' in html
    assert 'data-why-url' in client.get(f'/review/{quiz.id}').get_data(as_text=True)
