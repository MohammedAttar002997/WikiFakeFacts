"""The daily case (/case): question three suspects, then accuse the liar (rules in daily_case.py, the AI in case_ai.py).
/cron/daily-case writes the cases ahead of time. Routes register on the app when app.py imports this.

Who lies never leaves the server before the player has accused someone.
"""
import json
import random
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

from flask import abort, flash, jsonify, redirect, render_template, request, url_for
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

import app as core
import daily_case as rules
from app import app, client_ip, current_user, daily_topic, db, describe_error, over_limit, save_error, today_utc
from case_ai import SUSPECTS, case_text
from data import load_knowledge_base
from default_text import LANGUAGE_OPTIONS, MENU
from models import CasePlay, DailyCase
from translations import UI_LANGUAGES, current_language, translate as _
from views.timers import record_cron_run, require_cron_secret

VISITOR_MEMORY = {'hit': 6 * 3600, 'miss': 600}  # Seconds a visitor's page may use the case from memory
_visitor_case = {}  # {date: (until, texts or None)}: crawlers read this page, and the database must be able to sleep
_archive = {}  # {'today', 'until', 'found': [(id, date, {language: topic})]}, for everyone: earlier cases don't change


# ---------- Playing ------------------------------------------------------------------------------------------------

def texts_of(row, lang):
    texts = json.loads(row.texts_json)
    return texts.get(lang) or texts['en']


def lineup(texts):
    return [{'name': s['name'], 'icon': s['icon'], 'claim': claim} for s, claim in zip(SUSPECTS, texts['claims'])]


def case_for_visitors(date, now=time.monotonic):
    """A day's texts by language, or None, asking the database once in a while only."""
    if date not in _visitor_case or now() > _visitor_case[date][0]:
        row = DailyCase.query.filter_by(date=date).first()
        found = json.loads(row.texts_json) if row else None
        if len(_visitor_case) > rules.ARCHIVE_DAYS:
            _visitor_case.clear()
        _visitor_case[date] = (now() + VISITOR_MEMORY['hit' if found else 'miss'], found)
    return _visitor_case[date][1]


def earlier_cases(now=time.monotonic):
    """[(id, date, {language: topic})] of the earlier cases, newest first, from memory for some hours."""
    today = today_utc()
    if _archive.get('today') != today or now() > _archive['until']:
        rows = db.session.query(DailyCase.id, DailyCase.date, DailyCase.texts_json).filter(
            DailyCase.date.in_(rules.earlier_dates(today))).order_by(DailyCase.date.desc())
        found = [(row_id, date, {lang: t['topic'] for lang, t in json.loads(texts).items()}) for row_id, date, texts in rows]
        _archive.update(today=today, found=found, until=now() + VISITOR_MEMORY['hit'])
    return _archive['found']


def case_page(date, **values):
    """The address of a day's case: /case for today's."""
    return url_for('daily_case', **values) if date == today_utc() else url_for('earlier_case', date=date, **values)


def link_preview(texts_by_lang=None):
    """Title, text and picture chat apps show for a case's link. They fetch it without saying which language they want,
    so a shared link names the sharer's (?lang=); the page itself stays in the visitor's. Nothing here says who lies."""
    lang = request.args.get('lang')
    lang = lang if lang in UI_LANGUAGES else current_language()
    image = f'img/case-{lang}.jpg'  # Drawn by scripts/make_case_previews.py
    if not texts_by_lang:
        return {'title': _('Three suspects. One liar.', lang), 'image': image,
                'description': _('Question three suspects and catch the liar. A new case every day.', lang)}
    texts = texts_by_lang.get(lang) or texts_by_lang['en']
    claims = ' '.join(f'{n}. {claim}' for n, claim in enumerate(texts['claims'], 1))
    return {'title': _('{topic}: who is lying?', lang).format(topic=texts['topic']), 'image': image,
            'description': f"{_('One of these is a lie:', lang)} {claims}"}


