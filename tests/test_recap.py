"""The weekly recap (recap.py): the last 7 days next to the 7 before, and the page that shows it."""
from datetime import date, timedelta

from conftest import answers, play_quiz
from recap import Play, week_recap

TODAY = date(2026, 12, 1)


def play(days_ago, correct, questions, topic='Cat'):
    return Play(TODAY - timedelta(days=days_ago), correct, questions, topic)


def test_the_week_is_today_and_the_six_days_before():
    recap = week_recap([play(0, 3, 5), play(6, 1, 3), play(7, 5, 5)], TODAY)
    assert (recap['start'], recap['end']) == (TODAY - timedelta(days=6), TODAY)
    assert (recap['games'], recap['spotted'], recap['questions'], recap['accuracy']) == (2, 4, 8, 50)
    assert [d['games'] for d in recap['days']] == [1, 0, 0, 0, 0, 0, 1] and recap['days_played'] == 2


def test_changes_compare_with_the_seven_days_before():
    recap = week_recap([play(0, 4, 5), play(1, 4, 5), play(8, 1, 5)], TODAY)
    assert recap['last_week'] == {'games': 1, 'spotted': 1, 'questions': 5, 'accuracy': 20}
    assert (recap['games_change'], recap['accuracy_change']) == (1, 60)


def test_no_change_in_accuracy_without_games_on_both_sides():
    assert week_recap([play(0, 2, 3)], TODAY)['accuracy_change'] is None
    empty = week_recap([play(9, 2, 3)], TODAY)
    assert empty['games'] == 0 and empty['accuracy'] is None and empty['games_change'] == -1


def test_best_and_toughest_topic():
    recap = week_recap([play(0, 3, 3, 'Cat'), play(1, 1, 5, 'Dog'), play(2, 2, 5, 'Dog')], TODAY)
    assert recap['best_topic']['topic'] == 'Cat' and recap['toughest_topic']['topic'] == 'Dog'
    assert recap['toughest_topic']['accuracy'] == 30
    one = week_recap([play(0, 3, 3, 'Cat')], TODAY)
    assert one['best_topic']['topic'] == 'Cat' and one['toughest_topic'] is None  # one topic is never both


def test_recap_page_shows_the_week(login, app_ctx):
    client = login('Player')
    play_quiz(client, answers(2, 3))
    html = client.get('/recap').get_data(as_text=True)
    assert 'Your week' in html and 'WFCharts.bars' in html and 'fakes spotted' in html
    assert 'id="weekChart"' in html and '67%' in html


def test_recap_needs_a_player_and_is_linked_from_my_progress(app, login, app_ctx):
    assert app.test_client().get('/recap').headers['Location'] == '/'
    client = login('Player')
    play_quiz(client, answers(1, 3))
    assert 'href="/recap"' in client.get('/analysis').get_data(as_text=True)


def test_an_empty_week_invites_a_game(login, app_ctx):
    html = login('Player').get('/recap').get_data(as_text=True)
    assert 'No games this week yet' in html and 'href="/setup"' in html
