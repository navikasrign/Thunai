"""SQLite database schema, safe migrations, multi-senior scoping, and demo seed."""

from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import sqlite3
from typing import Iterator

from .auth import hash_secret

DEMO_SENIOR_PHONE = "9840012345"
DEMO_SENIOR_PIN = "1234"
DEMO_SENIOR_LINK_CODE = "482910"
DEMO_FAMILY_EMAIL = "karthik@demo.com"
DEMO_FAMILY_PASSWORD = "demo1234"


def get_connection(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def db_session(db_path: Path) -> Iterator[sqlite3.Connection]:
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, ddl: str) -> None:
    if column not in _table_columns(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")


def _migrate_daily_voice_signals(conn: sqlite3.Connection) -> None:
    cols = _table_columns(conn, "daily_voice_signals")
    if not cols or "senior_id" in cols:
        return
    conn.executescript(
        """
        ALTER TABLE daily_voice_signals RENAME TO _daily_voice_signals_old;
        CREATE TABLE daily_voice_signals (
            senior_id INTEGER NOT NULL DEFAULT 1,
            day_index INTEGER NOT NULL,
            date_label TEXT NOT NULL,
            phase TEXT NOT NULL CHECK (phase IN ('baseline', 'declining')),
            wpm REAL NOT NULL,
            silence_share REAL NOT NULL,
            avg_loudness REAL NOT NULL,
            mood_score REAL NOT NULL,
            ai_chat_minutes REAL NOT NULL DEFAULT 8.0,
            is_demo INTEGER NOT NULL DEFAULT 1,
            PRIMARY KEY (senior_id, day_index)
        );
        INSERT INTO daily_voice_signals (
            senior_id, day_index, date_label, phase, wpm, silence_share,
            avg_loudness, mood_score, ai_chat_minutes, is_demo
        )
        SELECT 1, day_index, date_label, phase, wpm, silence_share,
               avg_loudness, mood_score, ai_chat_minutes, is_demo
        FROM _daily_voice_signals_old;
        DROP TABLE _daily_voice_signals_old;
        """
    )


def _migrate_enjoyed_topics(conn: sqlite3.Connection) -> None:
    cols = _table_columns(conn, "enjoyed_topics")
    if not cols or "senior_id" in cols:
        return
    conn.executescript(
        """
        ALTER TABLE enjoyed_topics RENAME TO _enjoyed_topics_old;
        CREATE TABLE enjoyed_topics (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            senior_id INTEGER NOT NULL DEFAULT 1,
            topic_name TEXT NOT NULL,
            nudge_prompt TEXT NOT NULL,
            default_interaction_type TEXT NOT NULL CHECK (
                default_interaction_type IN ('family_call', 'video_call', 'neighbor_visit')
            ),
            mention_count INTEGER NOT NULL DEFAULT 1,
            last_seen_at TEXT NOT NULL,
            UNIQUE (senior_id, topic_name)
        );
        INSERT INTO enjoyed_topics (
            id, senior_id, topic_name, nudge_prompt, default_interaction_type, mention_count, last_seen_at
        )
        SELECT id, 1, topic_name, nudge_prompt, default_interaction_type, mention_count, last_seen_at
        FROM _enjoyed_topics_old;
        DROP TABLE _enjoyed_topics_old;
        """
    )


def seed_new_senior_defaults(
    conn: sqlite3.Connection, senior_id: int, senior_name_ta: str
) -> None:
    """Seed clean baseline signals and greeting for a newly created senior."""
    now = datetime.now()
    today = now.date()
    for day_idx in range(1, 15):
        day_date = today - timedelta(days=14 - day_idx)
        conn.execute(
            """
            INSERT INTO daily_voice_signals (
                senior_id, day_index, date_label, phase, wpm, silence_share,
                avg_loudness, mood_score, ai_chat_minutes, is_demo
            ) VALUES (?, ?, ?, 'baseline', 110.0, 0.20, 0.25, 0.45, 6.0, 0)
            """,
            (senior_id, day_idx, day_date.strftime("%d %b")),
        )

    conn.execute(
        """
        INSERT INTO talk_messages (
            senior_id, sender, sender_label, time_label, message_type,
            duration_label, audio_url, text_ta, is_urgent, created_at
        ) VALUES (?, 'thunai', 'துணை', ?, 'voice', '0:10', NULL, ?, 0, ?)
        """,
        (
            senior_id,
            now.strftime("%I:%M %p"),
            f"வணக்கம் {senior_name_ta}! இன்று நன்றாக இருக்கிறீர்களா? பேச வேண்டுமானால் கீழே உள்ள பட்டனை அழுத்துங்கள்.",
            now.isoformat(timespec="seconds"),
        ),
    )

    conn.execute(
        """
        INSERT INTO enjoyed_topics (
            senior_id, topic_name, nudge_prompt, default_interaction_type, mention_count, last_seen_at
        ) VALUES (?, 'Family memories', 'Call and ask about favorite family memories', 'family_call', 1, ?)
        """,
        (senior_id, now.isoformat(timespec="seconds")),
    )


def init_db(db_path: Path) -> None:
    """Create tables, migrate missing columns, and seed Demo Senior + Family."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS seniors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name_ta TEXT NOT NULL,
                name_en TEXT NOT NULL,
                age INTEGER NOT NULL DEFAULT 72,
                phone TEXT NOT NULL UNIQUE,
                pin_hash TEXT NOT NULL,
                link_code TEXT NOT NULL UNIQUE,
                greeting_ta TEXT NOT NULL,
                ai_disclosure_ta TEXT NOT NULL,
                location_en TEXT NOT NULL,
                status_badge TEXT NOT NULL,
                status_summary TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS family_users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                relationship TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                linked_senior_id INTEGER NOT NULL UNIQUE,
                phone TEXT NOT NULL DEFAULT '',
                phone_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (linked_senior_id) REFERENCES seniors(id)
            );

            CREATE TABLE IF NOT EXISTS sessions (
                id TEXT PRIMARY KEY,
                role TEXT NOT NULL CHECK (role IN ('senior', 'family')),
                user_id INTEGER NOT NULL,
                senior_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS trusted_devices (
                id TEXT PRIMARY KEY,
                senior_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (senior_id) REFERENCES seniors(id)
            );

            CREATE TABLE IF NOT EXISTS login_attempts (
                attempt_key TEXT PRIMARY KEY,
                failed_count INTEGER NOT NULL DEFAULT 0,
                locked_until TEXT
            );

            CREATE TABLE IF NOT EXISTS talk_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                sender TEXT NOT NULL CHECK (sender IN ('thunai', 'user')),
                sender_label TEXT NOT NULL,
                time_label TEXT NOT NULL,
                message_type TEXT NOT NULL CHECK (message_type IN ('voice', 'text')),
                duration_label TEXT,
                audio_url TEXT,
                text_ta TEXT NOT NULL,
                is_urgent INTEGER NOT NULL DEFAULT 0,
                wpm REAL,
                silence_share REAL,
                avg_loudness REAL,
                mood_score REAL,
                pending_story_id INTEGER,
                is_offline_demo INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS pending_memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                date_label TEXT NOT NULL,
                title_ta TEXT NOT NULL,
                body_ta TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'saved', 'declined')),
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_voice_signals (
                senior_id INTEGER NOT NULL DEFAULT 1,
                day_index INTEGER NOT NULL,
                date_label TEXT NOT NULL,
                phase TEXT NOT NULL CHECK (phase IN ('baseline', 'declining')),
                wpm REAL NOT NULL,
                silence_share REAL NOT NULL,
                avg_loudness REAL NOT NULL,
                mood_score REAL NOT NULL,
                ai_chat_minutes REAL NOT NULL DEFAULT 8.0,
                is_demo INTEGER NOT NULL DEFAULT 1,
                PRIMARY KEY (senior_id, day_index)
            );

            CREATE TABLE IF NOT EXISTS human_interactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                interaction_type TEXT NOT NULL CHECK (
                    interaction_type IN ('family_call', 'video_call', 'neighbor_visit')
                ),
                label TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                is_demo INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS enjoyed_topics (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                topic_name TEXT NOT NULL,
                nudge_prompt TEXT NOT NULL,
                default_interaction_type TEXT NOT NULL CHECK (
                    default_interaction_type IN ('family_call', 'video_call', 'neighbor_visit')
                ),
                mention_count INTEGER NOT NULL DEFAULT 1,
                last_seen_at TEXT NOT NULL,
                UNIQUE (senior_id, topic_name)
            );

            CREATE TABLE IF NOT EXISTS family_metrics (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                weekly_total INTEGER NOT NULL,
                unit_label TEXT NOT NULL,
                breakdown_label TEXT NOT NULL,
                wellbeing_trend_label TEXT NOT NULL,
                privacy_note TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS suggested_actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                prompt_text TEXT NOT NULL,
                button_label TEXT NOT NULL,
                icon_name TEXT NOT NULL,
                variant TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0,
                sort_order INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS family_alerts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                severity TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                helpline TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'active',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                senior_id INTEGER NOT NULL DEFAULT 1,
                date_label TEXT NOT NULL,
                title_ta TEXT NOT NULL,
                body_ta TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS circles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                section TEXT NOT NULL CHECK (section IN ('peer_groups', 'local_helpers')),
                title TEXT NOT NULL,
                status_badge TEXT NOT NULL,
                description TEXT NOT NULL,
                sort_order INTEGER NOT NULL
            );
            """
        )

        # Safe column migrations on pre-existing tables
        for tbl in (
            "talk_messages",
            "pending_memories",
            "human_interactions",
            "suggested_actions",
            "family_alerts",
            "memories",
        ):
            _ensure_column(conn, tbl, "senior_id", "INTEGER NOT NULL DEFAULT 1")

        _ensure_column(conn, "family_users", "phone", "TEXT NOT NULL DEFAULT ''")
        _ensure_column(
            conn, "family_users", "phone_verified", "INTEGER NOT NULL DEFAULT 0"
        )
        _ensure_column(conn, "talk_messages", "wpm", "REAL")
        _ensure_column(conn, "talk_messages", "silence_share", "REAL")
        _ensure_column(conn, "talk_messages", "avg_loudness", "REAL")
        _ensure_column(conn, "talk_messages", "mood_score", "REAL")
        _ensure_column(conn, "talk_messages", "pending_story_id", "INTEGER")
        _ensure_column(
            conn, "talk_messages", "is_offline_demo", "INTEGER NOT NULL DEFAULT 0"
        )
        _migrate_daily_voice_signals(conn)
        _migrate_enjoyed_topics(conn)

        now_iso = datetime.now().isoformat(timespec="seconds")

        # Seed Demo Senior #1 (Meenakshi, PIN 1234, link code 482910)
        if conn.execute("SELECT COUNT(*) FROM seniors WHERE id = 1").fetchone()[0] == 0:
            conn.execute(
                """
                INSERT INTO seniors (
                    id, name_ta, name_en, age, phone, pin_hash, link_code,
                    greeting_ta, ai_disclosure_ta, location_en, status_badge, status_summary, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    "மீனாட்சி அம்மா",
                    "Meenakshi Amma",
                    72,
                    DEMO_SENIOR_PHONE,
                    hash_secret(DEMO_SENIOR_PIN),
                    DEMO_SENIOR_LINK_CODE,
                    "வணக்கம் மீனாட்சி அம்மா",
                    "இது ஒரு AI துணை",
                    "Family view · Chennai",
                    "Doing well",
                    "Calm morning routine and steady conversation energy.",
                    now_iso,
                ),
            )

        # Seed Demo Family #1 (Karthik, karthik@demo.com / demo1234) linked to Senior #1
        if conn.execute("SELECT COUNT(*) FROM family_users WHERE id = 1").fetchone()[0] == 0:
            conn.execute(
                """
                INSERT INTO family_users (
                    id, name, relationship, email, password_hash, linked_senior_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    1,
                    "Karthik Sundaram",
                    "son",
                    DEMO_FAMILY_EMAIL,
                    hash_secret(DEMO_FAMILY_PASSWORD),
                    1,
                    now_iso,
                ),
            )

        # Seed Meenakshi's 3 Stitch talk messages
        if (
            conn.execute(
                "SELECT COUNT(*) FROM talk_messages WHERE senior_id = 1"
            ).fetchone()[0]
            == 0
        ):
            conn.executemany(
                """
                INSERT INTO talk_messages (
                    senior_id, sender, sender_label, time_label, message_type,
                    duration_label, audio_url, text_ta, is_urgent,
                    wpm, silence_share, avg_loudness, mood_score, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        1,
                        "thunai",
                        "துணை",
                        "09:10 AM",
                        "voice",
                        "0:14",
                        None,
                        "காலை வணக்கம் அம்மா! இன்று நன்றாகத் தூங்கினீர்களா? காலை மருந்து சாப்பிட்டீர்களா?",
                        0,
                        None,
                        None,
                        None,
                        None,
                        now_iso,
                    ),
                    (
                        1,
                        "user",
                        "நீங்கள்",
                        "09:12 AM",
                        "voice",
                        "0:08",
                        None,
                        "ஆமாம், இட்லி சாப்பிட்டு மாத்திரையும் போட்டுவிட்டேன்.",
                        0,
                        112.0,
                        0.19,
                        0.25,
                        0.52,
                        now_iso,
                    ),
                    (
                        1,
                        "thunai",
                        "துணை",
                        "09:13 AM",
                        "text",
                        None,
                        None,
                        "மிகவும் நல்லது அம்மா! இன்று மாலை கார்த்திக் உங்களைப் பார்க்க வருவதாகச் சொன்னார். இப்போது வேறு ஏதாவது பேச வேண்டுமா?",
                        0,
                        None,
                        None,
                        None,
                        None,
                        now_iso,
                    ),
                ],
            )

        # Seed 14-day demo voice signals for Meenakshi (Days 1-7 baseline, Days 8-14 declining)
        if (
            conn.execute(
                "SELECT COUNT(*) FROM daily_voice_signals WHERE senior_id = 1"
            ).fetchone()[0]
            == 0
        ):
            demo_rows = [
                (1,  "baseline",  114.0, 0.19, 0.25,  0.52,  7.0),
                (2,  "baseline",  111.0, 0.21, 0.24,  0.46,  8.0),
                (3,  "baseline",  115.0, 0.18, 0.26,  0.56,  7.5),
                (4,  "baseline",  110.0, 0.20, 0.25,  0.48,  8.5),
                (5,  "baseline",  113.0, 0.19, 0.24,  0.50,  8.0),
                (6,  "baseline",  109.0, 0.22, 0.23,  0.44,  9.0),
                (7,  "baseline",  112.0, 0.20, 0.25,  0.54,  8.0),
                (8,  "declining", 106.0, 0.22, 0.23,  0.40, 10.0),
                (9,  "declining", 102.0, 0.24, 0.22,  0.34, 11.5),
                (10, "declining",  98.0, 0.26, 0.20,  0.26, 13.0),
                (11, "declining",  94.0, 0.28, 0.19,  0.21, 14.5),
                (12, "declining",  90.0, 0.31, 0.18,  0.15, 16.0),
                (13, "declining",  86.0, 0.34, 0.16,  0.08, 17.5),
                (14, "declining",  82.0, 0.36, 0.15,  0.02, 19.0),
            ]
            today = datetime.now().date()
            for day_idx, phase, wpm, silence, loudness, mood, chat_min in demo_rows:
                day_date = today - timedelta(days=14 - day_idx)
                label = day_date.strftime("%d %b")
                conn.execute(
                    """
                    INSERT INTO daily_voice_signals (
                        senior_id, day_index, date_label, phase, wpm, silence_share,
                        avg_loudness, mood_score, ai_chat_minutes, is_demo
                    ) VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (day_idx, label, phase, wpm, silence, loudness, mood, chat_min),
                )

        # Seed Meenakshi's human_interactions (7 last week, 5 this week)
        if (
            conn.execute(
                "SELECT COUNT(*) FROM human_interactions WHERE senior_id = 1"
            ).fetchone()[0]
            == 0
        ):
            now_dt = datetime.now()
            interactions = [
                ("family_call", "Family phone call", 13),
                ("neighbor_visit", "Neighbor visit", 12),
                ("family_call", "Family phone call", 11),
                ("video_call", "Family video call", 10),
                ("neighbor_visit", "Neighbor visit", 9),
                ("family_call", "Family phone call", 8),
                ("neighbor_visit", "Neighbor visit", 8),
                ("family_call", "Family phone call", 6),
                ("neighbor_visit", "Neighbor visit", 5),
                ("family_call", "Family phone call", 3),
                ("neighbor_visit", "Neighbor visit", 2),
                ("video_call", "Family video call", 1),
            ]
            for itype, label, days_ago in interactions:
                occ = (now_dt - timedelta(days=days_ago)).isoformat(timespec="seconds")
                conn.execute(
                    """
                    INSERT INTO human_interactions (senior_id, interaction_type, label, occurred_at, is_demo)
                    VALUES (1, ?, ?, ?, 1)
                    """,
                    (itype, label, occ),
                )

        # Seed Meenakshi's enjoyed_topics
        if (
            conn.execute(
                "SELECT COUNT(*) FROM enjoyed_topics WHERE senior_id = 1"
            ).fetchone()[0]
            == 0
        ):
            conn.executemany(
                """
                INSERT INTO enjoyed_topics (
                    senior_id, topic_name, nudge_prompt, default_interaction_type, mention_count, last_seen_at
                ) VALUES (1, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "Pongal traditions",
                        "Call her tonight and ask about her favorite Pongal traditions",
                        "family_call",
                        3,
                        now_iso,
                    ),
                    (
                        "Jasmine garden",
                        "Ask her to show you the jasmine plant on a video call",
                        "video_call",
                        2,
                        now_iso,
                    ),
                    (
                        "Filter coffee & temple memories",
                        "Plan a Sunday morning visit with filter coffee to hear temple festival stories",
                        "neighbor_visit",
                        2,
                        now_iso,
                    ),
                ],
            )

        # Seed family_metrics defaults
        if conn.execute("SELECT COUNT(*) FROM family_metrics").fetchone()[0] == 0:
            conn.execute(
                """
                INSERT INTO family_metrics (
                    id, weekly_total, unit_label, breakdown_label,
                    wellbeing_trend_label, privacy_note
                ) VALUES (1, 5, 'calls & visits', '3 family calls · 2 neighbor visits', 'Declining vs baseline', 'You see trends, never her conversations.')
                """
            )

        # Seed Meenakshi's memories
        if (
            conn.execute(
                "SELECT COUNT(*) FROM memories WHERE senior_id = 1"
            ).fetchone()[0]
            == 0
        ):
            conn.executemany(
                """
                INSERT INTO memories (senior_id, date_label, title_ta, body_ta, sort_order)
                VALUES (1, ?, ?, ?, ?)
                """,
                [
                    (
                        "12 Dec 2026",
                        "மதுரை கோவில் திருவிழா",
                        "சிறு வயதில் சித்திரை திருவிழாவுக்கு அப்பாவுடன் தேர் பார்க்கச் சென்ற நினைவுகள் இன்றும் பசுமையாக உள்ளன.",
                        1,
                    ),
                    (
                        "05 Dec 2026",
                        "முதல் மல்லிகை தோட்டம்",
                        "திருமணத்திற்குப் பிறகு வீட்டு முற்றத்தில் வைத்த மல்லிகைச் செடி பூத்த முதல் நாள் மிகவும் மகிழ்ச்சியாக இருந்தது.",
                        2,
                    ),
                    (
                        "28 Nov 2026",
                        "கார்த்திக்கின் பள்ளி முதல் நாள்",
                        "கார்த்திக் கைப்பிடித்துப் பள்ளிக்குச் சென்றபோது அவன் கண்களில் இருந்த ஆர்வம் இன்னும் நினைவில் இருக்கிறது.",
                        3,
                    ),
                ],
            )

        # Seed circles
        if conn.execute("SELECT COUNT(*) FROM circles").fetchone()[0] == 0:
            conn.executemany(
                """
                INSERT INTO circles (section, title, status_badge, description, sort_order)
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        "peer_groups",
                        "Morning Tamil Story Circle",
                        "Coming soon",
                        "A small, unhurried voice circle to share old songs, proverbs, and temple memories.",
                        1,
                    ),
                    (
                        "peer_groups",
                        "Bhajan & Morning Tea Club",
                        "Coming soon",
                        "Listen to gentle devotional music and chat with neighbors of your age.",
                        2,
                    ),
                    (
                        "local_helpers",
                        "Mylapore Errands & Pharmacy",
                        "Coming soon",
                        "Trusted neighborhood volunteers for medicine pickups and fresh groceries.",
                        1,
                    ),
                    (
                        "local_helpers",
                        "Clinic & Temple Ride Companion",
                        "Coming soon",
                        "Calm, verified accompaniment for doctor appointments and evening temple visits.",
                        2,
                    ),
                ],
            )


def reset_demo_data(db_path: Path) -> None:
    """Restore demo senior #1 & family #1 data while clearing non-demo records and lockouts."""
    with db_session(db_path) as conn:
        conn.executescript(
            """
            DELETE FROM talk_messages WHERE senior_id = 1;
            DELETE FROM pending_memories WHERE senior_id = 1;
            DELETE FROM memories WHERE senior_id = 1;
            DELETE FROM daily_voice_signals WHERE senior_id = 1;
            DELETE FROM human_interactions WHERE senior_id = 1;
            DELETE FROM enjoyed_topics WHERE senior_id = 1;
            DELETE FROM family_alerts WHERE senior_id = 1;
            DELETE FROM login_attempts;
            DELETE FROM seniors WHERE id = 1;
            DELETE FROM family_users WHERE id = 1;
            """
        )
    init_db(db_path)
