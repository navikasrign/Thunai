"""Family dashboard aggregation, Dependency Guard, and topic-driven nudges.

Never exposes raw transcripts or private conversation text.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import sqlite3

from .screening_rule import ScreeningResult


def compute_weekly_interactions(
    conn: sqlite3.Connection, senior_id: int = 1
) -> dict:
    """Count human interactions from SQLite for this week vs previous week."""
    now = datetime.now()
    seven_days_ago = (now - timedelta(days=7)).isoformat(timespec="seconds")
    fourteen_days_ago = (now - timedelta(days=14)).isoformat(timespec="seconds")

    this_week_rows = conn.execute(
        "SELECT interaction_type FROM human_interactions WHERE senior_id = ? AND occurred_at >= ?",
        (senior_id, seven_days_ago),
    ).fetchall()
    prev_week_count = conn.execute(
        """
        SELECT COUNT(*) FROM human_interactions
        WHERE senior_id = ? AND occurred_at >= ? AND occurred_at < ?
        """,
        (senior_id, fourteen_days_ago, seven_days_ago),
    ).fetchone()[0]

    calls = sum(
        1
        for r in this_week_rows
        if r["interaction_type"] in ("family_call", "video_call")
    )
    visits = sum(
        1 for r in this_week_rows if r["interaction_type"] == "neighbor_visit"
    )
    total = len(this_week_rows)

    call_word = "family call" if calls == 1 else "family calls"
    visit_word = "neighbor visit" if visits == 1 else "neighbor visits"
    return {
        "weekly_total": total,
        "prev_week_total": prev_week_count,
        "family_calls": calls,
        "neighbor_visits": visits,
        "unit_label": "calls & visits",
        "breakdown_label": f"{calls} {call_word} · {visits} {visit_word}",
    }


def evaluate_dependency_guard(
    signal_rows: list[sqlite3.Row],
    this_week_human: int,
    prev_week_human: int,
) -> dict:
    """Trigger warning when AI chat time rises while human interactions fall."""
    baseline_days = [r for r in signal_rows if r["day_index"] <= 7]
    recent_days = [r for r in signal_rows if r["day_index"] > 7]

    baseline_ai = (
        sum(float(r["ai_chat_minutes"]) for r in baseline_days) / len(baseline_days)
        if baseline_days
        else 8.0
    )
    recent_ai = (
        sum(float(r["ai_chat_minutes"]) for r in recent_days) / len(recent_days)
        if recent_days
        else baseline_ai
    )

    ai_rose = recent_ai >= baseline_ai * 1.25
    human_fell = this_week_human < prev_week_human
    active = ai_rose and human_fell

    if active:
        message = (
            f"AI chat time rose ({recent_ai:.0f} vs {baseline_ai:.0f} min/day baseline) "
            f"while human interactions fell ({this_week_human} vs {prev_week_human} last week). "
            "Thunai is gently encouraging her to call someone today."
        )
    else:
        message = (
            f"AI chat ({recent_ai:.0f} min/day) and human interactions "
            f"({this_week_human} this week) are balanced."
        )

    return {
        "active": active,
        "title": "Dependency Guard warning" if active else "Healthy connection balance",
        "message": message,
        "recent_ai_minutes": round(recent_ai, 1),
        "baseline_ai_minutes": round(baseline_ai, 1),
        "this_week_human": this_week_human,
        "prev_week_human": prev_week_human,
    }


def generate_nudges(
    screening: ScreeningResult,
    dependency_guard: dict,
    topic_rows: list[sqlite3.Row],
) -> list[dict]:
    """Generate 3 specific nudges from current trend + topics Meenakshi enjoys."""
    # Pick top 3 safe topics (never raw transcripts)
    topics = [dict(r) for r in topic_rows[:3]]
    fallback_topics = [
        {
            "id": 101,
            "topic_name": "Pongal traditions",
            "default_interaction_type": "family_call",
        },
        {
            "id": 102,
            "topic_name": "Jasmine garden",
            "default_interaction_type": "video_call",
        },
        {
            "id": 103,
            "topic_name": "Filter coffee & temple memories",
            "default_interaction_type": "neighbor_visit",
        },
    ]
    while len(topics) < 3:
        topics.append(fallback_topics[len(topics)])

    if dependency_guard["active"]:
        lead_ins = [
            "Real calls dropped while AI chats rose — call her tonight and ask about",
            "Bring back warm face-to-face connection — start a video call about",
            "Invite a neighbor or plan a visit with filter coffee to chat about",
        ]
    elif screening.flagged:
        lead_ins = [
            "Her voice pace and energy dipped this week — call her tonight and ask about",
            "Help lift her mood with a short video call to check on",
            "Encourage an unhurried visit this weekend to share memories of",
        ]
    else:
        lead_ins = [
            "She has been upbeat sharing memories — call her tonight and ask about",
            "Keep the warmth going with a quick video call about",
            "Plan a pleasant morning visit to hear stories about",
        ]

    configs = [
        ("family_call", "call", "primary", "Log call"),
        ("video_call", "videocam", "accent", "Log video call"),
        ("neighbor_visit", "event", "outline", "Log visit"),
    ]

    nudges: list[dict] = []
    for idx, topic in enumerate(topics[:3]):
        itype, icon_name, variant, action_hint = configs[idx]
        topic_name = topic["topic_name"]
        nudges.append(
            {
                "id": topic["id"],
                "topic": topic_name,
                "prompt_text": f"{lead_ins[idx]} {topic_name}.",
                "interaction_type": itype,
                "icon_name": icon_name,
                "variant": variant,
                "action_hint": action_hint,
                "button_label": "Done",
            }
        )

    return nudges
