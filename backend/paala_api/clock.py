"""Night dates and minutes after 18:00, in IST."""
from datetime import datetime, timedelta, timezone

from planner import config

IST = timezone(timedelta(hours=5, minutes=30))
START_HOUR = config.get("forecast", "start_hour")
HORIZON = config.get("pump", "horizon_min")


def now_ist():
    return datetime.now(IST)


def night_of(now):
    """The night a moment belongs to. Before noon counts as the end of the previous night."""
    now = now.astimezone(IST)
    return (now.date() - timedelta(days=1 if now.hour < 12 else 0)).isoformat()


def minutes_since_18(now):
    """Minutes after 18:00 of night_of(now), clamped to 0..horizon."""
    now = now.astimezone(IST)
    d = datetime.fromisoformat(night_of(now)).replace(hour=START_HOUR, tzinfo=IST)
    return int(min(HORIZON, max(0, (now - d).total_seconds() // 60)))
