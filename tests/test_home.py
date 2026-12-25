"""The home page: today's topic and the top players, without an AI call, and the scroll reveal that can't hide content."""
import re

import pytest

import app as app_module
from app import daily_topic, today_utc
from conftest import answers, play_quiz
from models import User
from test_daily import play_daily
from translations import translate


def test_home_shows_todays_topic_without_making_the_quiz(app, ai):
    html = app.test_client().get('/').get_data(as_text=True)
    # The title wraps each word in its own <span>, so compare the visible text ("Milky Way" spans two)
    text = ' '.join(re.sub(r'<[^>]+>', ' ', html).split())
    assert daily_topic(today_utc()) in text and 'href="/daily"' in html
    assert ai.quiz_calls == []  # The topic comes from the date; the quiz is only made when someone starts it


def test_home_lists_the_top_players_best_first(app, login, app_ctx):
    play_quiz(login('Sharp'), answers(3, 3))
    play_quiz(login('Shaky'), answers(1, 3))
    html = app.test_client().get('/').get_data(as_text=True)
    ranks = html[html.index('class="home-ranks"'):]
    assert ranks.index('Sharp') < ranks.index('Shaky')
    assert 'href="/leaderboard"' in html


def test_home_without_players_invites_the_first_one(app):
    html = app.test_client().get('/').get_data(as_text=True)
    assert 'class="home-ranks"' not in html and 'Be the first to play and claim the top spot!' in html
    assert 'players today' not in html  # No count while nobody has played today's challenge


def test_home_counts_todays_daily_players(app, login, app_ctx):
    play_daily(login('Early'), 3)
    play_daily(login('Later', language='de'), 2)
    assert '2 players today' in app.test_client().get('/').get_data(as_text=True)
    assert translate('{n} players today', 'de').format(n=2) in login('Reader', language='de').get('/').get_data(as_text=True)


def test_revealed_content_only_hides_when_javascript_runs(app):
    html = app.test_client().get('/').get_data(as_text=True)
    assert "document.documentElement.classList.add('js')" in html  # Set before first paint, in <head>
    with app.open_resource('public/static/css/app.css') as f:
        css = f.read().decode()
    assert '\n[data-reveal] {' not in css and '.js [data-reveal] {' in css
    reduced = css[css.index('/* ---------- Reveal'):]
    assert '@media (prefers-reduced-motion: reduce)' in reduced


def test_signed_in_players_go_straight_to_the_game_without_the_pin(login):
    client = login('Player')
    html = client.get('/').get_data(as_text=True)
    # A welcome and a plain link to the setup page, instead of the name + PIN form asking for the PIN again
    assert 'Welcome back, Player!' in html and 'href="/setup" class="btn btn-lg hero-play"' in html
    assert 'name="pin"' not in html and 'Switch player' in html
    assert client.get('/setup').status_code == 200  # The session is enough to play


def test_signed_out_visitors_get_the_name_and_pin_form(app):
    html = app.test_client().get('/').get_data(as_text=True)
    assert 'name="pin"' in html and 'Welcome back' not in html


# ---------- Visitors see remembered numbers, so the database can sleep --------------------------------------------

def home(client):
    return client.get('/').get_data(as_text=True)


def test_visits_to_the_home_page_leave_the_database_asleep(app, login, queries):
    play_quiz(login('Sharp'), answers(3, 3))
    home(app.test_client())  # The first visit works out the numbers
    queries.clear()
    assert all('Sharp' in home(app.test_client()) for _ in range(5))  # A new visitor each time
    assert queries == []


def test_visitors_see_new_numbers_after_a_while_and_players_at_once(app, login, app_ctx, monkeypatch):
    visitor, player = app.test_client(), login('Sharp')
    home(visitor)
    play_quiz(player, answers(3, 3))
    assert 'home-ranks' not in home(visitor)
    monkeypatch.setitem(app_module._home_cache, 'at', app_module._home_cache['at'] - app_module.HOME_NUMBERS_SECONDS - 1)
    assert 'home-ranks' in home(visitor)
    play_quiz(login('Newer'), answers(3, 3))
    assert 'Newer' in home(player) and 'Newer' in home(visitor)  # A player's live page refreshes it for visitors


def test_a_new_day_starts_the_count_over(app, login, app_ctx, monkeypatch):
    play_daily(login('Early'), 3)
    assert '1 player today' in home(app.test_client())
    monkeypatch.setattr(app_module, 'today_utc', lambda: '2099-01-01')
    assert '1 player today' not in home(app.test_client())


@pytest.mark.parametrize('change', ['delete', 'rename'])
def test_players_who_leave_or_change_their_name_are_gone_at_once(app, app_ctx, change):
    client = app.test_client()
    client.post('/setup', data={'username': 'Oldname', 'pin': '1234'})
    play_quiz(client, answers(3, 3))
    assert 'Oldname' in home(app.test_client())
    if change == 'delete':
        client.post('/account/delete', data={'pin': '1234', 'confirm': '1'})
        assert User.query.count() == 0
    else:
        client.post('/account/name', data={'new_name': 'Freshname', 'pin': '1234'})
        assert 'Freshname' in home(app.test_client())
    assert 'Oldname' not in home(app.test_client())


def test_only_what_the_page_shows_is_remembered(app, login, app_ctx):
    play_quiz(login('Sharp'), answers(3, 3))
    home(app.test_client())
    (row,) = app_module._home_cache['numbers'][1]
    assert set(vars(row['user'])) == {'id', 'username', 'avatar_updated_at'}  # Never the PIN hash
