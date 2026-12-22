"""Measurement errors that are left out of analysis, never corrected or filled in.

Rules (shown to the athlete and to assistants):

* Heart-rate spike: a value outside 30-230 bpm, or more than 25 bpm away from the median of
  the other values within 10 seconds (at least 3 of them). Typical of a chest strap losing
  contact or a wrist sensor locking onto cadence for a moment.
* Distance jump: two consecutive distance samples that imply a speed above what the sport
  allows (running 12 m/s, cycling 30 m/s, walking 5 m/s, others 30 m/s). Usually a GPS jump.
  A best effort is never measured across a jump. When the distance comes back to where it was
  before the jump, only the samples in between are wrong: they are left out, nothing else is.

The stored workout keeps every original value; these rules only decide what the analysis uses.
"""
from __future__ import annotations

import statistics

HR_LOW, HR_HIGH = 30, 230
HR_WINDOW_S = 10
HR_MAX_DEVIATION = 25
HR_MIN_NEIGHBOURS = 3
MAX_SPEED_MPS = {"running": 12.0, "trail_running": 12.0, "treadmill_running": 12.0, "walking": 5.0, "hiking": 5.0,
                 "cycling": 30.0, "indoor_cycling": 30.0, "mountain_biking": 30.0, "road_biking": 30.0}
DEFAULT_MAX_SPEED = 30.0


def hr_spikes(points: list[tuple[float, float]]) -> set[int]:
    """Indices of heart-rate samples to ignore. points: (seconds, bpm), sorted by time."""
    bad = {i for i, (_, bpm) in enumerate(points) if not HR_LOW <= bpm <= HR_HIGH}
    low = high = 0
    for i, (t, bpm) in enumerate(points):
        if i in bad:
            continue
        while points[low][0] < t - HR_WINDOW_S:
            low += 1
        while high + 1 < len(points) and points[high + 1][0] <= t + HR_WINDOW_S:
            high += 1
        neighbours = [points[k][1] for k in range(low, high + 1) if k != i and k not in bad]
        if len(neighbours) >= HR_MIN_NEIGHBOURS and abs(bpm - statistics.median(neighbours)) > HR_MAX_DEVIATION:
            bad.add(i)
    return bad


def max_speed(sport: str | None) -> float:
    return MAX_SPEED_MPS.get(sport or "", DEFAULT_MAX_SPEED)


def rising_distance(points: list[tuple[float, float]], sport: str | None) -> tuple[list[tuple[float, float]], int]:
    """(seconds, metres) points sorted by time, without repeated times or backward steps.
    Samples that jump ahead are left out once a later one comes back to where the distance was
    before the jump; without this, everything recorded after them would look like a backward step.
    A small step back after a jump that stays is only a backward step: the jump is still there.
    Returns the points and the number of such spikes."""
    limit = max_speed(sport)
    kept: list[tuple[float, float]] = []
    jumps: list[int] = []  # indices in kept of the samples reached at an impossible speed
    spikes = 0
    for t, d in points:
        if kept and t <= kept[-1][0]:
            continue
        if kept and d < kept[-1][1]:
            back = _undone_jump(kept, jumps, d)
            if back is None and len(kept) == 1 and kept[0][1] - d > limit * (t - kept[0][0]):
                back = 0  # the very first sample was the wrong one
            if back is None:
                continue
            del kept[back:]
            jumps = [index for index in jumps if index < back]
            spikes += 1
        if kept and d - kept[-1][1] > limit * (t - kept[-1][0]):  # also when a spike ends higher than it began
            jumps.append(len(kept))
        kept.append((t, d))
    return kept, spikes


def _undone_jump(kept: list[tuple[float, float]], jumps: list[int], d: float) -> int | None:
    """The jump that a lower distance undoes: it falls between the samples on the two sides of the
    jump, nearer to the one before it."""
    for index in reversed(jumps):
        before, high = kept[index - 1][1], kept[index][1]
        if before <= d <= (before + high) / 2:
            return index
    return None


def distance_segments(points: list[tuple[float, float]], sport: str | None) -> tuple[list[list[tuple[float, float]]], int]:
    """Split (seconds, metres) points wherever consecutive samples imply an impossible speed.
    Returns the segments and the number of jumps found."""
    limit = max_speed(sport)
    segments: list[list[tuple[float, float]]] = []
    current: list[tuple[float, float]] = []
    jumps = 0
    for point in points:
        if current:
            dt, dd = point[0] - current[-1][0], point[1] - current[-1][1]
            if dt > 0 and dd / dt > limit:
                jumps += 1
                segments.append(current)
                current = []
        current.append(point)
    if current:
        segments.append(current)
    return [segment for segment in segments if len(segment) >= 2], jumps
