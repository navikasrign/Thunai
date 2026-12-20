"""Small, readable screening rule comparing daily voice signals to personal baseline.

This is screening, not diagnosis.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

SCREENING_DISCLAIMER = "This is screening, not diagnosis."

BASELINE_DAYS = 7
CONSECUTIVE_DAYS_REQUIRED = 2
MIN_WORSE_SIGNALS_TO_FLAG = 2

# Thresholds relative to Meenakshi's own Days 1-7 baseline
WPM_DROP_RATIO = 0.85          # >= 15% slower speech
SILENCE_INCREASE_ABS = 0.08    # >= +8 percentage points more silence
LOUDNESS_DROP_RATIO = 0.75     # >= 25% softer voice
MOOD_DROP_ABS = 0.30           # >= 0.30 lower on [-1, 1] word-mood scale


@dataclass(frozen=True)
class DailySignal:
    day_index: int
    date_label: str
    wpm: float
    silence_share: float
    avg_loudness: float
    mood_score: float


@dataclass(frozen=True)
class BaselineSummary:
    wpm: float
    silence_share: float
    avg_loudness: float
    mood_score: float


@dataclass(frozen=True)
class ScreeningResult:
    status: str  # "Needs attention" or "Doing well"
    flagged: bool
    baseline: BaselineSummary
    latest_day: DailySignal
    reasons: list[str]
    disclaimer: str = SCREENING_DISCLAIMER


def compute_baseline(days: Sequence[DailySignal]) -> BaselineSummary:
    baseline_slice = [d for d in days if d.day_index <= BASELINE_DAYS] or list(days[:BASELINE_DAYS])
    n = len(baseline_slice)
    return BaselineSummary(
        wpm=round(sum(d.wpm for d in baseline_slice) / n, 1),
        silence_share=round(sum(d.silence_share for d in baseline_slice) / n, 3),
        avg_loudness=round(sum(d.avg_loudness for d in baseline_slice) / n, 3),
        mood_score=round(sum(d.mood_score for d in baseline_slice) / n, 2),
    )


def _consecutive_tail_days(flags: list[bool]) -> int:
    streak = 0
    for is_worse in reversed(flags):
        if is_worse:
            streak += 1
        else:
            break
    return streak


def evaluate_screening(days: Sequence[DailySignal]) -> ScreeningResult:
    """Flag 'Needs attention' if >= 2 signals are clearly worse for 2 days in a row."""
    ordered = sorted(days, key=lambda d: d.day_index)
    baseline = compute_baseline(ordered)
    latest = ordered[-1]

    wpm_worse = [d.wpm <= baseline.wpm * WPM_DROP_RATIO for d in ordered]
    silence_worse = [d.silence_share >= baseline.silence_share + SILENCE_INCREASE_ABS for d in ordered]
    loudness_worse = [d.avg_loudness <= baseline.avg_loudness * LOUDNESS_DROP_RATIO for d in ordered]
    mood_worse = [d.mood_score <= baseline.mood_score - MOOD_DROP_ABS for d in ordered]

    reasons: list[str] = []

    wpm_streak = _consecutive_tail_days(wpm_worse)
    if wpm_streak >= CONSECUTIVE_DAYS_REQUIRED:
        reasons.append(
            f"Speaking slower than her baseline ({latest.wpm:.0f} vs {baseline.wpm:.0f} words/min) "
            f"for {wpm_streak} days in a row."
        )

    silence_streak = _consecutive_tail_days(silence_worse)
    if silence_streak >= CONSECUTIVE_DAYS_REQUIRED:
        reasons.append(
            f"More pauses and silence ({latest.silence_share * 100:.0f}% vs "
            f"{baseline.silence_share * 100:.0f}% baseline) for {silence_streak} days in a row."
        )

    loudness_streak = _consecutive_tail_days(loudness_worse)
    if loudness_streak >= CONSECUTIVE_DAYS_REQUIRED:
        reasons.append(
            f"Softer voice loudness ({latest.avg_loudness:.2f} vs {baseline.avg_loudness:.2f} baseline) "
            f"for {loudness_streak} days in a row."
        )

    mood_streak = _consecutive_tail_days(mood_worse)
    if mood_streak >= CONSECUTIVE_DAYS_REQUIRED:
        reasons.append(
            f"Lower word-mood score ({latest.mood_score:+.2f} vs {baseline.mood_score:+.2f} baseline) "
            f"for {mood_streak} days in a row."
        )

    flagged = len(reasons) >= MIN_WORSE_SIGNALS_TO_FLAG
    return ScreeningResult(
        status="Needs attention" if flagged else "Doing well",
        flagged=flagged,
        baseline=baseline,
        latest_day=latest,
        reasons=reasons,
        disclaimer=SCREENING_DISCLAIMER,
    )
