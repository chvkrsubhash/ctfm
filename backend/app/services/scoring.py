"""
Scores. A team's score is the points of its solves minus the hints it opened. It
is worked out from those records each time, so it can never drift away from them,
and freezing the board only means ignoring what happened later.
"""
import math
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Optional
from uuid import UUID

from app.core.raw import Raw
from app.core.security import aware
from app.models import Challenge, Event, HintUnlock, LeaderboardStatus, ScoringType, Solve, Team, TeamMember

_cache: dict[tuple, tuple[float, list[dict[str, Any]]]] = {}
_CACHE_SECONDS = 3


def points_for(event: Event, challenge: Challenge, solves_so_far: int) -> int:
    """Dynamic challenges lose value as more teams solve them."""
    if event.scoring_type != ScoringType.DYNAMIC:
        return challenge.points
    first, lowest = event.dynamic_score_initial, min(event.dynamic_score_minimum, event.dynamic_score_initial)
    return max(lowest, round(first * math.exp(-event.dynamic_score_decay * max(solves_so_far, 0))))


def forget(event_id: UUID) -> None:
    for key in [k for k in _cache if k[0] == event_id]:
        _cache.pop(key, None)


async def board(event: Event, show_live: bool = False) -> list[dict[str, Any]]:
    """Every team in order. A frozen board stops at the moment it was frozen."""
    frozen = event.leaderboard_status == LeaderboardStatus.FROZEN and not show_live
    until = aware(event.frozen_at) if frozen else None
    key = (event.id, until)
    hit = _cache.get(key)
    if hit and time.monotonic() - hit[0] < _CACHE_SECONDS:
        return hit[1]

    teams = await Team.find({"event_id": event.id, "is_disqualified": {"$ne": True}}).to_list()
    members: dict[UUID, int] = defaultdict(int)
    for m in await TeamMember.find({"event_id": event.id}).to_list():
        members[m.team_id] += 1
    rows = {t.id: {"team_id": t.id, "team_name": t.name, "country": t.country, "members": members[t.id],
                   "points": 0, "solves": 0, "last_solve_at": None, "steps": []} for t in teams}

    changes: list[tuple[datetime, UUID, int, bool]] = []
    for s in await Solve.find({"event_id": event.id}).to_list():
        changes.append((aware(s.solved_at), s.team_id, s.points_awarded, True))
    for h in await HintUnlock.find({"event_id": event.id}).to_list():
        changes.append((aware(h.unlocked_at), h.team_id, -h.points_deducted, False))
    for when, team_id, delta, solved in sorted(changes, key=lambda c: c[0]):
        row = rows.get(team_id)
        if row is None or (until and when > until):
            continue
        row["points"] += delta
        if solved:
            row["solves"] += 1
            row["last_solve_at"] = when
        row["steps"].append((when, row["points"]))

    def order(row: dict[str, Any]) -> tuple:
        last = row["last_solve_at"]
        return -row["points"], last.timestamp() if last else math.inf, row["team_name"].lower()

    ranked = sorted(rows.values(), key=order)
    for place, row in enumerate(ranked, 1):
        row["rank"] = place
    if len(_cache) > 200:
        _cache.clear()
    _cache[key] = (time.monotonic(), ranked)
    return ranked


async def team_points(event: Event, team_id: UUID) -> int:
    """Straight from the records, for deciding whether a team can pay for a hint."""
    solves = await Solve.find({"event_id": event.id, "team_id": team_id}).to_list()
    hints = await HintUnlock.find({"event_id": event.id, "team_id": team_id}).to_list()
    return sum(s.points_awarded for s in solves) - sum(h.points_deducted for h in hints)


async def refresh_challenge(event: Event, challenge: Challenge) -> int:
    """Count the solves again and store them on the challenge."""
    count = await Solve.find({"challenge_id": challenge.id}).count()
    await Raw(Challenge).update(
        {"_id": challenge.id}, {"$set": {"solve_count": count, "current_points": points_for(event, challenge, count)}})
    return count


def place_of(ranked: list[dict[str, Any]], team_id: Optional[UUID]) -> Optional[dict[str, Any]]:
    return next((r for r in ranked if r["team_id"] == team_id), None)