def result_of(row, play, texts):
    """What's shown once the player has accused someone."""
    case = json.loads(row.case_json)
    finished = db.session.query(func.count(CasePlay.id), func.count(CasePlay.id).filter(CasePlay.correct.is_(True))).filter(
        CasePlay.case_id == row.id, CasePlay.accused.isnot(None)).one()
    # Only cases begun on their own day count for the row, so earlier ones can't fill a gap afterwards
    dates = {d for d, begun in db.session.query(DailyCase.date, CasePlay.created_at).join(CasePlay, CasePlay.case_id == DailyCase.id)
             .filter(CasePlay.user_id == play.user_id, CasePlay.correct.is_(True)) if begun.date().isoformat() == d}
    return {'correct': play.correct, 'liar': case['liar'], 'truth': texts['truth'], 'slip': texts['slip'],
            'quote': case['statements'][case['liar']]['quote'], 'source_url': case['source_url'],
            'players': finished[0], 'caught': round(100 * finished[1] / finished[0]), 'streak': rules.streak(dates, row.date)}


@app.route('/case')
def daily_case():
    return show_case(today_utc())


@app.route('/case/<date>')
def earlier_case(date):
    if date == today_utc():
        return redirect(url_for('daily_case', lang=request.args.get('lang')))  # Shared today: keeps the preview's language
    if date not in rules.earlier_dates(today_utc()):
        abort(404)  # Also for the days to come: nothing says whether their case is ready
    return show_case(date)


@app.route('/case/archive')
def case_archive():
    user, lang, cases = current_user(), current_language(), earlier_cases()
    plays = {p.case_id: p for p in CasePlay.query.filter_by(user_id=user.id)} if user and cases else {}
    return render_template('case_archive.html', preview=link_preview(), archive_days=rules.ARCHIVE_DAYS, cases=[
        {'date': date, 'topic': topics.get(lang) or topics['en'], 'play': plays.get(row_id)} for row_id, date, topics in cases])


def show_case(date):
    user, lang, earlier = current_user(), current_language(), date != today_utc()
    if not user:
        found = case_for_visitors(date)
        if earlier and not found:
            abort(404)
        texts = found and (found.get(lang) or found['en'])
        return render_template('case.html', preview=link_preview(found), date=date, earlier=earlier, texts=texts, suspects=texts and lineup(texts), questions=rules.QUESTIONS)
    row = DailyCase.query.filter_by(date=date).first()
    if not row:
        if earlier:
            abort(404)
        return render_template('case.html', preview=link_preview(), texts=None)
    texts = texts_of(row, lang)
    play = CasePlay.query.filter_by(case_id=row.id, user_id=user.id).first()
    talk = json.loads(play.talk_json) if play else []
    return render_template('case.html', preview=link_preview(json.loads(row.texts_json)), date=date, earlier=earlier, texts=texts, case_id=row.id, suspects=lineup(texts), talk=talk,
                           left=rules.QUESTIONS - (play.asked if play else 0), questions=rules.QUESTIONS,
                           max_question=rules.MAX_QUESTION, accused=play.accused if play else None,
                           result=result_of(row, play, texts) if play and play.accused is not None else None)


def reply(status, **data):
    """JSON for case.js; without JavaScript, back to the page with the message."""
    if request.headers.get('X-Requested-With') == 'fetch':
        return jsonify(**data), status
    if data.get('error'):
        flash(data['error'], 'warning')
    row = db.session.get(DailyCase, request.form.get('case', type=int) or 0)
    return redirect(case_page(row.date) if row and playable(row) else url_for('daily_case'))


def playable(row):
    today = today_utc()
    return row.date == today or row.date in rules.earlier_dates(today)


def open_play(user):
    """(case, this player's play) for the form that was sent: today's case or an earlier one. A case of the days to come
    doesn't exist yet as far as players can tell."""
    row = db.session.get(DailyCase, request.form.get('case', type=int) or 0)
    if not row or not playable(row):
        return None, None
    play = CasePlay.query.filter_by(case_id=row.id, user_id=user.id).first()
    if not play:
        db.session.add(CasePlay(case_id=row.id, user_id=user.id, created_at=core.utcnow()))
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()  # Two requests at once: the other one made it
        play = CasePlay.query.filter_by(case_id=row.id, user_id=user.id).one()
    return row, play


def suspect_sent():
    suspect = request.form.get('suspect', type=int)
    return suspect if suspect in range(len(SUSPECTS)) else None


