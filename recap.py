"""The weekly recap: a player's last 7 days next to the 7 before. Pure (no Flask, no database), so tests call it
directly; the page (app.recap) passes in the plays and today's date."""
from collections import namedtuple
from datetime import timedelta

DAYS = 7

Play = namedtuple('Play', 'day correct questions topic')  # One finished quiz: its date, right answers, rounds, topic


def totals(plays):
    """{games, spotted, questions, accuracy} of some plays; accuracy is None without questions."""
    questions = sum(p.questions for p in plays)
    spotted = sum(p.correct for p in plays)
    return {'games': len(plays), 'spotted': spotted, 'questions': questions,
            'accuracy': round(spotted / questions * 100) if questions else None}


def week_recap(plays, today):
    """The recap of the 7 days ending today: totals, the same for the 7 days before (for the changes), each day,
    and the best and toughest topic (the toughest only when it isn't also the best)."""
    start = today - timedelta(days=DAYS - 1)
    week = [p for p in plays if start <= p.day <= today]
    before = [p for p in plays if start - timedelta(days=DAYS) <= p.day < start]
    days = []
    for i in range(DAYS):
        day = start + timedelta(days=i)
        days.append({'day': day, **totals([p for p in week if p.day == day])})
    by_topic = {}
    for p in week:
        by_topic.setdefault(p.topic, []).append(p)
    topics = sorted(({'topic': topic, **totals(ps)} for topic, ps in by_topic.items() if totals(ps)['questions']),
                    key=lambda t: (t['accuracy'], t['questions']))
    this, last = totals(week), totals(before)
    return {
        'start': start, 'end': today, **this,
        'days_played': sum(1 for d in days if d['games']),
        'days': days,
        'best_topic': topics[-1] if topics else None,
        'toughest_topic': topics[0] if len(topics) > 1 else None,
        'last_week': last,
        'games_change': this['games'] - last['games'],
        'accuracy_change': (this['accuracy'] - last['accuracy']
                            if this['accuracy'] is not None and last['accuracy'] is not None else None),
    }
