"""Custom quizzes while they're closed (the CUSTOM_QUIZ setting: soon, plus or open)."""
from datetime import timedelta

import pytest

import app as app_module
import plans
from app import db
from models import CustomContent, QuizSession, User
from views import help_chat

FORM = {'length': '1', 'difficulty': '2', 'language': 'en', 'text': 'Volcanoes erupt magma. ' * 60}


@pytest.fixture
def mode(app, monkeypatch):
    return lambda value: monkeypatch.setitem(app.config, 'CUSTOM_QUIZ', value)


def give_plus(name):
    User.query.filter_by(username=name).one().plus_until = app_module.utcnow() + timedelta(days=30)
    db.session.commit()


def test_the_setting_stays_closed_when_missing_or_misspelled():
    assert [plans.custom_mode(s) for s in (None, '', 'opne', ' Plus ', 'OPEN')] == ['soon', 'soon', 'soon', 'plus', 'open']


@pytest.mark.parametrize('setting, free, plus', [('soon', 'soon', 'soon'), ('plus', 'plus', 'open'), ('open', 'open', 'open')])
def test_who_can_make_custom_quizzes(setting, free, plus):
    assert (plans.custom_access(setting, plans.FREE), plans.custom_access(setting, plans.PLUS)) == (free, plus)


def test_soon_covers_the_page_and_refuses_everyone(login, app_ctx, ai, mode):
    mode('soon')
    client = login('Player')
    give_plus('Player')
    html = client.get('/custom_quiz').get_data(as_text=True)
    assert 'Custom quizzes are on their way' in html and 'id="customQuizForm" inert' in html
    # A form sent anyway (an old tab, or the overlay removed by hand) makes nothing
    assert client.post('/custom_quiz', data=FORM).headers['Location'] == '/custom_quiz'
    assert ai.quiz_calls == [] and QuizSession.query.count() == CustomContent.query.count() == 0


def test_plus_mode_lets_plus_players_in_and_shows_others_the_way(login, app_ctx, ai, mode):
    mode('plus')
    client = login('Player')
    html = client.get('/custom_quiz').get_data(as_text=True)
    assert 'Custom quizzes are part of Plus' in html and 'href="/plus"' in html
    client.post('/custom_quiz', data=FORM)
    assert ai.quiz_calls == []
    give_plus('Player')
    assert 'class="soon"' not in client.get('/custom_quiz').get_data(as_text=True)
    assert client.post('/custom_quiz', data=FORM).headers['Location'] == '/quiz' and len(ai.quiz_calls) == 1


def test_open_has_no_overlay(login):
    html = login('Player').get('/custom_quiz').get_data(as_text=True)
    assert 'class="soon"' not in html and ' inert' not in html


def test_visitors_are_still_sent_home(app, mode):
    mode('soon')
    client = app.test_client()
    assert client.get('/custom_quiz').headers['Location'] == client.post('/custom_quiz', data=FORM).headers['Location'] == '/'


def test_earlier_uploads_can_still_be_deleted(login, app_ctx, mode):
    mode('soon')
    client = login('Owner')
    owner = User.query.filter_by(username='Owner').one()
    db.session.add(CustomContent(user_id=owner.id, title='Old notes', content='x', content_type='text'))
    db.session.commit()
    upload_id = CustomContent.query.one().id
    html = client.get('/custom_quiz').get_data(as_text=True)
    assert html.count('Old notes</span>') == 1 and f'/uploads/{upload_id}/delete' in html
    assert 'Old notes' not in login('Other').get('/custom_quiz').get_data(as_text=True)
    client.post(f'/uploads/{upload_id}/delete')
    html = client.get('/custom_quiz').get_data(as_text=True)
    assert CustomContent.query.count() == 0 and 'savedUploads' not in html


def test_other_pages_dont_promise_it(login, app, mode):
    mode('soon')
    client = login('Player')
    assert 'Upload file or URL' not in client.get('/setup').get_data(as_text=True)
    assert 'upload your own document' not in client.get('/').get_data(as_text=True)
    plus = client.get('/plus').get_data(as_text=True)
    assert '3 a month' not in plus and 'Coming soon' in plus
    assert 'Custom quizzes this month' not in client.get('/account').get_data(as_text=True)
    assert 'create a custom quiz' not in client.get('/chatbot').get_data(as_text=True)
    guide = {f.name: f.how for f in help_chat.guide_entries()}
    assert guide['Custom quiz'].startswith('Coming soon')


@pytest.mark.parametrize('setting', ['soon', 'plus'])
@pytest.mark.parametrize('language', ['ar', 'de'])
def test_the_overlay_is_translated(login, mode, setting, language):
    from translations import translate
    mode(setting)
    title = {'soon': 'Custom quizzes are on their way', 'plus': 'Custom quizzes are part of Plus'}[setting]
    html = login('Player', language=language).get('/custom_quiz').get_data(as_text=True)
    assert title not in html and translate(title, language) in html
