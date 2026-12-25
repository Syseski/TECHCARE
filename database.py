import json
import os
import sqlite3
from datetime import datetime
from werkzeug.security import generate_password_hash, check_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get('TECHCARE_DB_PATH', os.path.join(BASE_DIR, 'techcare.db'))

RAW_DATABASE_URL = os.environ.get('DATABASE_URL', '').strip()
if RAW_DATABASE_URL.startswith('postgres://'):
    RAW_DATABASE_URL = RAW_DATABASE_URL.replace('postgres://', 'postgresql://', 1)

IS_POSTGRES = bool(RAW_DATABASE_URL)

if IS_POSTGRES:
    import psycopg2
    import psycopg2.extras
    INTEGRITY_ERRORS = (sqlite3.IntegrityError, psycopg2.IntegrityError)
else:
    INTEGRITY_ERRORS = (sqlite3.IntegrityError,)


def _sql(query: str) -> str:
    """Convert SQLite '?' placeholders to PostgreSQL '%s' when using Postgres."""
    if IS_POSTGRES:
        return query.replace('?', '%s')
    return query


def get_db():
    if IS_POSTGRES:
        return psycopg2.connect(RAW_DATABASE_URL, cursor_factory=psycopg2.extras.RealDictCursor)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def _exec(conn, query: str, params=()):
    cur = conn.cursor()
    cur.execute(_sql(query), params)
    return cur


