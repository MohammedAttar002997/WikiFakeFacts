"""Realistic attacks, tried against every route (read from the app's URL map, so new routes are covered by themselves):
strangers opening other players' things, forged forms, PIN guessing, and links or headers that help an attacker."""
import re
from datetime import timedelta

import pytest

import app as app_module
from app import app as flask_app, db
from conftest import answers, play_quiz, signed_in_name
from models import CustomContent, QuizSession, RateLimit

PLACEHOLDERS = {'code': 'ABC234', 'slug': 'volcano', 'category_slug': 'animals', 'action': 'end'}


def routes(method):
    """Every route that takes `method`, with made-up values in its path."""
    found = []
    for rule in flask_app.url_map.iter_rules():
        if method in rule.methods and rule.endpoint != 'static':
            path = re.sub(r'<(?:(\w+):)?(\w+)>', lambda m: '1' if m[1] == 'int' else PLACEHOLDERS.get(m[2], 'x'), rule.rule)
            found.append(path)
    return sorted(set(found))


@pytest.mark.parametrize('path', routes('GET'))
def test_no_page_breaks_for_a_visitor_and_all_send_security_headers(app, path):
    response = app.test_client().get(path)
    assert response.status_code < 500
    assert response.headers['X-Content-Type-Options'] == 'nosniff'
    policy = response.headers['Content-Security-Policy']
    if path.startswith('/embed/'):
        assert policy == 'frame-ancestors *'
    else:
        for part in ("frame-ancestors 'none'", "base-uri 'self'", "object-src 'none'", "form-action 'self'"):
            assert part in policy


@pytest.mark.parametrize('path', routes('GET'))
def test_odd_input_in_links_never_breaks_a_page(login, path):
    odd = {key: "'\"><script>alert(1)</script>\x00" for key in (
        'q', 'topic', 'period', 'category', 'difficulty', 'sort', 'page', 'tab', 'vs', 'lang', 'theme', 'd', 'r', 'pick')}
    response = login('Player').get(path, query_string=odd)
    assert response.status_code < 500
    assert b'<script>alert(1)' not in response.data


@pytest.mark.parametrize('path', routes('POST'))
def test_every_post_needs_a_csrf_token(login, path, monkeypatch):
    monkeypatch.setitem(flask_app.config, 'WTF_CSRF_ENABLED', True)
    refused = []
    monkeypatch.setattr(app_module, '_', lambda text, **kw: refused.append(text) or text)
    response = login('Player').post(path, data={'username': 'Player', 'pin': '1234', 'confirm': '1'})
    assert response.status_code in (302, 400)
    assert any("couldn't be verified" in text for text in refused)


@pytest.mark.parametrize('method, path', [(m, p) for m in ('GET', 'POST') for p in routes(m) if p.startswith('/admin')])
def test_admin_does_not_exist_for_players(login, method, path):
    assert login('Player').open(path, method=method).status_code == 404


@pytest.mark.parametrize('path', [p for p in routes('GET') if p.startswith('/cron')])
@pytest.mark.parametrize('header', [None, 'Bearer ', 'Bearer wrong', 'Bearer None'])
@pytest.mark.parametrize('secret', ['', 'right'])
def test_timers_need_the_secret(app, monkeypatch, path, header, secret):
    monkeypatch.setitem(app.config, 'CRON_SECRET', secret)
    headers = {'Authorization': header} if header else {}
    assert app.test_client().get(path, headers=headers).status_code == 401


def test_a_player_cannot_reach_another_players_things(login, app_ctx):
    owner, stranger = login('Owner'), login('Stranger')
    play_quiz(owner, answers(1, 3))
    quiz = QuizSession.query.one()
    upload = CustomContent(user_id=quiz.user_id, title='Private notes', content='secret text', content_type='text')
    db.session.add(upload)
    db.session.commit()
    quiz_id, upload_id, user_id = quiz.id, upload.id, quiz.user_id

    assert 'R0 FAKE' not in stranger.get(f'/review/{quiz_id}', follow_redirects=True).get_data(as_text=True)
    assert stranger.post(f'/review/{quiz_id}/why/1').status_code == 404
    assert stranger.get(f'/analysis/{user_id}').status_code == 302
    assert 'Private notes' not in stranger.get('/custom_quiz').get_data(as_text=True)
    stranger.post(f'/uploads/{upload_id}/delete')
    stranger.post('/custom_quiz', data={'saved_content_id': upload_id, 'length': '1', 'difficulty': '2'})
    db.session.expire_all()
    assert db.session.get(CustomContent, upload_id) is not None
    assert QuizSession.query.count() == 1


def test_one_pin_cannot_be_tried_on_every_name(app, app_ctx, monkeypatch):
    monkeypatch.setitem(app_module.RATE_LIMITS, 'pin_ip', (3, timedelta(hours=1)))
    for name in ('Ann', 'Bob', 'Cat', 'Dan'):
        app.test_client().post('/setup', data={'username': name, 'pin': '1234'})
    for name in ('Ann', 'Bob', 'Cat'):
        app.test_client().post('/setup', data={'username': name, 'pin': '0000'})
    blocked = app.test_client()
    blocked.post('/setup', data={'username': 'Dan', 'pin': '1234'})  # Even a right guess is refused now
    assert signed_in_name(blocked) is None
    elsewhere = app.test_client()
    elsewhere.post('/setup', data={'username': 'Dan', 'pin': '1234'}, environ_base={'REMOTE_ADDR': '10.0.0.9'})
    assert signed_in_name(elsewhere) == 'Dan'


def test_right_pins_do_not_use_up_the_address_limit(app, app_ctx, monkeypatch):
    """A school's players share one address."""
    monkeypatch.setitem(app_module.RATE_LIMITS, 'pin_ip', (2, timedelta(hours=1)))
    for _ in range(5):
        client = app.test_client()
        client.post('/setup', data={'username': 'Player', 'pin': '1234'})
        assert signed_in_name(client) == 'Player'
    assert RateLimit.query.filter(RateLimit.key.startswith('pin_ip:')).one().hits == 0


def test_outside_scripts_and_styles_are_pinned_to_their_content(app, login):
    """If the CDN ever served a changed file, the browser must refuse it."""
    for client, path in ((app.test_client(), '/'), (login('Arabic', language='ar'), '/leaderboard'),
                         (app.test_client(), '/embed/daily')):
        html = client.get(path).get_data(as_text=True)
        tags = re.findall(r'<(?:script|link)[^>]*cdn\.jsdelivr\.net[^>]*>', html)
        assert tags
        assert all('integrity="sha384-' in tag and 'crossorigin="anonymous"' in tag for tag in tags)