@app.route('/case/ask', methods=['POST'])
def case_ask():
    user = current_user()
    if not user:
        return reply(401, error=_('Sign in to play'))
    suspect, question = suspect_sent(), rules.clean_question(request.form.get('question'))
    if suspect is None or not question:
        return reply(400, error=_('Pick a suspect and type a question.'))
    if over_limit('case', client_ip()):
        return reply(429, error=_("You're going a bit fast. Please wait a few minutes and try again."))
    row, play = open_play(user)
    if not row:
        return reply(404, error=_('This case is closed. Reload the page for the new one.'))
    # One question at a time: whoever sets busy_until may ask, so a double click can't use up two questions
    mine, busy_until = CasePlay.query.filter_by(id=play.id, accused=None), core.utcnow() + timedelta(seconds=rules.ASK_SECONDS)
    reserved = mine.filter(CasePlay.asked < rules.QUESTIONS, or_(CasePlay.busy_until.is_(None),
                                                                CasePlay.busy_until < core.utcnow())).update(
        {CasePlay.busy_until: busy_until}, synchronize_session=False)
    db.session.commit()
    if not reserved:
        return reply(409, error=_('You have no questions left, or the last one is still being answered.'))
    db.session.refresh(play)
    talk, asked, play_id, lang = json.loads(play.talk_json), play.asked, play.id, current_language()
    case, claim = json.loads(row.case_json), texts_of(row, lang)['claims'][suspect]
    db.session.commit()  # Gives the connection back while the AI thinks
    mine = CasePlay.query.filter_by(id=play_id, accused=None, busy_until=busy_until)
    try:
        answer = core.answer_suspect(case, suspect, claim, LANGUAGE_OPTIONS.get(lang, 'English'),
                                     rules.with_suspect(talk, suspect), question)
    except Exception as error:
        mine.update({CasePlay.busy_until: None}, synchronize_session=False)  # A failed answer costs no question
        db.session.commit()
        save_error(error)
        return reply(502, error=_('The suspect stays silent. Try again; it cost you no question.'))
    saved = mine.update({CasePlay.busy_until: None, CasePlay.asked: asked + 1,
                         CasePlay.talk_json: json.dumps([*talk, [suspect, question, answer]])}, synchronize_session=False)
    db.session.commit()
    if not saved:
        return reply(409, error=_('This case is closed. Reload the page for the new one.'))  # Accused in another tab
    return reply(200, answer=answer, left=rules.QUESTIONS - asked - 1)


@app.route('/case/accuse', methods=['POST'])
def case_accuse():
    user, suspect = current_user(), suspect_sent()
    if not user:
        return redirect(url_for('index'))
    row, play = open_play(user) if suspect is not None else (None, None)
    if not row:
        flash(_('This case is closed. Reload the page for the new one.'), 'warning')
        return redirect(url_for('daily_case'))
    # Only the first accusation counts, also from two tabs at once
    CasePlay.query.filter_by(id=play.id, accused=None).update(
        {CasePlay.accused: suspect, CasePlay.correct: suspect == json.loads(row.case_json)['liar'],
         CasePlay.finished_at: core.utcnow()}, synchronize_session=False)
    db.session.commit()
    return redirect(case_page(row.date, _anchor='verdict'))


def forget_player(user):
    CasePlay.query.filter_by(user_id=user.id).delete()


# ---------- Writing the cases ahead --------------------------------------------------------------------------------

