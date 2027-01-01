"""The daily case: playing it fairly, what never leaks, double clicks, a silent AI, and the timer that writes cases."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from types import SimpleNamespace

import pytest

import app as app_module
import case_ai
import daily_case as rules
from app import db
from models import CasePlay, CronRun, DailyCase, ErrorLog, User
from translations import translate
from views import case as case_views

CASE = {'topic': 'Tower', 'intro': 'A windy night.', 'liar': 1, 'source_url': 'https://en.wikipedia.org/wiki/Tower', 'statements': [
    {'claim': 'It leans.', 'quote': 'It leans.', 'notes': ['It leans.', 'The ground is soft.']},
    {'claim': 'It was a lighthouse from the start.', 'quote': 'It was built as a radio mast.', 'truth': 'SECRET-TRUTH',
     'slip_about': 'its first visitors', 'slip': 'SECRET-SLIP'},
    {'claim': 'It is painted every seven years.', 'quote': 'Painted every seven years.', 'notes': ['Painted every seven years.']}]}
FETCH = {'X-Requested-With': 'fetch'}


@pytest.fixture(autouse=True)
def suspects(monkeypatch):
    """The suspects answer without AI; `asked` records each call, `error` makes them silent."""
    stub = SimpleNamespace(asked=[], error=None, during=None)

    def answer(case, index, claim, language, history, question):
        stub.asked.append((index, claim, language, history, question))
        if stub.during:
            stub.during()
        if stub.error:
            raise stub.error
        return f'Answer to {question}'
    monkeypatch.setattr(app_module, 'answer_suspect', answer)
    case_views._visitor_case.clear()
    case_views._archive.clear()
    return stub


@pytest.fixture
def make_case(app_ctx):
    def make(days=0, **changes):
        case = {**CASE, **changes}
        texts = {'en': case_ai.case_text(case), 'ar': {**case_ai.case_text(case), 'claims': ['مائل', 'منارة', 'يُطلى']}}
        row = DailyCase(date=rules.shift(app_module.today_utc(), days), topic=case['topic'], case_json=json.dumps(case),
                        texts_json=json.dumps(texts))
        db.session.add(row)
        db.session.commit()
        return row.id
    return make


def ask(client, case_id, suspect=0, question='Why?', **kw):
    return client.post('/case/ask', data={'case': case_id, 'suspect': suspect, 'question': question}, headers=FETCH, **kw)


def accuse(client, case_id, suspect):
    return client.post('/case/accuse', data={'case': case_id, 'suspect': suspect}, follow_redirects=True).get_data(as_text=True)


def test_a_whole_case(login, make_case, suspects):
    case_id, client = make_case(), login('Player')
    page = client.get('/case').get_data(as_text=True)
    assert 'It leans.' in page and '3 questions left' in page
    assert ask(client, case_id, 1, 'Who?').get_json() == {'answer': 'Answer to Who?', 'left': 2}
    assert ask(client, case_id, 1, 'When?').get_json()['left'] == 1
    assert ask(client, case_id, 0, '  Why \n so? ').get_json()['left'] == 0
    # Each suspect only knows their own talk
    assert [a[3] for a in suspects.asked] == [[], [['Who?', 'Answer to Who?']], []]
    assert suspects.asked[2][4] == 'Why so?'
    assert ask(client, case_id, 0).status_code == 409 and len(suspects.asked) == 3
    page = client.get('/case').get_data(as_text=True)  # A reload keeps the talk
    assert 'Answer to When?' in page and 'No questions left' in page
    page = accuse(client, case_id, 1)
    assert 'You caught Captain Marlow!' in page and 'SECRET-TRUTH' in page and '100%' in page
    assert re.search(r'class="value">1</div><div class="label">liars caught in a row', page)


def test_a_wrong_accusation_counts_once(login, make_case, app_ctx):
    case_id, client = make_case(), login('Player')
    assert 'It was Captain Marlow.' in accuse(client, case_id, 0)
    assert 'It was Captain Marlow.' in accuse(client, case_id, 1)  # No second try
    assert ask(client, case_id).status_code == 409
    play = CasePlay.query.one()
    assert (play.accused, play.correct, play.asked) == (0, False, 0)


def test_nothing_gives_the_liar_away_before_the_accusation(login, app, make_case):
    case_id, client = make_case(), login('Player')
    replies = [ask(client, case_id, 1).get_data(as_text=True), client.get('/case').get_data(as_text=True),
               app.test_client().get('/case').get_data(as_text=True)]
    for text in replies:
        assert 'SECRET' not in text and 'radio mast' not in text and 'is-liar' not in text and 'soft' not in text


def test_a_visitor_sees_the_case_but_cannot_ask(app, make_case, suspects):
    case_id, client = make_case(), app.test_client()
    page = client.get('/case').get_data(as_text=True)
    assert 'It leans.' in page and 'Sign in to question them' in page and 'id="question"' not in page
    assert ask(client, case_id).status_code == 401 and not suspects.asked
    assert client.post('/case/accuse', data={'case': case_id, 'suspect': 1}).status_code == 302
    assert CasePlay.query.count() == 0


def test_visitors_pages_leave_the_database_alone(app, make_case, queries):
    make_case()
    app.test_client().get('/case')
    queries.clear()
    assert 'It leans.' in app.test_client().get('/case').get_data(as_text=True)
    assert queries == []


def test_a_silent_suspect_costs_no_question(login, make_case, suspects):
    case_id, client = make_case(), login('Player')
    suspects.error = RuntimeError('OpenAI is down')
    failed = ask(client, case_id)
    assert failed.status_code == 502 and 'cost you no question' in failed.get_json()['error']
    assert ErrorLog.query.count() == 1
    suspects.error = None
    assert ask(client, case_id).get_json()['left'] == 2


def test_a_double_click_uses_one_question(login, make_case, suspects):
    case_id, client = make_case(), login('Player')
    second = []

    def click_again():
        suspects.during = None
        with ThreadPoolExecutor(1) as other:  # Another request, while the first waits for the AI
            second.append(other.submit(lambda: ask(login('Player', create=False), case_id).status_code).result())
    suspects.during = click_again
    assert ask(client, case_id).get_json()['left'] == 2
    assert second == [409] and len(suspects.asked) == 1


def test_a_question_whose_request_died_unblocks_after_a_minute(login, make_case, app_ctx):
    case_id, client = make_case(), login('Player')
    ask(client, case_id)
    play = CasePlay.query.one()
    play.busy_until = app_module.utcnow() + timedelta(seconds=30)
    db.session.commit()
    assert ask(client, case_id).status_code == 409
    play.busy_until = app_module.utcnow() - timedelta(seconds=1)
    db.session.commit()
    assert ask(client, case_id).get_json()['left'] == 1


def test_an_answer_after_the_accusation_is_not_shown(login, make_case, suspects):
    case_id, client = make_case(), login('Player')

    def other_tab():
        with ThreadPoolExecutor(1) as other:
            other.submit(lambda: accuse(login('Player', create=False), case_id, 1)).result()
    suspects.during = other_tab
    assert ask(client, case_id).status_code == 409
    assert CasePlay.query.one().talk_json == '[]'


@pytest.mark.parametrize('data', [{}, {'suspect': 3, 'question': 'x'}, {'suspect': -1, 'question': 'x'}, {'suspect': 'x', 'question': 'x'},
                                  {'suspect': 0, 'question': ' \x00\n '}, {'suspect': 0}])
def test_wrong_input_asks_nobody(login, make_case, suspects, data):
    client = login('Player')
    assert client.post('/case/ask', data={'case': make_case(), **data}, headers=FETCH).status_code == 400
    assert not suspects.asked


def test_long_questions_are_cut_and_odd_ones_escaped(login, make_case, suspects):
    case_id, client = make_case(), login('Player')
    ask(client, case_id, 0, '<script>alert(1)</script>' + 'x' * 500)
    assert len(suspects.asked[0][4]) == rules.MAX_QUESTION
    assert '<script>alert(1)' not in client.get('/case').get_data(as_text=True)


def day(offset):
    return rules.shift(app_module.today_utc(), offset)


def test_an_earlier_case_can_be_played(login, make_case, app_ctx):
    case_id, client = make_case(-3), login('Player')
    page = client.get('/case/archive').get_data(as_text=True)
    assert f'href="/case/{day(-3)}"' in page and '</i>Play</span>' in page
    page = client.get(f'/case/{day(-3)}').get_data(as_text=True)
    assert 'It leans.' in page and '3 questions left' in page and 'SECRET' not in page and 'noindex' in page
    assert ask(client, case_id, 1).get_json()['left'] == 2
    assert '</i>Continue</span>' in client.get('/case/archive').get_data(as_text=True)
    response = client.post('/case/accuse', data={'case': case_id, 'suspect': 1})
    assert response.location == f'/case/{day(-3)}#verdict'
    page = client.get(response.location).get_data(as_text=True)
    assert 'You caught Captain Marlow!' in page and f'/case/{day(-3)}?lang=en"' in page
    assert 'liars caught in a row' not in page and 'Come back tomorrow' not in page
    assert 'bi-check2"></i>Caught' in client.get('/case/archive').get_data(as_text=True)
    assert 'bi-check2"></i>Caught' not in login('Other').get('/case/archive').get_data(as_text=True)


def test_cases_to_come_and_too_old_ones_stay_shut(login, app, make_case, app_ctx):
    client, tomorrow, old = login('Player'), make_case(1), make_case(-rules.ARCHIVE_DAYS - 1)
    for case_id in (tomorrow, old, 999, 'x'):
        assert ask(client, case_id).status_code == 404
        assert 'SECRET' not in accuse(client, case_id, 1)
    for who in (client, app.test_client()):
        # A case that's ready for tomorrow looks just like a day without one
        for date in (day(1), day(2), day(-1), day(-rules.ARCHIVE_DAYS - 1), 'x', '2026-13-45', day(-1).replace('-', '')):
            assert who.get(f'/case/{date}').status_code == 404, date
        assert 'No earlier cases yet.' in who.get('/case/archive').get_data(as_text=True)
    assert client.get(f'/case/{day(0)}').location == '/case'
    assert CasePlay.query.count() == 0


def test_a_case_begun_before_midnight_can_be_finished(login, make_case, app_ctx, monkeypatch):
    case_id, client = make_case(), login('Player')
    ask(client, case_id)
    tomorrow = day(1)
    monkeypatch.setattr(case_views, 'today_utc', lambda: tomorrow)
    assert ask(client, case_id).get_json()['left'] == 1
    assert 'You caught Captain Marlow!' in accuse(client, case_id, 1)


def test_earlier_cases_do_not_mend_a_streak(login, make_case, app_ctx):
    client = login('Player')
    accuse(client, make_case(-1), 1)
    page = accuse(client, make_case(), 1)
    assert re.search(r'class="value">1</div><div class="label">liars caught in a row', page)


def test_visitors_read_earlier_cases_from_memory(app, make_case, queries):
    make_case(-1)
    for path in ('/case/archive', f'/case/{day(-1)}'):
        app.test_client().get(path)
        queries.clear()
        page = app.test_client().get(path).get_data(as_text=True)
        assert 'Tower' in page and queries == []
    assert 'Sign in to question them' in page and 'SECRET' not in page


def previews(client, path):
    html = client.get(path, follow_redirects=True).get_data(as_text=True)
    return html, dict(re.findall(r'<meta property="og:(title|description|image)" content="([^"]*)"', html))


def test_a_shared_case_has_a_preview_in_the_sharers_language(app, login, make_case):
    make_case()
    make_case(-1)
    shared = re.search(r'data-url="http://localhost([^"]+)"', accuse(login('Player', language='ar'), 2, 1))[1]
    assert shared == f'/case/{day(-1)}?lang=ar'
    for path in (shared, f'/case/{day(0)}?lang=ar', '/case?lang=ar'):  # Today's dated link leads to /case
        html, tags = previews(app.test_client(), path)
        assert tags['title'] == translate('{topic}: who is lying?', 'ar').format(topic='Tower')
        assert 'منارة' in tags['description'] and tags['image'].endswith('/static/img/case-ar.jpg')
        assert '<html lang="en"' in html and 'SECRET' not in html  # The page stays in the visitor's language
    _, tags = previews(app.test_client(), '/case?lang=xx')
    assert tags == {'title': 'Tower: who is lying?', 'image': 'https://localhost/static/img/case-en.jpg',
                    'description': 'One of these is a lie: 1. It leans. 2. It was a lighthouse from the start. 3. It is painted every seven years.'}


def test_previews_without_a_case(app, app_ctx):
    for path in ('/case', '/case/archive'):
        assert previews(app.test_client(), path)[1]['title'] == 'Three suspects. One liar.'


def test_every_language_has_its_preview_picture():
    from PIL import Image
    for lang in case_views.UI_LANGUAGES:
        with Image.open(f'public/static/img/case-{lang}.jpg') as image:
            assert image.size == (1200, 630)


def test_players_do_not_see_each_others_questions(login, make_case):
    case_id = make_case()
    ask(login('One'), case_id, 0, 'My private question')
    page = login('Two').get('/case').get_data(as_text=True)
    assert 'My private question' not in page and '3 questions left' in page


def test_without_javascript(login, make_case):
    case_id, client = make_case(), login('Player')
    response = client.post('/case/ask', data={'case': case_id, 'suspect': 2, 'question': 'Why?'}, follow_redirects=True)
    assert 'Answer to Why?' in response.get_data(as_text=True)
    response = client.post('/case/ask', data={'case': case_id, 'suspect': 2}, follow_redirects=True)
    assert 'Pick a suspect' in response.get_data(as_text=True)


def test_in_arabic(login, make_case, suspects):
    case_id, client = make_case(), login('Player', language='ar')
    page = client.get('/case').get_data(as_text=True)
    assert 'منارة' in page and 'dir="rtl"' in page and translate('Accuse', 'ar') in page
    ask(client, case_id, 1)
    assert suspects.asked[0][1] == 'منارة' and 'Arabic' in suspects.asked[0][2]
    assert 'It leans.' in login('Player', language='de').get('/case').get_data(as_text=True)  # Not translated yet: English


def test_the_limit_per_address(login, make_case, suspects, monkeypatch):
    monkeypatch.setitem(app_module.RATE_LIMITS, 'case', (1, timedelta(hours=1)))
    case_id = make_case()
    assert ask(login('One'), case_id).status_code == 200
    assert ask(login('Two'), case_id).status_code == 429 and len(suspects.asked) == 1


def test_no_case_today(login, app, app_ctx):
    for client in (login('Player'), app.test_client()):
        assert 'still writing today’s case' in client.get('/case').get_data(as_text=True)


def test_a_deleted_player_leaves_nothing(login, make_case, app_ctx):
    ask(login('Player'), make_case())
    app_module.delete_player_data(User.query.filter_by(username='Player').one())
    assert CasePlay.query.count() == 0 and DailyCase.query.count() == 1


def test_streak():
    days = {'2026-12-31', '2027-01-01', '2027-01-02'}
    assert rules.streak(days, '2027-01-02') == 3 == rules.streak(days, '2027-01-03')
    assert rules.streak(days, '2027-01-04') == 0


# ---------- The timer and the AI's work ----------------------------------------------------------------------------

@pytest.fixture
def writer(monkeypatch, app):
    """/cron/daily-case with a stubbed AI: `problems` are the check results of the next cases, in turn."""
    monkeypatch.setitem(app.config, 'CRON_SECRET', 'secret')
    stub = SimpleNamespace(problems=[], topics=[], languages=[], bad_language=None, error=None)

    def write(topic, article):
        assert article
        if stub.error:
            raise stub.error
        stub.topics.append(topic)
        return {**CASE, 'topic': topic}, stub.problems.pop(0) if stub.problems else []

    def translated(case, language):
        stub.languages.append(language)
        if stub.bad_language and stub.bad_language in language:
            raise ValueError('incomplete')
        return {**case_ai.case_text(case), 'topic': language}
    monkeypatch.setattr(app_module, 'write_case', write)
    monkeypatch.setattr(app_module, 'translate_case', translated)
    stub.run = lambda: app.test_client().get('/cron/daily-case', headers={'Authorization': 'Bearer secret'}).get_json()
    return stub


def test_the_timer_writes_today_and_the_next_days_once(writer, app_ctx):
    writer.problems = [['slip_is_true'], []]
    result = writer.run()
    today = app_module.today_utc()
    assert result['made'] == [today, rules.shift(today, 1), rules.shift(today, 2)] and result['tries'] == 4
    assert len(set(writer.topics)) == 4  # Never the same topic twice
    assert all(set(json.loads(row.texts_json)) == {'en', 'es', 'fr', 'de', 'it', 'pt', 'ar'} for row in DailyCase.query)
    assert db.session.get(CronRun, 'daily-case')
    writer.topics.clear(), writer.languages.clear()
    assert writer.run() == {'made': [], 'tries': 0, 'refused': []} and not writer.languages


def test_a_refused_case_is_never_used(writer, app_ctx, monkeypatch):
    kept = []

    def write(topic, article):
        good = topic[0] in 'ABCDEFGHIJKL'
        kept.append(topic) if good else None
        return {**CASE, 'topic': topic}, [] if good else ['slip_is_true']
    monkeypatch.setattr(app_module, 'write_case', write)
    writer.run()
    topics = [row.topic for row in DailyCase.query]
    assert set(topics) <= set(kept) and len(topics) == min(3, len(kept))


def test_a_good_case_is_kept_when_another_call_fails(writer, app_ctx, monkeypatch):
    calls = []

    def write(topic, article):
        calls.append(topic)
        if len(calls) == 1:
            raise RuntimeError('OpenAI is down')
        return {**CASE, 'topic': topic}, []
    monkeypatch.setattr(app_module, 'write_case', write)
    result = writer.run()
    assert len(result['made']) == 3 and 'OpenAI is down' in result['error']


def test_the_timer_gives_up_after_enough_tries(writer, app_ctx):
    writer.problems = [['liar_stands_out']] * 50
    assert writer.run()['tries'] == rules.MAX_TRIES and DailyCase.query.count() == 0


def test_a_failed_translation_is_made_up_for_later(writer, app_ctx):
    writer.bad_language = 'German'
    assert 'incomplete' in writer.run()['error']
    row = DailyCase.query.order_by(DailyCase.date).first()
    assert 'de' not in json.loads(row.texts_json) and 'ar' in json.loads(row.texts_json)
    writer.bad_language = None
    writer.run()
    db.session.expire_all()
    assert all('de' in json.loads(row.texts_json) for row in DailyCase.query)


def test_the_writer_being_down_is_saved_for_the_owner(writer, app_ctx):
    writer.error = RuntimeError('OpenAI is down')
    assert 'OpenAI is down' in writer.run()['error'] and ErrorLog.query.count() == 1


def test_typed_questions_are_forgotten_after_a_week(writer, make_case, make_user, app_ctx):
    user = make_user()
    for days in (-8, -2):
        db.session.add(CasePlay(case_id=make_case(days), user_id=user, talk_json='[[0, "q", "a"]]', accused=1, correct=True,
                                created_at=app_module.utcnow() + timedelta(days=days)))
    db.session.commit()
    writer.run()
    db.session.expire_all()
    assert [p.talk_json for p in CasePlay.query.order_by(CasePlay.id)] == ['[]', '[[0, "q", "a"]]']


def test_the_talk_of_an_old_case_being_played_is_kept(writer, login, make_case, app_ctx):
    ask(login('Player'), make_case(-20), 0, 'Mine?')
    writer.run()
    db.session.expire_all()
    assert 'Mine?' in CasePlay.query.one().talk_json


def test_the_owner_can_remove_a_case(login, app, make_case, monkeypatch, app_ctx):
    monkeypatch.setitem(app.config, 'ADMIN_USERS', 'Boss')
    case_id, boss = make_case(), login('Boss')
    accuse(login('Player'), case_id, 1)
    assert '100% caught the liar' in boss.get('/admin').get_data(as_text=True)
    assert login('Player').post(f'/admin/case/{case_id}/remove').status_code == 404
    assert boss.post(f'/admin/case/{case_id}/remove').status_code == 302
    assert DailyCase.query.count() == CasePlay.query.count() == 0
    assert boss.post(f'/admin/case/{case_id}/remove').status_code == 404


def written(**lie):
    return case_ai.Case(intro='x', honest=[case_ai.Honest(claim='Cats sleep a lot.', quote='Cats sleep for most of the day and hunt at night.', notes=[])] * 2,
                        lie=case_ai.Lie(**{'claim': 'Cats bark at night.', 'truth': 't', 'quote': 'Cats sleep for most of the day and hunt at night.',
                                           'slip_about': 's', 'slip': 's', **lie}))


@pytest.mark.parametrize('lie, problem', [({}, None), ({'quote': 'Made up.'}, 'quote not in the article'),
                                          ({'claim': 'Cats barked before dogs did.'}, 'compares times'),
                                          ({'claim': 'Cats have 9 lives.'}, 'has a number'), ({'claim': 'x' * 300}, 'too long')])
def test_what_makes_a_written_case_unusable(lie, problem):
    problems = case_ai.case_problems(written(**lie), 'A fact. Cats sleep for most of the day and hunt at night. Another fact.')
    assert (problem in problems[0]) if problem else problems == []


def test_every_check_must_pass():
    good = dict(reason='', honest_claims_true=True, lie_is_false=True, slip_is_true=True, slip_exposes_lie=True,
                slip_merely_states_the_truth=False, liar_stands_out=False, fit_for_children=True)
    assert case_ai.check_problems(case_ai.CaseCheck(**good)) == []
    for name in set(good) - {'reason'}:
        assert case_ai.check_problems(case_ai.CaseCheck(**{**good, name: not good[name]})) == [name]


def test_only_the_liar_is_told_about_the_lie():
    honest, liar = (case_ai.suspect_prompt(CASE, i, 'claim', 'English', []) for i in (0, 1))
    assert 'SECRET' not in honest and 'LIE' not in honest and 'The ground is soft.' in honest
    assert 'SECRET-SLIP' in liar and 'its first visitors' in liar
    assert 'in this answer' in case_ai.suspect_prompt(CASE, 1, 'claim', 'English', [['q', 'a']])
