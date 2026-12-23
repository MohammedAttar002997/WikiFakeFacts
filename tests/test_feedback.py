"""The feedback page: who can send what, limits, double clicks, and the owner's list on /admin."""
import re
from datetime import timedelta

import pytest

import app as app_module
from app import db
from models import Feedback, User
from translations import translate
from views.feedback import MAX_MESSAGE, clean_message

FORM = {'kind': 'idea', 'message': 'Please add a chess category.'}


def send(client, **changes):
    return client.post('/feedback', data={**FORM, **changes})


@pytest.fixture
def boss(login, app, monkeypatch):
    monkeypatch.setitem(app.config, 'ADMIN_USERS', 'Boss')
    return login('Boss')


def test_a_player_sends_feedback(login, app_ctx):
    client = login('Player', language='de')
    assert send(client).headers['Location'] == '/feedback'
    saved = Feedback.query.one()
    player = User.query.filter_by(username='Player').one()
    assert (saved.user_id, saved.kind, saved.message, saved.language) == (player.id, 'idea', FORM['message'], 'de')
    assert translate('Thank you! We read every message.', 'de') in client.get('/feedback').get_data(as_text=True)


def test_a_visitor_can_send_it_too(app, app_ctx):
    client = app.test_client()
    assert 'the message is anonymous' in client.get('/feedback').get_data(as_text=True)
    assert send(client).status_code == 302
    assert Feedback.query.one().user_id is None


@pytest.mark.parametrize('changes', [{'kind': ''}, {'kind': 'spam'}, {'message': ''}, {'message': '  \n hi '},
                                     {'message': '\x00\x01\x02\x03\x04\x05'}])
def test_incomplete_messages_are_refused(login, app_ctx, changes):
    response = send(login('Player'), **changes)
    assert response.status_code == 400 and Feedback.query.count() == 0


def test_what_was_typed_is_kept_when_something_is_missing(login, app_ctx):
    html = send(login('Player'), kind='', message='A <b>long</b> story').get_data(as_text=True)
    assert 'A &lt;b&gt;long&lt;/b&gt; story</textarea>' in html


def test_messages_are_cleaned_and_cut():
    assert clean_message(' a\x00b\r\nc\td ') == 'ab\nc\td'
    assert len(clean_message('x' * 5000)) == MAX_MESSAGE
    assert clean_message(None) == ''


def test_a_double_click_saves_it_once(login, app_ctx):
    client = login('Player')
    form_id = re.search(r'name="form_id" value="(\w+)"', client.get('/feedback').get_data(as_text=True))[1]
    assert [send(client, form_id=form_id).status_code for _ in range(2)] == [302, 302]
    assert Feedback.query.count() == 1
    send(client, form_id="'; drop table feedback")  # A made-up id is replaced, not trusted
    assert Feedback.query.count() == 2


def test_messages_are_limited(login, app, app_ctx, monkeypatch):
    monkeypatch.setitem(app_module.RATE_LIMITS, 'feedback', (2, timedelta(hours=1)))
    client = login('Player')
    assert [send(client).status_code for _ in range(3)] == [302, 302, 429]
    assert FORM['message'] in send(client).get_data(as_text=True)
    assert [send(app.test_client()).status_code for _ in range(3)] == [302, 302, 429]  # Visitors: by address
    assert Feedback.query.count() == 4


def test_the_owner_reads_and_ticks_off(boss, login, app_ctx):
    send(login('Player'), message='<script>alert(1)</script>')
    item = Feedback.query.one().id
    html = boss.get('/admin').get_data(as_text=True)
    assert '&lt;script&gt;alert(1)' in html and '<script>alert(1)' not in html and 'Player' in html
    assert boss.post(f'/admin/feedback/{item}/done').headers['Location'] == '/admin#feedback'
    html = boss.get('/admin').get_data(as_text=True)
    assert 'No new feedback.' in html and 'Done, newest 10' in html
    boss.post(f'/admin/feedback/{item}/reopen')
    assert db.session.get(Feedback, item).handled_at is None
    boss.post(f'/admin/feedback/{item}/delete')
    db.session.expire_all()
    assert Feedback.query.count() == 0
    assert boss.post(f'/admin/feedback/{item}/done').status_code == 404


def test_others_cannot_touch_it(boss, login, app, app_ctx):
    send(login('Player'))
    item = Feedback.query.one().id
    for client in (login('Player'), login('Stranger'), app.test_client()):
        assert [client.post(f'/admin/feedback/{item}/{a}').status_code for a in ('done', 'delete')] == [404, 404]
        assert FORM['message'] not in client.get('/feedback').get_data(as_text=True)
    assert boss.post(f'/admin/feedback/{item}/explode').status_code == 404
    db.session.expire_all()
    assert db.session.get(Feedback, item).handled_at is None


def test_a_deleted_players_messages_go_with_them(login, app, app_ctx):
    send(login('Player'))
    send(app.test_client(), message='From a visitor')
    app_module.delete_player_data(User.query.filter_by(username='Player').one())
    assert [f.message for f in Feedback.query] == ['From a visitor']


@pytest.mark.parametrize('path', ['/', '/topics', '/feedback'])
def test_every_page_links_to_it(app, path):
    assert 'href="/feedback"' in app.test_client().get(path).get_data(as_text=True)