def make_cases(clock=time.monotonic):
    """Write the missing cases of today and the next days, then add missing translations. Returns a summary."""
    started, today = clock(), today_utc()
    made, tries, refused, failed = [], 0, [], None
    # By when the player began, not by the case's date: an earlier case may be in the middle of being played
    CasePlay.query.filter(CasePlay.created_at < core.utcnow() - timedelta(days=rules.KEEP_TALK_DAYS), CasePlay.talk_json != '[]').update(
        {CasePlay.talk_json: '[]'}, synchronize_session=False)
    db.session.commit()
    articles = load_knowledge_base()
    known = [t for topics in MENU.values() for t in topics if t in articles]
    wanted = rules.dates_wanted(today)
    used = {row.topic for row in DailyCase.query.filter(DailyCase.date >= rules.shift(today, -rules.NO_REPEAT_DAYS))}
    have = {d for (d,) in db.session.query(DailyCase.date).filter(DailyCase.date.in_(wanted))}
    db.session.commit()
    try:
        missing = [d for d in wanted if d not in have]
        while missing and tries < rules.MAX_TRIES and clock() - started < rules.RUN_SECONDS:
            # Several topics at once: a try takes half a minute, and about half of them pass every check
            topics = []
            for _try in range(min(rules.TRIES_AT_ONCE, len(missing) + 1, rules.MAX_TRIES - tries)):
                topics.append(random.choice(rules.topics_to_try(known, used, [daily_topic(d) for d in wanted])))
                used.add(topics[-1])
            tries += len(topics)
            with ThreadPoolExecutor(len(topics)) as pool:
                jobs = [pool.submit(core.write_case, topic, articles[topic]) for topic in topics]
            for topic, job in zip(topics, jobs):
                if job.exception():
                    failed = job.exception()
                    continue
                case, problems = job.result()
                refused += problems
                if problems or not missing:
                    continue
                date = missing.pop(0)
                db.session.add(DailyCase(date=date, topic=topic, case_json=json.dumps(case), created_at=core.utcnow(),
                                         texts_json=json.dumps({'en': case_text(case)})))
                try:
                    db.session.commit()
                    made.append(date)
                except IntegrityError:
                    db.session.rollback()  # Another run wrote this date's case meanwhile
            if failed:
                break  # After keeping the good ones: more calls may fail the same way
        translate_cases(wanted)
        if failed:
            raise failed
    except Exception as error:
        db.session.rollback()
        save_error(error)  # Shown on /admin; the next run tries again
        return {'made': made, 'tries': tries, 'error': describe_error(error)}
    return {'made': made, 'tries': tries, 'refused': refused}


def translate_cases(dates):
    """Fill in the languages the cases of these dates lack, all languages of a case at once."""
    for row in DailyCase.query.filter(DailyCase.date.in_(dates)).all():
        row_id, case, texts = row.id, json.loads(row.case_json), json.loads(row.texts_json)
        db.session.commit()
        missing = [lang for lang in UI_LANGUAGES if lang not in texts]
        if not missing:
            continue
        with ThreadPoolExecutor(len(missing)) as pool:
            jobs = {lang: pool.submit(core.translate_case, case, LANGUAGE_OPTIONS[lang]) for lang in missing}
        done = {lang: job.result() for lang, job in jobs.items() if not job.exception()}
        DailyCase.query.filter_by(id=row_id).update({DailyCase.texts_json: json.dumps({**texts, **done})})
        db.session.commit()
        failed = [job.exception() for job in jobs.values() if job.exception()]
        if failed:
            raise failed[0]


@app.route('/cron/daily-case')
def cron_daily_case():
    """Called by Vercel's cron every 6 hours (vercel.json); does nothing when the coming days have their case."""
    require_cron_secret()
    return jsonify(record_cron_run('daily-case', make_cases()))


# ---------- The owner's view ---------------------------------------------------------------------------------------

def recent_cases(limit=10):
    """The newest cases with how players did, for /admin."""
    rows = (db.session.query(DailyCase, func.count(CasePlay.accused), func.count(CasePlay.id).filter(CasePlay.correct.is_(True)))
            .outerjoin(CasePlay, CasePlay.case_id == DailyCase.id).group_by(DailyCase.id)
            .order_by(DailyCase.date.desc()).limit(limit))
    return [{'row': row, 'case': json.loads(row.case_json), 'languages': len(json.loads(row.texts_json)),
             'finished': finished, 'caught': caught} for row, finished, caught in rows]


@app.route('/admin/case/<int:case_id>/remove', methods=['POST'])
def admin_remove_case(case_id):
    """Take a bad case away, with everyone's go at it. The next timer writes another for that date."""
    from views.admin import is_admin
    row = db.session.get(DailyCase, case_id)
    if not is_admin(current_user()) or not row:
        abort(404)
    CasePlay.query.filter_by(case_id=case_id).delete()
    db.session.delete(row)
    db.session.commit()
    _visitor_case.clear()
    _archive.clear()
    flash('The case is removed.', 'success')
    return redirect(url_for('admin', _anchor='cases'))
