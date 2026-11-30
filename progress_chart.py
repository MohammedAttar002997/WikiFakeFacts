"""The My Progress chart: a player's accuracy per category. Pure (no Flask, no database), so tests call it directly."""

OTHER = 'Other topics'  # Custom quizzes and any-topic quizzes: topics outside the built-in categories


def category_breakdown(scores, topics_by_category):
    """[{category, correct, questions, games, accuracy}] for each category the player has played, in the categories'
    own order, with OTHER last. `scores` are (topic, correct, questions) tuples; `topics_by_category` maps a
    category to its topics. Accuracy is right answers over all questions in the category (a 10-round quiz weighs
    more than a 3-round one), rounded to a whole percent."""
    category_of = {}
    for category, topics in topics_by_category.items():
        for topic in topics:
            category_of.setdefault(topic, category)  # A topic listed twice counts for the first category
    totals = {}
    for topic, correct, questions in scores:
        if not questions:
            continue
        row = totals.setdefault(category_of.get(topic, OTHER), {'correct': 0, 'questions': 0, 'games': 0})
        row['correct'] += correct
        row['questions'] += questions
        row['games'] += 1
    order = [c for c in topics_by_category if c in totals] + ([OTHER] if OTHER in totals else [])
    return [{'category': c, **totals[c], 'accuracy': round(totals[c]['correct'] / totals[c]['questions'] * 100)}
            for c in order]
