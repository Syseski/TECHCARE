from datetime import datetime, timedelta
from functools import wraps
import os
import secrets

from flask import (
    Flask,
    abort,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

import database as db
from engines.backward_adapter import (
    KB as BACKWARD_KB,
    get_category_hypotheses,
    step_backward_chaining,
)
from engines.forward_chaining import (
    CATEGORY_BASE_FACT,
    CATEGORY_SYMPTOMS,
    get_rules as get_forward_rules,
    rule_to_text,
    run_forward_chaining,
)

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=30)
app.secret_key = os.environ.get('TECHCARE_SECRET', 'techcare-isp543-dev-secret-key')
ADMIN_PASSWORD = os.environ.get('TECHCARE_ADMIN_PASSWORD', 'techcare123')

# Initialize SQLite database on startup
db.init_db()

TOPICS = {
    'cannot-turn-on': {
        'name': 'Cannot Turn On',
        'count': 14,
        'icon': '⚡',
        'tag': 'POWER ISSUE',
        'description': 'Computer fails to power on or shows no power response.',
    },
    'no-display': {
        'name': 'No Display',
        'count': 12,
        'icon': '▣',
        'tag': 'DISPLAY ISSUE',
        'description': 'Computer turns on, lights or fans run, but the screen stays blank.',
    },
    'overheating': {
        'name': 'Overheating',
        'count': 12,
        'icon': '♨',
        'tag': 'THERMAL ISSUE',
        'description': 'Computer runs excessively hot, fan is loud, or shuts down unexpectedly.',
    },
}


def get_current_user():
    uid = session.get('user_id')
    if not uid:
        return None
    return db.get_user_by_id(uid)


def get_guest_token():
    token = request.cookies.get('techcare_guest') or session.get('guest_token')
    if not token:
        token = secrets.token_hex(16)
        session['guest_token'] = token
    return token


@app.after_request
def attach_guest_cookie(response):
    token = request.cookies.get('techcare_guest') or session.get('guest_token')
    if token and not request.cookies.get('techcare_guest'):
        response.set_cookie(
            'techcare_guest',
            token,
            max_age=60 * 60 * 24 * 90,
            httponly=True,
            samesite='Lax',
        )
    return response


def expert_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        user = get_current_user()
        if not (session.get('expert') or (user and user['role'] == 'expert')):
            return redirect(url_for('expert_login'))
        return fn(*args, **kwargs)
    return wrapper


@app.context_processor
def globals_for_templates():
    user = get_current_user()
    is_expert = bool(session.get('expert') or (user and user['role'] == 'expert'))
    guest_token = request.cookies.get('techcare_guest') or session.get('guest_token')

    in_progress = {}
    for slug in TOPICS:
        bc_ans = session.get('bc_answers_' + slug, {})
        if bc_ans:
            in_progress[slug] = len(bc_ans)

    if is_expert:
        visible_sessions = db.list_sessions(include_all=True)
    elif user:
        visible_sessions = db.list_sessions(user_id=user['id'])
    elif guest_token:
        visible_sessions = db.list_sessions(guest_token=guest_token)
    else:
        visible_sessions = []

    return {
        'topics': TOPICS,
        'year': datetime.now().year,
        'in_progress': in_progress,
        'current_user': user,
        'is_expert': is_expert,
        'history_count': len(visible_sessions),
        'feedback_count': len(db.list_feedbacks()),
        'total_sessions_all': db.count_all_sessions(),
    }


@app.route('/')
def home():
    return render_template('home.html', title='Home', records=db.count_all_sessions())


@app.route('/diagnostics')
def diagnostics():
    return render_template('topics.html', title='Choose a diagnostic topic')


