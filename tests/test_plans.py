"""Free and Plus (plans.py): what each plan allows, and the places in the app that ask."""
from datetime import datetime, timedelta

import pytest

import app as app_module
from app import db
from conftest import answers, play_quiz
from models import QuizSession, User
from plans import FREE, PLUS, may_use, left, max_freezes, plan_of

NOW = datetime(2026, 12, 7, 12, 0)


def test_plus_runs_until_its_date():
    assert plan_of(None, NOW) == FREE
    assert plan_of(NOW + timedelta(days=1), NOW) == PLUS
    assert plan_of(NOW - timedelta(seconds=1), NOW) == FREE


@pytest.mark.parametrize('feature, used, allowed', [
    ('custom', 2, True), ('custom', 3, False), ('why', 4, True), ('why', 5, False), ('coach', 1, False),
])
def test_free_quotas(feature, used, allowed):
    assert may_use(FREE, feature, used) is allowed and may_use(PLUS, feature, 1000)


def test_long_quizzes_are_plus_only_and_plus_has_no_limits():
    assert not may_use(FREE, 'long') and may_use(PLUS, 'long')
    assert left(FREE, 'custom', 1) == 2 and left(FREE, 'custom', 9) == 0 and left(PLUS, 'custom', 9) is None
    assert (max_freezes(FREE), max_freezes(PLUS)) == (2, 5)


def give_plus(name, days=30):
    user = User.query.filter_by(username=name).one()
    user.plus_until = app_module.utcnow() + timedelta(days=days)
    db.session.commit()


def start(client, length):
    return client.post('/start_quiz', data={'category': '1', 'length': length, 'difficulty': '2', 'language': 'en'})


def test_free_players_cant_start_a_long_quiz(login, ai, app_ctx):
    client = login('Player')
    assert start(client, '3').headers['Location'] == '/setup' and ai.quiz_calls == []
    assert 'part of Plus' in client.get('/setup').get_data(as_text=True)
    give_plus('Player')
    assert start(client, '3').headers['Location'] == '/quiz' and ai.quiz_calls[0]['n'] == 10


def test_free_players_get_three_custom_quizzes(login, ai, app_ctx):
    client = login('Player')
    for _ in range(3):
        client.post('/custom_quiz', data={'text': 'Volcanoes erupt magma. ' * 60, 'length': '1', 'difficulty': '2',
                                          'language': 'en'})
    made = len(ai.quiz_calls)
    response = client.post('/custom_quiz', data={'text': 'Volcanoes erupt magma. ' * 60, 'length': '1',
                                                 'difficulty': '2', 'language': 'en'})
    assert response.headers['Location'] == '/custom_quiz' and len(ai.quiz_calls) == made == 3
    assert 'custom quizzes' in client.get('/custom_quiz').get_data(as_text=True)


def test_why_answers_stop_after_five_a_day_on_free(login, app_ctx, monkeypatch):
    monkeypatch.setattr(app_module, 'explain_mistake', lambda *args, **kwargs: 'Because.')
    client = login('Player')
    play_quiz(client, answers(0, 3))
    quiz = QuizSession.query.one()
    codes = [client.post(f'/review/{quiz.id}/why/{i % 3}').status_code for i in range(6)]
    assert codes == [200] * 5 + [402]
    give_plus('Player')
    assert client.post(f'/review/{quiz.id}/why/0').status_code == 200


def test_the_plan_page_says_which_plan_the_player_has(app, login, app_ctx):
    assert 'Plus is coming soon' in app.test_client().get('/plus').get_data(as_text=True)
    client = login('Player')
    assert 'Plus is coming soon' in client.get('/plus').get_data(as_text=True)
    give_plus('Player')
    assert 'You have Plus until' in client.get('/plus').get_data(as_text=True)


def test_plus_players_hold_more_streak_freezes(login, app_ctx):
    from badges import player_streak_status
    client = login('Player')
    user = User.query.filter_by(username='Player').one()
    # 35 days in a row earn 5 freezes; the free plan keeps 2 of them
    for days_ago in range(1, 36):
        db.session.add(app_module.Score(user_id=user.id, topic='Cat', difficulty='Medium', score=1, total_questions=3,
                                        percentage=33, timestamp=app_module.utcnow() - timedelta(days=days_ago)))
    db.session.commit()
    assert player_streak_status(user).freezes == 2
    give_plus('Player')
    assert player_streak_status(user).freezes == 5
    assert client.get('/analysis').status_code == 200


def test_account_shows_the_plan_and_what_is_left(login, app_ctx):
    html = login('Player').get('/account').get_data(as_text=True)
    assert 'Free plan' in html and '3 of 3' in html and 'href="/plus"' in html


def test_the_owner_switches_plus_on_and_off(login, app, app_ctx, monkeypatch):
    monkeypatch.setitem(app.config, 'ADMIN_USERS', 'Boss')
    login('Player')
    boss = login('Boss')
    assert boss.post('/admin/plus', data={'username': 'player', 'days': '30'}).headers['Location'].endswith('/admin')
    user = User.query.filter_by(username='Player').one()
    assert plan_of(user.plus_until, app_module.utcnow()) == PLUS
    boss.post('/admin/plus', data={'username': 'Player', 'days': '0'})
    db.session.refresh(user)
    assert user.plus_until is None
    assert login('Player', create=False).post('/admin/plus', data={'username': 'Player', 'days': '30'}).status_code == 404
