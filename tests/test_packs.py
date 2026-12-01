"""Topic packs (packs.py): progress per pack, which topic comes next, and the pages that use them."""
import pytest

from conftest import answers, play_quiz
from default_text import ALL_TOPICS
from models import QuizSession, UserBadge
from packs import PACKS, PACKS_BY_SLUG, finished_any, pack_topic, progress

SPACE = PACKS_BY_SLUG['space']


def test_every_pack_topic_is_a_checked_topic_and_appears_once():
    for pack in PACKS:
        assert set(pack['topics']) <= set(ALL_TOPICS), pack['slug']
        assert len(pack['topics']) == len(set(pack['topics'])) >= 6
    assert len({pack['slug'] for pack in PACKS}) == len(PACKS)


def test_progress_counts_played_topics_and_their_accuracy():
    status = progress(SPACE, [('Mars', 3, 5), ('Mars', 5, 5), ('Neil Armstrong', 1, 3), ('Cat', 3, 3)])
    assert (status['played'], status['total'], status['done']) == (2, 6, False)
    rows = {row['topic']: row for row in status['topics']}
    assert rows['Mars'] == {'topic': 'Mars', 'games': 2, 'accuracy': 80} and rows['Yuri Gagarin']['accuracy'] is None
    assert status['accuracy'] == 69  # 9 of 13 in the pack; the Cat quiz doesn't count


def test_next_is_the_first_topic_not_played_then_the_weakest():
    assert progress(SPACE, [('Yuri Gagarin', 3, 3)])['next'] == 'Valentina Tereshkova'
    all_played = [(topic, 3, 3) for topic in SPACE['topics']] + [('Moon landing', 0, 3)]
    status = progress(SPACE, all_played)
    assert status['done'] and status['next'] == 'Moon landing'


def test_pack_topic_takes_a_wanted_topic_only_from_the_pack():
    assert pack_topic('space', 'Mars', []) == 'Mars'
    assert pack_topic('space', 'Cat', []) == 'Yuri Gagarin'  # Not in the pack: the next one instead
    assert pack_topic('nope', 'Mars', []) is None


def test_finishing_a_pack():
    assert finished_any(set(SPACE['topics']) | {'Cat'})
    assert not finished_any(set(SPACE['topics'][:-1]))


def start_pack(client, slug, topic=None):
    data = {'category': 'pack', 'pack': slug, 'length': '1', 'difficulty': '2', 'language': 'en'}
    if topic:
        data['topic'] = topic
    return client.post('/start_quiz', data=data)


def test_a_pack_quiz_is_about_the_next_topic(login, ai, app_ctx):
    client = login('Player')
    assert start_pack(client, 'space').headers['Location'] == '/quiz'
    assert QuizSession.query.one().topic == 'Yuri Gagarin' and ai.quiz_calls[0]['topic'] == 'Yuri Gagarin'


def test_a_pack_quiz_can_be_about_a_chosen_topic_of_the_pack(login, ai, app_ctx):
    start_pack(login('Player'), 'space', 'Mars')
    assert QuizSession.query.one().topic == 'Mars'


def test_an_unknown_pack_goes_back_to_setup(login, ai, app_ctx):
    assert start_pack(login('Player'), 'nope').headers['Location'] == '/setup'
    assert ai.quiz_calls == []


def test_packs_page_and_pack_page_show_progress(login, app_ctx):
    client = login('Player')
    start_pack(client, 'space', 'Mars')
    for pick in answers(2, 3):
        client.post('/quiz', data={'option': pick})
    client.get('/results')
    index = client.get('/packs').get_data(as_text=True)
    assert 'Space explorers' in index and '1 / 6' in index and 'href="/packs/space"' in index
    page = client.get('/packs/space').get_data(as_text=True)
    assert 'Mars' in page and '67%' in page and 'Yuri Gagarin' in page
    assert client.get('/packs/nope').status_code == 404


def test_setup_links_to_the_packs(login):
    assert 'href="/packs"' in login('Player').get('/setup').get_data(as_text=True)


def test_finishing_a_pack_earns_pack_master(login, app_ctx):
    client = login('Player')
    for topic in PACKS_BY_SLUG['wild-earth']['topics']:
        start_pack(client, 'wild-earth', topic)
        for pick in answers(1, 3):
            client.post('/quiz', data={'option': pick})
        client.get('/results')
    assert UserBadge.query.filter_by(badge='pack_master').one()