# --------------------------------------------------------------------------- #
# USER AUTHENTICATION (Optional Login & Register)                             #
# --------------------------------------------------------------------------- #
@app.route('/login', methods=['GET', 'POST'])
def user_login():
    if get_current_user():
        return redirect(url_for('history'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = db.authenticate_user(username, password)
        if user:
            session.permanent = True
            session['user_id'] = user['id']
            if user['role'] == 'expert':
                session['expert'] = True
            flash(f"Welcome back, {user['username']}!", 'success')
            return redirect(url_for('expert_dashboard' if user['role'] == 'expert' else 'history'))
        flash('Invalid username or password. Please try again.', 'error')

    return render_template('user_login.html', title='Sign in')


@app.route('/register', methods=['GET', 'POST'])
def user_register():
    if get_current_user():
        return redirect(url_for('history'))

    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        confirm = request.form.get('confirm_password', '')

        if len(username) < 3:
            flash('Username must be at least 3 characters.', 'error')
            return redirect(url_for('user_register'))
        if len(password) < 6:
            flash('Password must be at least 6 characters.', 'error')
            return redirect(url_for('user_register'))
        if password != confirm:
            flash('Passwords do not match.', 'error')
            return redirect(url_for('user_register'))

        user = db.create_user(username, password, role='user')
        if not user:
            flash('That username is already taken. Please choose another.', 'error')
            return redirect(url_for('user_register'))

        session.permanent = True
        session['user_id'] = user['id']
        flash(f"Account created! Welcome to TECHCARE, {user['username']}.", 'success')
        return redirect(url_for('diagnostics'))

    return render_template('user_register.html', title='Create account')


@app.route('/logout')
def user_logout():
    session.pop('user_id', None)
    session.pop('expert', None)
    flash('You have been signed out.', 'success')
    return redirect(url_for('home'))


# --------------------------------------------------------------------------- #
# MODE 1: BACKWARD CHAINING (Goal-Driven + WHY / HOW Explanation Facility)    #
# --------------------------------------------------------------------------- #
@app.route('/diagnose/<slug>', methods=['GET', 'POST'])
def diagnose(slug):
    if slug not in TOPICS:
        abort(404)

    ans_key = 'bc_answers_' + slug
    order_key = 'bc_order_' + slug
    hyp_key = 'bc_hyp_' + slug

    # Allow setting or clearing a suspected hypothesis via query param
    if 'hypothesis' in request.args:
        hyp = request.args.get('hypothesis', '').strip().upper()
        if hyp and hyp in BACKWARD_KB.diagnoses:
            session[hyp_key] = hyp
        else:
            session.pop(hyp_key, None)
        session.pop(ans_key, None)
        session.pop(order_key, None)
        session.modified = True
        return redirect(url_for('diagnose', slug=slug))

    answers = session.get(ans_key, {})
    order = session.get(order_key, [])
    hypothesis = session.get(hyp_key)

    if request.method == 'POST':
        qid = request.form.get('qid', '').strip()
        ans = request.form.get('answer', '').strip().lower()
        if qid not in BACKWARD_KB.questions or ans not in ('yes', 'no'):
            abort(400)
        answers[qid] = ans
        if qid not in order:
            order.append(qid)
        session[ans_key] = answers
        session[order_key] = order
        session.modified = True
        return redirect(url_for('diagnose', slug=slug))

    step_data = step_backward_chaining(slug, answers, hypothesis=hypothesis)

    if step_data['done']:
        user = get_current_user()
        guest_token = None if user else get_guest_token()
        structured = step_data['structured']
        is_confirmed = step_data['status'] == 'confirmed'

        payload = {
            'engine': 'backward',
            'status': step_data['status'],
            'diagnosis_id': structured.get('diagnosis_id', ''),
            'diagnosis': structured.get('diagnosis', 'No diagnosis reached'),
            'solution': structured.get('solution', ''),
            'rule_id': structured.get('rule_id', ''),
            'supporting_conditions': structured.get('supporting_conditions', []),
            'sources': structured.get('sources', []),
            'how_text': step_data['how_text'],
            'ruled_out_items': step_data['ruled_out_items'],
            'rejected_hypothesis': step_data.get('rejected_hypothesis'),
        }

        record_id = db.save_diagnostic_session(
            user_id=user['id'] if user else None,
            guest_token=guest_token,
            topic_slug=slug,
            engine_mode='backward',
            answered_count=len(step_data['qa_log']),
            matched_rule=structured.get('rule_id', ''),
            final_code=structured.get('diagnosis_id', ''),
            possible_cause=structured.get('diagnosis', 'No diagnosis reached'),
            troubleshooting_action=structured.get('solution', ''),
            final_recommendation='Confirmed' if is_confirmed else 'Unresolved',
            result_payload=payload,
            answers_log=step_data['qa_log'],
        )

        session.pop(ans_key, None)
        session.pop(order_key, None)
        session.pop(hyp_key, None)
        return redirect(url_for('result', record_id=record_id))

    answered = step_data['user_answered']
    # Estimate smooth progress (typical backward branch takes 3-6 questions)
    est_total = max(len(answered) + 2, 5)
    progress = min(92, round((len(answered) / est_total) * 100))

    return render_template(
        'diagnostic.html',
        title='Guided diagnosis (Backward Chaining)',
        slug=slug,
        topic=TOPICS[slug],
        question=step_data['question'],
        why=step_data['why'],
        step=len(answered) + 1,
        progress=progress,
        answered_list=answered,
        can_go_back=len(order) > 0,
        hypotheses=get_category_hypotheses(slug),
        active_hypothesis=hypothesis,
        rejected_hypothesis=step_data.get('rejected_hypothesis'),
    )


@app.route('/diagnose/<slug>/back', methods=['POST'])
def diagnose_back(slug):
    if slug not in TOPICS:
        abort(404)
    ans_key = 'bc_answers_' + slug
    order_key = 'bc_order_' + slug
    answers = session.get(ans_key, {})
    order = session.get(order_key, [])
    if order:
        last_qid = order.pop()
        answers.pop(last_qid, None)
        session[ans_key] = answers
        session[order_key] = order
        session.modified = True
    return redirect(url_for('diagnose', slug=slug))


@app.route('/new-session/<slug>')
def new_session(slug):
    if slug not in TOPICS:
        abort(404)
    session.pop('bc_answers_' + slug, None)
    session.pop('bc_order_' + slug, None)
    session.pop('bc_hyp_' + slug, None)
    return redirect(url_for('diagnose', slug=slug))


# --------------------------------------------------------------------------- #
# MODE 2: FORWARD CHAINING (Data-Driven Symptom Engine, CT/ND/OH Rules)       #
# --------------------------------------------------------------------------- #
@app.route('/diagnose/<slug>/forward', methods=['GET', 'POST'])
def diagnose_forward(slug):
    if slug not in TOPICS:
        abort(404)

    symptoms = CATEGORY_SYMPTOMS.get(slug, [])

    if request.method == 'POST':
        selected = set(request.form.getlist('symptoms'))
        answers = {CATEGORY_BASE_FACT[slug]: True}
        answers_log = []

        for key, label in symptoms:
            is_checked = key in selected
            answers[key] = is_checked
            answers_log.append({
                'rule_code': key,
                'question_text': label,
                'answer': 'yes' if is_checked else 'no',
                'answer_label': 'Observed (Yes)' if is_checked else 'Not observed (No)',
                'next_rule_code': '',
            })

        overrides = db.get_rule_overrides()
        fc_res = run_forward_chaining(answers, overrides=overrides)

        user = get_current_user()
        guest_token = None if user else get_guest_token()

        fired = fc_res['fired_rules']
        matched_ids = ', '.join(r['id'] for r in fired)
        causes_text = '; '.join(fc_res['causes']) if fc_res['causes'] else 'Recommended troubleshooting actions'
        actions_text = ' | '.join(fc_res['actions']) if fc_res['actions'] else ''

        payload = {
            'engine': 'forward',
            'facts': fc_res['facts'],
            'fired_rules': fired,
            'causes': fc_res['causes'],
            'actions': fc_res['actions'],
            'reclassified': fc_res['reclassified'],
            'resolved': fc_res['resolved'],
        }

        record_id = db.save_diagnostic_session(
            user_id=user['id'] if user else None,
            guest_token=guest_token,
            topic_slug=slug,
            engine_mode='forward',
            answered_count=len(selected),
            matched_rule=matched_ids[:100],
            final_code=fired[0]['id'] if fired else '',
            possible_cause=causes_text[:250],
            troubleshooting_action=actions_text,
            final_recommendation='Resolved' if fc_res['resolved'] else f'{len(fired)} rule(s) fired',
            result_payload=payload,
            answers_log=answers_log,
        )
        return redirect(url_for('result', record_id=record_id))

    return render_template(
        'diagnostic_forward.html',
        title='Symptom scan (Forward Chaining)',
        slug=slug,
        topic=TOPICS[slug],
        symptoms=symptoms,
    )


# --------------------------------------------------------------------------- #
# RESULTS, HISTORY & SESSION-LINKED FEEDBACK                                  #
# --------------------------------------------------------------------------- #
@app.route('/result/<int:record_id>')
def result(record_id):
    row = db.get_session_record(record_id)
    if not row:
        abort(404)
    return render_template(
        'result.html',
        title='Diagnosis result',
        row=row,
        topic=TOPICS[row['topic']],
        feedback_submitted=request.args.get('feedback_submitted') == '1',
    )


@app.route('/history')
def history():
    user = get_current_user()
    is_expert = bool(session.get('expert') or (user and user['role'] == 'expert'))
    guest_token = request.cookies.get('techcare_guest') or session.get('guest_token')

    if is_expert:
        rows = db.list_sessions(include_all=True)
    elif user:
        rows = db.list_sessions(user_id=user['id'])
    elif guest_token:
        rows = db.list_sessions(guest_token=guest_token)
    else:
        rows = []

    backward_count = sum(1 for r in rows if r['engine_mode'] == 'backward')
    forward_count = sum(1 for r in rows if r['engine_mode'] == 'forward')

    return render_template(
        'history.html',
        title='Consultation history',
        rows=rows,
        backward_count=backward_count,
        forward_count=forward_count,
        feedback_submitted=request.args.get('feedback_submitted') == '1',
    )


@app.route('/feedback/submit/<int:record_id>', methods=['POST'])
def submit_feedback(record_id):
    row = db.get_session_record(record_id)
    if not row:
        abort(404)

    source = request.form.get('source', 'history')
    target_url = (
        url_for('result', record_id=record_id)
        if source == 'result'
        else url_for('history')
    )

    if row.get('feedback_rating') is not None:
        flash('Feedback has already been submitted for this session.', 'error')
        return redirect(target_url)

    user = get_current_user()
    default_name = user['username'] if user else 'Anonymous'
    name = request.form.get('name', '').strip() or default_name
    helpful = request.form.get('helpful', 'Yes').strip()
    comment = request.form.get('comment', '').strip()
    try:
        rating = int(request.form.get('rating', '0'))
    except ValueError:
        rating = 0

    if rating < 1 or rating > 5 or not comment:
        flash('Please provide a star rating and comment.', 'error')
        return redirect(target_url)

    saved = db.save_feedback(
        session_id=record_id,
        user_id=user['id'] if user else None,
        topic_slug=row['topic'],
        category_name=TOPICS[row['topic']]['name'],
        name=name[:60],
        rating=rating,
        helpful=helpful if helpful in ('Yes', 'Partially', 'No') else 'Yes',
        comment=comment[:500],
    )
    if not saved:
        flash('Feedback has already been submitted for this session.', 'error')
        return redirect(target_url)

    if source == 'result':
        return redirect(url_for('result', record_id=record_id, feedback_submitted=1))
    return redirect(url_for('history', feedback_submitted=1))


@app.route('/feedback')
def feedback():
    items = db.list_feedbacks()
    total = len(items)
    avg_rating = round(sum(f['rating'] for f in items) / total, 1) if total else 0
    helpful_count = sum(1 for f in items if f['helpful'] == 'Yes')
    helpful_pct = round(helpful_count / total * 100) if total else 0
    star_breakdown = [
        {
            'star': s,
            'count': sum(1 for f in items if f['rating'] == s),
            'pct': round(sum(1 for f in items if f['rating'] == s) / total * 100) if total else 0,
        }
        for s in range(5, 0, -1)
    ]
    return render_template(
        'feedback.html',
        title='User feedback',
        items=items,
        avg_rating=avg_rating,
        helpful_pct=helpful_pct,
        star_breakdown=star_breakdown,
    )


# --------------------------------------------------------------------------- #
# EXPERT WORKSPACE                                                            #
# --------------------------------------------------------------------------- #
@app.route('/expert/login', methods=['GET', 'POST'])
def expert_login():
    user = get_current_user()
    if session.get('expert') or (user and user['role'] == 'expert'):
        return redirect(url_for('expert_dashboard'))

    if request.method == 'POST':
        password = request.form.get('password', '')
        expert_user = db.authenticate_user('expert', password)
        if expert_user or password == ADMIN_PASSWORD:
            session.permanent = True
            session['expert'] = True
            if expert_user:
                session['user_id'] = expert_user['id']
            flash('Welcome to Expert Workspace.', 'success')
            return redirect(url_for('expert_dashboard'))
        flash('Incorrect password. Please try again.', 'error')

    return render_template('expert_login.html', title='Expert login')


@app.route('/expert/logout')
def expert_logout():
    session.pop('expert', None)
    user = get_current_user()
    if user and user['role'] == 'expert':
        session.pop('user_id', None)
    flash('Signed out from Expert Workspace.', 'success')
    return redirect(url_for('home'))


@app.route('/expert')
@expert_required
def expert_dashboard():
    overrides = db.get_rule_overrides()
    fc_rules = get_forward_rules(overrides)
    for r in fc_rules:
        r['if_display'] = rule_to_text(r).split(' THEN ')[0].replace('IF ', '', 1)

    bc_questions = list(BACKWARD_KB.questions.values())
    bc_diagnoses = list(BACKWARD_KB.diagnoses.values())

    return render_template(
        'expert_dashboard.html',
        title='Expert workspace',
        rules=fc_rules,
        configured=len(fc_rules),
        records=db.count_all_sessions(),
        bc_questions=bc_questions,
        bc_diagnoses=bc_diagnoses,
        bc_rule_count=len(BACKWARD_KB.rules),
    )


@app.route('/expert/rules/<rid>', methods=['GET', 'POST'])
@expert_required
def edit_rule(rid):
    overrides = db.get_rule_overrides()
    fc_rules = get_forward_rules(overrides)
    rule = next((r for r in fc_rules if r['id'].upper() == rid.upper()), None)
    if not rule:
        abort(404)

    rule['if_display'] = rule_to_text(rule).split(' THEN ')[0].replace('IF ', '', 1)

    if request.method == 'POST':
        question = request.form.get('question', rule['question']).strip()
        cause = request.form.get('cause', '').strip()
        action = request.form.get('action', '').strip()
        db.save_rule_override(rule['id'], question, cause, action)
        flash(f"Rule {rule['id']} saved permanently to database.", 'success')
        return redirect(url_for('expert_dashboard'))

    return render_template(
        'rule_edit.html',
        title='Edit rule',
        rule=rule,
        topic=TOPICS[rule['topic']],
    )


@app.route('/expert/preview/<slug>')
@expert_required
def preview(slug):
    if slug not in TOPICS:
        abort(404)
    overrides = db.get_rule_overrides()
    fc_rules = [r for r in get_forward_rules(overrides) if r['topic'] == slug]
    for r in fc_rules:
        r['if_display'] = rule_to_text(r).split(' THEN ')[0].replace('IF ', '', 1)
    return render_template(
        'preview.html',
        title='Knowledge preview',
        slug=slug,
        topic=TOPICS[slug],
        rules=fc_rules,
    )


@app.errorhandler(404)
def missing(e):
    return render_template('404.html', title='Not found'), 404


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
