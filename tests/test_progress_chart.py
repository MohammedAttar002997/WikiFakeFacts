"""The My Progress chart: accuracy per category (progress_chart.py) and how the page shows it."""
from conftest import answers, play_quiz
from progress_chart import OTHER, category_breakdown

TOPICS = {'Sports': ['Tennis', 'Cricket'], 'Animals': ['Cat', 'Tennis'], 'Fruits': ['Cherry']}


def test_categories_come_in_their_own_order_with_other_topics_last():
    rows = category_breakdown([('Black hole', 1, 5), ('Cat', 2, 3), ('Tennis', 3, 5)], TOPICS)
    assert [r['category'] for r in rows] == ['Sports', 'Animals', OTHER]  # Fruits wasn't played, so it's left out


def test_accuracy_weighs_every_question_not_every_game():
    rows = category_breakdown([('Tennis', 1, 10), ('Cricket', 3, 3)], TOPICS)
    assert rows == [{'category': 'Sports', 'correct': 4, 'questions': 13, 'games': 2, 'accuracy': 31}]


def test_a_topic_in_two_categories_counts_once_for_the_first():
    assert [r['category'] for r in category_breakdown([('Tennis', 2, 4)], TOPICS)] == ['Sports']


def test_quizzes_without_questions_are_skipped():
    assert category_breakdown([('Cat', 0, 0)], TOPICS) == []


def test_progress_page_shows_the_chart_and_hides_the_topic_list_behind_a_button(login, app_ctx):
    client = login('Player')
    play_quiz(client, answers(2, 3), category='2')
    html = client.get('/analysis').get_data(as_text=True)
    # charts.js draws the columns from the page's data; screen readers get the same values as a list
    assert 'id="categoryChart"' in html and 'js/charts.js' in html and 'WFCharts.bars' in html
    assert '"pct": 67' in html and 'Animals: 67% · 1 game' in html
    # The per-topic list is still there, inside a closed <details> with a button-like summary
    details = html[html.index('<details class="topic-details">'):html.index('</details>')]
    assert 'See topic breakdown' in details and 'Topic Breakdown' in details and 'meter' in details
