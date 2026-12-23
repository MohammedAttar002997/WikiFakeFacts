"""The feedback page (/feedback): anyone, signed in or not, can send the owner an idea, a problem or some praise. The
messages are read and ticked off on /admin. Routes register on the app when app.py imports this.
"""
import re
import secrets

from flask import abort, flash, redirect, render_template, request, url_for
from sqlalchemy.exc import IntegrityError

import app as core
from app import app, client_ip, current_user, db, over_limit
from models import Feedback
from translations import current_language, translate as _

MIN_MESSAGE, MAX_MESSAGE = 5, 1000  # Characters
KINDS = {  # kind: (icon, name)
    'idea': ('💡', lambda: _('Idea')),
    'problem': ('🐞', lambda: _('Problem')),
    'praise': ('💜', lambda: _('Praise')),
    'other': ('💬', lambda: _('Something else')),
}


def clean_message(text):
    """The message as stored: no control characters (Postgres refuses NUL), one kind of line break, cut to length."""
    text = re.sub(r'\r\n?', '\n', text or '')
    return re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', text).strip()[:MAX_MESSAGE]


def feedback_form(kind=None, message='', status=200):
    # The form's own id is stored with the message, so a double click or a resent page saves it once
    return render_template('feedback.html', kinds=[(k, icon, name()) for k, (icon, name) in KINDS.items()], kind=kind,
                           message=message, min_message=MIN_MESSAGE, max_message=MAX_MESSAGE,
                           form_id=secrets.token_hex(16)), status


@app.route('/feedback', methods=['GET', 'POST'])
def feedback():
    if request.method == 'GET':
        return feedback_form()
    user = current_user()
    kind, message = request.form.get('kind'), clean_message(request.form.get('message'))
    form_id = request.form.get('form_id') or ''
    if kind not in KINDS or len(message) < MIN_MESSAGE:
        flash(_('Pick what it is about and write a few words.'), 'warning')
        return feedback_form(kind, message, 400)
    if not re.fullmatch(r'[0-9a-f]{32}', form_id):
        form_id = secrets.token_hex(16)
    if over_limit('feedback', user.id if user else client_ip()):
        flash(_("You're going a bit fast. Please wait a few minutes and try again."), 'warning')
        return feedback_form(kind, message, 429)  # With their text, so nothing is lost
    db.session.add(Feedback(user_id=user.id if user else None, kind=kind, message=message, form_id=form_id,
                            language=current_language(), created_at=core.utcnow()))
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()  # The same form again: it's already saved
    flash(_('Thank you! We read every message.'), 'success')
    return redirect(url_for('feedback'))


@app.route('/admin/feedback/<int:feedback_id>/<action>', methods=['POST'])
def admin_feedback_action(feedback_id, action):
    """The owner ticks a message off, brings it back, or deletes it (spam)."""
    from views.admin import is_admin
    item = db.session.get(Feedback, feedback_id)
    if not is_admin(current_user()) or not item or action not in ('done', 'reopen', 'delete'):
        abort(404)
    if action == 'delete':
        db.session.delete(item)
    else:
        item.handled_at = core.utcnow() if action == 'done' else None
    db.session.commit()
    return redirect(url_for('admin', _anchor='feedback'))
