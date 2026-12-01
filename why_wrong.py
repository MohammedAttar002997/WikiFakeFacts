"""The 'Why was I wrong?' button: which rounds of an answer review Finn can explain. Pure (no Flask, no database)."""


def missed_round(review, index):
    """The round at `index` of an answer review (app.build_answer_review) when the player picked a true statement
    there, else None: correct rounds need no explanation, and a round where time ran out has no pick to explain."""
    if not isinstance(index, int) or not 0 <= index < len(review):
        return None
    row = review[index]
    if row.get('correct') or row.get('timed_out') or not row.get('picked'):
        return None
    return row


def fake_of(row):
    """The fake statement of a review round."""
    return next((statement for statement, real in row['facts'] if real is False), None)
