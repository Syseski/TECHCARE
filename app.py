from flask import Flask, render_template, request, redirect, url_for, session, flash, abort
from datetime import datetime
from functools import wraps
import os

app = Flask(__name__)
app.config['TEMPLATES_AUTO_RELOAD'] = True
app.secret_key = os.environ.get('TECHCARE_SECRET', 'change-this-demo-secret-key')
ADMIN_PASSWORD = os.environ.get('TECHCARE_ADMIN_PASSWORD', 'techcare123')

TOPICS = {
    'cannot-turn-on': {
        'name': 'Cannot Turn On',
        'count': 14,
        'icon': '⚡',
        'tag': 'POWER ISSUE',
        'description': 'Computer fails to power on or shows no power response.',
        'keywords': 'power dead battery charger adapter psu blinking indicator off boot'
    },
    'no-display': {
        'name': 'No Display',
        'count': 11,
        'icon': '▣',
        'tag': 'DISPLAY ISSUE',
        'description': 'Computer turns on, lights or fans run, but the screen stays blank.',
        'keywords': 'screen blank monitor black graphics logo bios boot device cable'
    },
    'overheating': {
        'name': 'Overheating',
        'count': 12,
        'icon': '♨',
        'tag': 'THERMAL ISSUE',
        'description': 'Computer runs excessively hot, fan is loud, or shuts down unexpectedly.',
        'keywords': 'hot heat fan loud dust vent thermal shutdown slow performance'
    }
}