def init_db():
    conn = get_db()
    cur = conn.cursor()

    if IS_POSTGRES:
        statements = [
            """
            CREATE TABLE IF NOT EXISTS users (
                id SERIAL PRIMARY KEY,
                username VARCHAR(50) NOT NULL UNIQUE,
                password VARCHAR(255) NOT NULL,
                role VARCHAR(20) NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'expert')),
                created_at VARCHAR(50) NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS problem_categories (
                id SERIAL PRIMARY KEY,
                slug VARCHAR(50) NOT NULL UNIQUE,
                name VARCHAR(50) NOT NULL,
                total_rules INTEGER NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS diagnostic_sessions (
                id SERIAL PRIMARY KEY,
                user_id INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
                guest_token VARCHAR(64) NULL,
                category_id INTEGER NOT NULL REFERENCES problem_categories(id),
                engine_mode VARCHAR(20) NOT NULL DEFAULT 'backward',
                answered_count INTEGER DEFAULT 0,
                current_rule VARCHAR(20) DEFAULT 'R1',
                matched_rule VARCHAR(120) NULL,
                final_code VARCHAR(20) NULL,
                possible_cause TEXT NULL,
                troubleshooting_action TEXT NULL,
                final_recommendation VARCHAR(100) NULL,
                result_json TEXT NULL,
                status VARCHAR(20) NOT NULL DEFAULT 'completed' CHECK (status IN ('in_progress', 'completed')),
                created_at VARCHAR(50) NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS session_answers (
                id SERIAL PRIMARY KEY,
                session_id INTEGER NOT NULL REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
                rule_code VARCHAR(40) NOT NULL,
                question_text TEXT NULL,
                answer VARCHAR(10) NOT NULL CHECK (answer IN ('yes', 'no')),
                answer_label TEXT NULL,
                next_rule_code VARCHAR(20) NULL,
                created_at VARCHAR(50) NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS feedbacks (
                id SERIAL PRIMARY KEY,
                session_id INTEGER NOT NULL UNIQUE REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
                user_id INTEGER NULL REFERENCES users(id) ON DELETE SET NULL,
                topic_slug VARCHAR(50) NOT NULL,
                category_name VARCHAR(50) NOT NULL,
                name VARCHAR(60) NOT NULL,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                helpful VARCHAR(20) NOT NULL CHECK (helpful IN ('Yes', 'Partially', 'No')),
                comment TEXT NOT NULL,
                created_at VARCHAR(50) NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS rule_overrides (
                rule_id VARCHAR(20) PRIMARY KEY,
                question TEXT NOT NULL,
                cause TEXT NOT NULL DEFAULT '',
                action TEXT NOT NULL DEFAULT '',
                updated_at VARCHAR(50) NOT NULL
            )
            """,
        ]
        for stmt in statements:
            cur.execute(stmt)
    else:
        cur.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'user' CHECK (role IN ('user', 'expert')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS problem_categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                total_rules INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS diagnostic_sessions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NULL,
                guest_token TEXT NULL,
                category_id INTEGER NOT NULL,
                engine_mode TEXT NOT NULL DEFAULT 'backward',
                answered_count INTEGER DEFAULT 0,
                current_rule TEXT DEFAULT 'R1',
                matched_rule TEXT NULL,
                final_code TEXT NULL,
                possible_cause TEXT NULL,
                troubleshooting_action TEXT NULL,
                final_recommendation TEXT NULL,
                result_json TEXT NULL,
                status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('in_progress', 'completed')),
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
                FOREIGN KEY (category_id) REFERENCES problem_categories(id)
            );

            CREATE TABLE IF NOT EXISTS session_answers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL,
                rule_code TEXT NOT NULL,
                question_text TEXT NULL,
                answer TEXT NOT NULL CHECK (answer IN ('yes', 'no')),
                answer_label TEXT NULL,
                next_rule_code TEXT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES diagnostic_sessions(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS feedbacks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id INTEGER NOT NULL UNIQUE,
                user_id INTEGER NULL,
                topic_slug TEXT NOT NULL,
                category_name TEXT NOT NULL,
                name TEXT NOT NULL,
                rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
                helpful TEXT NOT NULL CHECK (helpful IN ('Yes', 'Partially', 'No')),
                comment TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (session_id) REFERENCES diagnostic_sessions(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS rule_overrides (
                rule_id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                cause TEXT NOT NULL DEFAULT '',
                action TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );
        """)

    categories = [
        (1, 'cannot-turn-on', 'Cannot Turn On', 14),
        (2, 'no-display', 'No Display', 12),
        (3, 'overheating', 'Overheating', 12),
    ]
    for cid, slug, name, total in categories:
        if IS_POSTGRES:
            cur.execute(
                """
                INSERT INTO problem_categories (id, slug, name, total_rules)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (id) DO NOTHING
                """,
                (cid, slug, name, total),
            )
        else:
            cur.execute(
                """
                INSERT OR IGNORE INTO problem_categories (id, slug, name, total_rules)
                VALUES (?, ?, ?, ?)
                """,
                (cid, slug, name, total),
            )

    if IS_POSTGRES:
        cur.execute(
            "SELECT setval(pg_get_serial_sequence('problem_categories', 'id'), "
            "COALESCE((SELECT MAX(id) FROM problem_categories), 1))"
        )

    now = datetime.now().strftime('%d %b %Y, %I:%M %p')
    default_expert_pw = os.environ.get('TECHCARE_ADMIN_PASSWORD', 'techcare123')
    seed_users = [
        ('expert', default_expert_pw, 'expert'),
        ('testuser', 'techcare123', 'user'),
    ]
    for uname, raw_pw, role in seed_users:
        cur.execute(_sql('SELECT id FROM users WHERE username = ?'), (uname,))
        existing = cur.fetchone()
        if not existing:
            cur.execute(
                _sql('INSERT INTO users (username, password, role, created_at) VALUES (?, ?, ?, ?)'),
                (uname, generate_password_hash(raw_pw, method='pbkdf2:sha256'), role, now),
            )

    conn.commit()
    conn.close()


def create_user(username: str, password: str, role: str = 'user'):
    conn = get_db()
    now = datetime.now().strftime('%d %b %Y, %I:%M %p')
    pw_hash = generate_password_hash(password, method='pbkdf2:sha256')
    try:
        if IS_POSTGRES:
            cur = _exec(
                conn,
                'INSERT INTO users (username, password, role, created_at) VALUES (?, ?, ?, ?) RETURNING id',
                (username, pw_hash, role, now),
            )
            uid = cur.fetchone()['id']
        else:
            cur = _exec(
                conn,
                'INSERT INTO users (username, password, role, created_at) VALUES (?, ?, ?, ?)',
                (username, pw_hash, role, now),
            )
            uid = cur.lastrowid
        conn.commit()
        return {'id': uid, 'username': username, 'role': role}
    except INTEGRITY_ERRORS:
        conn.rollback()
        return None
    finally:
        conn.close()


def authenticate_user(username: str, password: str):
    conn = get_db()
    row = _exec(
        conn,
        'SELECT id, username, password, role FROM users WHERE LOWER(username) = LOWER(?)',
        (username,),
    ).fetchone()
    conn.close()
    if row and check_password_hash(row['password'], password):
        return {'id': row['id'], 'username': row['username'], 'role': row['role']}
    return None


def get_user_by_id(user_id: int):
    conn = get_db()
    row = _exec(
        conn,
        'SELECT id, username, role, created_at FROM users WHERE id = ?',
        (user_id,),
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def get_category_id(slug: str) -> int:
    conn = get_db()
    row = _exec(conn, 'SELECT id FROM problem_categories WHERE slug = ?', (slug,)).fetchone()
    conn.close()
    return row['id'] if row else 1


def save_diagnostic_session(
    *,
    user_id,
    guest_token,
    topic_slug: str,
    engine_mode: str,
    answered_count: int,
    matched_rule: str,
    final_code: str,
    possible_cause: str,
    troubleshooting_action: str,
    final_recommendation: str,
    result_payload: dict,
    answers_log: list,
) -> int:
    conn = get_db()
    now = datetime.now().strftime('%d %b %Y, %I:%M %p')
    cat_id = get_category_id(topic_slug)
    insert_sql = """
        INSERT INTO diagnostic_sessions (
            user_id, guest_token, category_id, engine_mode, answered_count,
            current_rule, matched_rule, final_code, possible_cause,
            troubleshooting_action, final_recommendation, result_json, status, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'completed', ?)
    """
    params = (
        user_id,
        guest_token,
        cat_id,
        engine_mode,
        answered_count,
        final_code or '',
        matched_rule or '',
        final_code or '',
        possible_cause or '',
        troubleshooting_action or '',
        final_recommendation or '',
        json.dumps(result_payload),
        now,
    )

    if IS_POSTGRES:
        cur = _exec(conn, insert_sql + ' RETURNING id', params)
        session_id = cur.fetchone()['id']
    else:
        cur = _exec(conn, insert_sql, params)
        session_id = cur.lastrowid

    for item in answers_log:
        ans_norm = 'yes' if str(item.get('answer', '')).lower() == 'yes' else 'no'
        _exec(
            conn,
            """
            INSERT INTO session_answers (
                session_id, rule_code, question_text, answer, answer_label, next_rule_code, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                session_id,
                str(item.get('rule_code', '')),
                item.get('question_text', ''),
                ans_norm,
                item.get('answer_label', ans_norm.title()),
                item.get('next_rule_code', ''),
                now,
            ),
        )

    conn.commit()
    conn.close()
    return session_id


def get_session_record(record_id: int):
    conn = get_db()
    row = _exec(
        conn,
        """
        SELECT ds.*, pc.slug AS topic, pc.name AS category_name,
               fb.rating AS feedback_rating
        FROM diagnostic_sessions ds
        JOIN problem_categories pc ON pc.id = ds.category_id
        LEFT JOIN feedbacks fb ON fb.session_id = ds.id
        WHERE ds.id = ?
        """,
        (record_id,),
    ).fetchone()
    if not row:
        conn.close()
        return None

    answers = _exec(
        conn,
        'SELECT * FROM session_answers WHERE session_id = ? ORDER BY id ASC',
        (record_id,),
    ).fetchall()
    conn.close()

    data = dict(row)
    data['payload'] = json.loads(data['result_json']) if data.get('result_json') else {}
    data['answers_list'] = [dict(a) for a in answers]
    return data


def list_sessions(user_id=None, guest_token=None, include_all=False):
    conn = get_db()
    base_sql = """
        SELECT ds.*, pc.slug AS topic, pc.name AS category_name,
               u.username AS username,
               fb.rating AS feedback_rating
        FROM diagnostic_sessions ds
        JOIN problem_categories pc ON pc.id = ds.category_id
        LEFT JOIN users u ON u.id = ds.user_id
        LEFT JOIN feedbacks fb ON fb.session_id = ds.id
    """
    if include_all:
        rows = _exec(conn, base_sql + ' ORDER BY ds.id DESC').fetchall()
    elif user_id is not None:
        rows = _exec(
            conn,
            base_sql + ' WHERE ds.user_id = ? ORDER BY ds.id DESC',
            (user_id,),
        ).fetchall()
    elif guest_token:
        rows = _exec(
            conn,
            base_sql + ' WHERE ds.user_id IS NULL AND ds.guest_token = ? ORDER BY ds.id DESC',
            (guest_token,),
        ).fetchall()
    else:
        rows = []
    conn.close()

    result = []
    for r in rows:
        item = dict(r)
        item['payload'] = json.loads(item['result_json']) if item.get('result_json') else {}
        result.append(item)
    return result


def count_all_sessions() -> int:
    conn = get_db()
    row = _exec(conn, 'SELECT COUNT(*) AS cnt FROM diagnostic_sessions').fetchone()
    conn.close()
    return row['cnt'] if row else 0


def save_feedback(
    session_id: int,
    user_id,
    topic_slug: str,
    category_name: str,
    name: str,
    rating: int,
    helpful: str,
    comment: str,
) -> bool:
    conn = get_db()
    now = datetime.now().strftime('%d %b %Y, %I:%M %p')
    try:
        _exec(
            conn,
            """
            INSERT INTO feedbacks (
                session_id, user_id, topic_slug, category_name, name, rating, helpful, comment, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, user_id, topic_slug, category_name, name, rating, helpful, comment, now),
        )
        conn.commit()
        return True
    except INTEGRITY_ERRORS:
        conn.rollback()
        return False
    finally:
        conn.close()


def list_feedbacks():
    conn = get_db()
    rows = _exec(conn, 'SELECT * FROM feedbacks ORDER BY id DESC').fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_rule_overrides() -> dict:
    conn = get_db()
    rows = _exec(conn, 'SELECT * FROM rule_overrides').fetchall()
    conn.close()
    return {r['rule_id']: dict(r) for r in rows}


def save_rule_override(rule_id: str, question: str, cause: str, action: str):
    conn = get_db()
    now = datetime.now().strftime('%d %b %Y, %I:%M %p')
    _exec(
        conn,
        """
        INSERT INTO rule_overrides (rule_id, question, cause, action, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(rule_id) DO UPDATE SET
            question = excluded.question,
            cause = excluded.cause,
            action = excluded.action,
            updated_at = excluded.updated_at
        """,
        (rule_id, question, cause, action, now),
    )
    conn.commit()
    conn.close()
