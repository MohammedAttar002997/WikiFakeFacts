"""Sharing a finished quiz through a public, unguessable link."""
import re

from conftest import answers, play_quiz
from models import QuizSession


def share_url(html):
    return re.search(r'id="shareUrl" value="([^"]+)"', html).group(1)


def test_results_page_offers_a_share_link(login, app_ctx):
    html = play_quiz(login('Phoenix'), answers(2, 3))
    url = share_url(html)
    code = QuizSession.query.one().share_code
    assert code and url.endswith(f'/r/{code}') and url.startswith('http')
    assert 'I spotted 2 of 3 fake facts about' in html


def test_share_code_is_stable(login, app_ctx):
    client = login('Phoenix')
    first = share_url(play_quiz(client, answers(2, 3)))
    assert share_url(client.get('/results').get_data(as_text=True)) == first


def test_shared_page_is_public_and_shows_the_result(login, app):
    url = share_url(play_quiz(login('Phoenix'), answers(2, 3)))
    html = app.test_client().get(url.split('localhost')[-1]).get_data(as_text=True)
    assert 'Phoenix spotted 2 of 3 fake facts' in html
    assert '<meta property="og:title" content="Phoenix spotted 2 of 3 fake facts">' in html
    assert 'class="review-round"' not in html  # the answers stay private


def test_shared_page_preview_has_the_image_and_one_set_of_tags(login, app):
    url = share_url(play_quiz(login('Phoenix'), answers(2, 3)))
    html = app.test_client().get(url.split('localhost')[-1]).get_data(as_text=True)
    assert html.count('property="og:title"') == 1 and html.count('property="og:description"') == 1
    assert 'content="Topic:' in html
    # A shared result gets its own card (og_card.py) rather than the site's general image
    code = url.rsplit('/', 1)[1]
    assert f'<meta property="og:image" content="https://localhost/r/{code}/card.png">' in html
    assert '<meta name="twitter:card" content="summary_large_image">' in html


def test_result_card_is_a_cached_png(login, app):
    url = share_url(play_quiz(login('Phoenix'), answers(2, 3)))
    response = app.test_client().get(url.split('localhost')[-1] + '/card.png')
    assert response.status_code == 200 and response.mimetype == 'image/png'
    assert response.data[1:4] == b'PNG' and 'max-age' in response.headers['Cache-Control']


def test_unfinished_or_unknown_results_have_no_card(app):
    assert app.test_client().get('/r/nope/card.png').status_code == 404


def test_every_page_has_a_link_preview(app):
    html = app.test_client().get('/').get_data(as_text=True)
    assert '<meta property="og:title" content="WikiFakeFact">' in html
    assert '<meta property="og:description" content="The ultimate AI-powered trivia game' in html
    assert '<meta name="description" content="The ultimate AI-powered trivia game' in html
    assert re.search(r'<meta property="og:image" content="https://[^"]+/static/img/og-image\.png">', html)


def test_preview_image_exists():
    import os
    from PIL import Image
    path = os.path.join(os.path.dirname(__file__), '..', 'public', 'static', 'img', 'og-image.png')
    with Image.open(path) as image:
        assert image.size == (1200, 630)  # the size link previews expect


def test_unknown_or_unfinished_quiz_is_not_found(login, app, app_ctx):
    client = login('Phoenix')
    client.post('/start_quiz', data={'category': '1', 'length': '1', 'difficulty': '1', 'language': 'en'})
    quiz = QuizSession.query.one()
    quiz.share_code = 'notfinished'
    from app import db
    db.session.commit()
    assert app.test_client().get('/r/notfinished').status_code == 404
    assert app.test_client().get('/r/doesnotexist').status_code == 404


def test_review_page_can_share_too(login, app_ctx):
    client = login('Phoenix')
    play_quiz(client, answers(1, 3))
    quiz = QuizSession.query.one()
    assert share_url(client.get(f'/review/{quiz.id}').get_data(as_text=True)).endswith(quiz.share_code)


def test_shared_link_dies_with_the_account(login, app, app_ctx):
    from werkzeug.security import generate_password_hash
    from app import db
    from models import User
    client = login('Phoenix')
    url = share_url(play_quiz(client, answers(1, 3)))
    User.query.one().pin_hash = generate_password_hash('1234')
    db.session.commit()
    from conftest import sign_in_as
    sign_in_as(client, 'Phoenix')
    client.post('/account/delete', data={'pin': '1234', 'confirm': '1'})
    assert app.test_client().get(url.split('localhost')[-1]).status_code == 404


def test_results_offer_the_result_as_a_picture(login, app_ctx):
    client = login('Phoenix')
    html = play_quiz(client, answers(2, 3))
    code = QuizSession.query.one().share_code
    # The picture is the link preview's card: shown in the share card, with a button that shares or saves it
    assert f'<img src="/r/{code}/card.png"' in html and f'data-image-url="/r/{code}/card.png"' in html
    assert 'Share as image' in html
    response = client.get(f'/r/{code}/card.png')
    assert response.status_code == 200 and response.mimetype == 'image/png'