# Source: ISP543 HARDWARE TROUBLESHOOTING EXPERT SYSTEM, section 4.4 Knowledge Rules.
# Question wording is a user-friendly conversion of each IF condition, not a new rule.
RULES = [
    {'id': 1, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator off AND connection loose', 'question': 'The computer cannot turn on, the power indicator is off, and the power connection is loose. Is this true?', 'cause': 'Loose or damaged power connection', 'action': 'Check power connections.'},
    {'id': 2, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator off AND cable OR adapter damaged', 'question': 'The computer cannot turn on, the indicator is off, and the cable or adapter is damaged. Is this true?', 'cause': '', 'action': 'Inspect the cable and adapter.'},
    {'id': 3, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator off AND connection fine', 'question': 'The computer cannot turn on, the indicator is off, but the power connection is fine. Is this true?', 'cause': 'Adapter not supplying power', 'action': 'Try another outlet, bypass the power strip, and test a known working adapter.'},
    {'id': 4, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator off', 'question': 'The computer cannot turn on and the power indicator is off. Is this true?', 'cause': '', 'action': 'Disconnect all external devices.'},
    {'id': 5, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator off AND R1-R4 failed', 'question': 'The computer cannot turn on, the indicator is off, and troubleshooting steps in Rules 1–4 have failed. Is this true?', 'cause': '', 'action': 'Perform a hard reset; contact technical support if needed.'},
    {'id': 6, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator on AND screen blank', 'question': 'The power indicator is on but the screen is blank. Is this true?', 'cause': 'Problem should be reclassified as No Display', 'action': 'Continue troubleshooting under the No Display category.', 'reclassify': 'no-display'},
    {'id': 7, 'topic': 'cannot-turn-on', 'if': 'Laptop has removable battery AND powers on without battery', 'question': 'Does the laptop have a removable battery and power on when the battery is removed?', 'cause': 'Battery-related problem', 'action': 'Contact support.'},
    {'id': 8, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND indicator blinking', 'question': 'The computer cannot turn on and the power indicator is blinking. Is this true?', 'cause': 'Hardware component malfunction', 'action': 'Disconnect external devices, perform a hard reset, run diagnostics, and contact technical support.'},
    {'id': 9, 'topic': 'cannot-turn-on', 'if': 'Desktop AND PSU test (BIST) LED stays off', 'question': 'Is this a desktop, and does the PSU BIST test LED stay off?', 'cause': 'Faulty power supply', 'action': 'Contact support.'},
    {'id': 10, 'topic': 'cannot-turn-on', 'if': 'Desktop AND PSU test LED turns on', 'question': 'Is this a desktop, and does the PSU test LED turn on?', 'cause': 'PSU working', 'action': 'Perform an RTC reset.'},
    {'id': 11, 'topic': 'cannot-turn-on', 'if': 'Cannot turn on AND battery not charged for a long time', 'question': 'Has the battery not been charged for a long time?', 'cause': '', 'action': 'Connect power and charge overnight.'},
    {'id': 12, 'topic': 'cannot-turn-on', 'if': 'Diagnostic result = failed', 'question': 'Did the hardware diagnostic result show Failed?', 'cause': 'Hardware malfunction', 'action': 'Contact technical support.'},
    {'id': 13, 'topic': 'cannot-turn-on', 'if': 'Diagnostic result = passed AND still cannot turn on', 'question': 'Did diagnostics pass, but the computer still cannot turn on?', 'cause': 'Battery or power-related problem', 'action': 'Repeat troubleshooting with a known good adapter.'},
    {'id': 14, 'topic': 'cannot-turn-on', 'if': 'Any action leads to successful boot', 'question': 'Did any troubleshooting action lead to a successful boot?', 'cause': 'Problem resolved if boot is successful', 'action': 'No further troubleshooting is required if the computer boots successfully.'},
    {'id': 15, 'topic': 'no-display', 'if': 'No display AND computer boots (lights, fans)', 'question': 'Is the screen blank while the computer appears to boot (lights or fans are on)?', 'cause': '', 'action': 'Connect an external monitor.'},
    {'id': 16, 'topic': 'no-display', 'if': 'External monitor works', 'question': 'Does the external monitor display an image?', 'cause': 'Faulty laptop display or driver', 'action': 'Update the display driver.'},
    {'id': 17, 'topic': 'no-display', 'if': 'External monitor also blank', 'question': 'Is the external monitor also blank?', 'cause': 'Graphics or system board problem', 'action': 'Perform a hard reset.'},
    {'id': 18, 'topic': 'no-display', 'if': 'Desktop OR external monitor', 'question': 'Are you troubleshooting a desktop or using an external monitor?', 'cause': '', 'action': 'Check the cable at both ends, swap the cable, and select the correct input source.'},
    {'id': 19, 'topic': 'no-display', 'if': 'No display AND monitor works on another computer', 'question': 'Does the monitor work when connected to another computer?', 'cause': 'Computer graphics side', 'action': 'The problem is likely on the computer graphics side.', 'else_action': 'Run the monitor self-test.'},
    {'id': 20, 'topic': 'no-display', 'if': 'No display', 'question': 'Is there still no display?', 'cause': '', 'action': 'Perform a hard reset.'},
    {'id': 21, 'topic': 'no-display', 'if': 'Blank screen AND cannot reach OS', 'question': 'Is the screen blank and are you unable to reach the operating system?', 'cause': '', 'action': 'Run hardware diagnostics.'},
    {'id': 22, 'topic': 'no-display', 'if': 'Stuck at manufacturer logo OR boot device not found', 'question': 'Is the computer stuck at the manufacturer logo or showing “Boot device not found”?', 'cause': 'Boot device not found or OS corruption', 'action': 'Restart and check the BIOS boot order.'},
    {'id': 23, 'topic': 'no-display', 'if': 'Diagnostic = failed', 'question': 'Did the hardware diagnostic show Failed?', 'cause': '', 'action': 'Contact support.'},
    {'id': 24, 'topic': 'no-display', 'if': 'Hard reset, external monitor and EC/RTC reset tried AND still blank', 'question': 'Have you tried a hard reset, external monitor, and EC/RTC reset, but the screen is still blank?', 'cause': '', 'action': 'Contact support.'},
    {'id': 25, 'topic': 'no-display', 'if': 'Boots successfully AND normal display AND normal operating temperature', 'question': 'Does the computer boot successfully, show a normal display, and operate at a normal temperature?', 'cause': 'Problem resolved', 'action': 'The problem is resolved.'},
    {'id': 26, 'topic': 'overheating', 'if': 'Overheating AND airflow = blocked vents', 'question': 'Is the computer overheating because the air vents are blocked?', 'cause': '', 'action': 'Clear the obstruction and clean the vents.'},
    {'id': 27, 'topic': 'overheating', 'if': 'Overheating AND airflow = dust accumulation', 'question': 'Is the computer overheating and is there dust accumulation in the vents?', 'cause': '', 'action': 'Turn off and unplug the computer, then clean the vents with a can of compressed air.'},
    {'id': 28, 'topic': 'overheating', 'if': 'Overheating AND fan = not spinning', 'question': 'Is the computer overheating and is the cooling fan not spinning?', 'cause': 'Faulty cooling fan', 'action': 'Run a fan diagnostic.'},
    {'id': 29, 'topic': 'overheating', 'if': 'Fan diagnostic = failed', 'question': 'Did the fan diagnostic fail?', 'cause': '', 'action': 'Contact technical support.'},
    {'id': 30, 'topic': 'overheating', 'if': 'Fan = unusually loud', 'question': 'Is the cooling fan unusually loud?', 'cause': '', 'action': 'Check the vents and dust.'},
    {'id': 31, 'topic': 'overheating', 'if': 'Overheating during light use AND vents clean AND fan diagnostic passed', 'question': 'Does the computer overheat during light use even though the vents are clean and the fan diagnostic passed?', 'cause': 'Faulty heat sink or thermal material', 'action': 'Contact support.'},
    {'id': 32, 'topic': 'overheating', 'if': 'Overheating with shutdown or performance issues', 'question': 'Does overheating occur together with unexpected shutdowns or performance issues?', 'cause': '', 'action': 'Update BIOS and drivers, set the fan mode, and run a fan diagnostic.'},
    {'id': 33, 'topic': 'overheating', 'if': 'Laptop on soft surface OR room above 35 Celsius', 'question': 'Is the laptop on a soft surface or is the room temperature above 35°C?', 'cause': '', 'action': 'Move the laptop to a hard, flat surface or a cooler room.'},
    {'id': 34, 'topic': 'overheating', 'if': 'Unexpected shutdown AND computer not hot', 'question': 'Does the computer shut down unexpectedly without feeling hot?', 'cause': 'Possible battery or power problem', 'action': 'Check the adapter and run diagnostics.'},
    {'id': 35, 'topic': 'overheating', 'if': 'Unexpected shutdown AND overheating symptoms', 'question': 'Does the computer shut down unexpectedly with signs of overheating?', 'cause': 'Problem should be reclassified as Overheating', 'action': 'Continue troubleshooting under the Overheating category.', 'reclassify': 'overheating'},
    {'id': 36, 'topic': 'overheating', 'if': 'Overheating AND vents cleaned AND temperature normal', 'question': 'After cleaning the vents, has the temperature returned to normal?', 'cause': 'Problem resolved', 'action': 'The problem is resolved.'},
    {'id': 37, 'topic': 'overheating', 'if': 'Overheating persists after cleaning and diagnostics', 'question': 'Does overheating continue after cleaning and diagnostics?', 'cause': '', 'action': 'Contact technical support.'},
]

RECORDS = []
FEEDBACKS = []


def expert_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get('expert'):
            return redirect(url_for('expert_login'))
        return fn(*args, **kwargs)
    return wrapper


@app.context_processor
def globals_for_templates():
    in_progress = {}
    for slug in TOPICS:
        ans = session.get('answers_' + slug, {})
        if ans:
            in_progress[slug] = len(ans)
    return {
        'topics': TOPICS,
        'year': datetime.now().year,
        'in_progress': in_progress,
        'is_expert': bool(session.get('expert')),
        'history_count': len(RECORDS),
        'feedback_count': len(FEEDBACKS),
    }


@app.route('/')
def home():
    return render_template('home.html', title='Home', records=len(RECORDS))


@app.route('/diagnostics')
def diagnostics():
    return render_template('topics.html', title='Choose a diagnostic topic')


@app.route('/diagnose/<slug>', methods=['GET', 'POST'])
def diagnose(slug):
    if slug not in TOPICS:
        abort(404)

    key = 'answers_' + slug
    answers = session.get(key, {})
    rules = [r for r in RULES if r['topic'] == slug]

    if request.method == 'POST':
        rid = request.form.get('rule_id')
        ans = request.form.get('answer')
        if ans not in ('Yes', 'No') or not any(str(r['id']) == rid for r in rules):
            abort(400)
        answers[rid] = ans
        session[key] = answers
        session.modified = True
        return redirect(url_for('diagnose', slug=slug))

    current = next((r for r in rules if str(r['id']) not in answers), None)
    if current is None:
        matched = [r for r in rules if answers.get(str(r['id'])) == 'Yes']
        else_branches = [
            {'rule_id': r['id'], 'action': r['else_action']}
            for r in rules
            if answers.get(str(r['id'])) == 'No' and r.get('else_action')
        ]
        qa_log = [
            {
                'rule_id': r['id'],
                'question': r['question'],
                'if': r['if'],
                'answer': answers.get(str(r['id']), 'No'),
            }
            for r in rules
        ]
        record = {
            'id': len(RECORDS) + 1,
            'topic': slug,
            'created': datetime.now().strftime('%d %b %Y, %I:%M %p'),
            'answers': answers.copy(),
            'matched': matched,
            'else_branches': else_branches,
            'qa_log': qa_log,
            'feedback_rating': None,
        }
        RECORDS.append(record)
        session.pop(key, None)
        return redirect(url_for('result', record_id=record['id']))

    answered_list = [
        {
            'step': idx + 1,
            'rule_id': r['id'],
            'question': r['question'],
            'answer': answers[str(r['id'])],
        }
        for idx, r in enumerate(rules)
        if str(r['id']) in answers
    ]
    yes_count = sum(1 for item in answered_list if item['answer'] == 'Yes')
    no_count = sum(1 for item in answered_list if item['answer'] == 'No')
    progress = round(len(answers) / len(rules) * 100)

    return render_template(
        'diagnostic.html',
        title='Diagnostic assistant',
        slug=slug,
        topic=TOPICS[slug],
        question=current,
        step=len(answers) + 1,
        total=len(rules),
        progress=progress,
        answered_list=answered_list,
        yes_count=yes_count,
        no_count=no_count,
        can_go_back=len(answered_list) > 0,
    )


@app.route('/diagnose/<slug>/back', methods=['POST'])
def diagnose_back(slug):
    if slug not in TOPICS:
        abort(404)
    key = 'answers_' + slug
    answers = session.get(key, {})
    rules = [r for r in RULES if r['topic'] == slug]
    answered_ids = [str(r['id']) for r in rules if str(r['id']) in answers]
    if answered_ids:
        answers.pop(answered_ids[-1], None)
        session[key] = answers
        session.modified = True
    return redirect(url_for('diagnose', slug=slug))


@app.route('/new-session/<slug>')
def new_session(slug):
    if slug not in TOPICS:
        abort(404)
    session.pop('answers_' + slug, None)
    return redirect(url_for('diagnose', slug=slug))


@app.route('/result/<int:record_id>')
def result(record_id):
    row = next((x for x in RECORDS if x['id'] == record_id), None)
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
    rows = list(reversed(RECORDS))
    total_matched = sum(len(r['matched']) for r in rows)
    return render_template(
        'history.html',
        title='Consultation history',
        rows=rows,
        total_matched=total_matched,
        feedback_submitted=request.args.get('feedback_submitted') == '1',
    )


@app.route('/feedback/submit/<int:record_id>', methods=['POST'])
def submit_feedback(record_id):
    row = next((x for x in RECORDS if x['id'] == record_id), None)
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

    name = request.form.get('name', '').strip() or 'Anonymous'
    helpful = request.form.get('helpful', 'Yes').strip()
    comment = request.form.get('comment', '').strip()
    try:
        rating = int(request.form.get('rating', '0'))
    except ValueError:
        rating = 0

    if rating < 1 or rating > 5 or not comment:
        flash('Please provide a star rating and comment.', 'error')
        return redirect(target_url)

    FEEDBACKS.append({
        'id': len(FEEDBACKS) + 1,
        'record_id': record_id,
        'topic': row['topic'],
        'category': TOPICS[row['topic']]['name'],
        'name': name[:60],
        'rating': rating,
        'helpful': helpful if helpful in ('Yes', 'Partially', 'No') else 'Yes',
        'comment': comment[:500],
        'created': datetime.now().strftime('%d %b %Y, %I:%M %p'),
    })
    row['feedback_rating'] = rating

    if source == 'result':
        return redirect(url_for('result', record_id=record_id, feedback_submitted=1))
    return redirect(url_for('history', feedback_submitted=1))


@app.route('/feedback')
def feedback():
    items = list(reversed(FEEDBACKS))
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


@app.route('/expert/login', methods=['GET', 'POST'])
def expert_login():
    if session.get('expert'):
        return redirect(url_for('expert_dashboard'))
    if request.method == 'POST':
        if request.form.get('password') == ADMIN_PASSWORD:
            session['expert'] = True
            flash('Selamat datang ke Expert Workspace.', 'success')
            return redirect(url_for('expert_dashboard'))
        flash('Password tidak tepat. Sila cuba lagi.', 'error')
    return render_template('expert_login.html', title='Expert login')


@app.route('/expert/logout')
def expert_logout():
    session.pop('expert', None)
    flash('Anda telah log keluar daripada Expert Workspace.', 'success')
    return redirect(url_for('home'))


@app.route('/expert')
@expert_required
def expert_dashboard():
    return render_template(
        'expert_dashboard.html',
        title='Expert workspace',
        rules=RULES,
        configured=len(RULES),
        records=len(RECORDS),
    )


@app.route('/expert/rules/<int:rid>', methods=['GET', 'POST'])
@expert_required
def edit_rule(rid):
    rule = next((r for r in RULES if r['id'] == rid), None)
    if not rule:
        abort(404)
    if request.method == 'POST':
        rule['question'] = request.form.get('question', rule['question']).strip()
        rule['cause'] = request.form.get('cause', '').strip()
        rule['action'] = request.form.get('action', '').strip()
        flash(f'Rule R{rid:02d} dikemas kini dalam sesi demo.', 'success')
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
    return render_template(
        'preview.html',
        title='Knowledge preview',
        slug=slug,
        topic=TOPICS[slug],
        rules=[r for r in RULES if r['topic'] == slug],
    )


@app.errorhandler(404)
def missing(e):
    return render_template('404.html', title='Not found'), 404


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=False)
