"""Reserve requests atomically across restarts and processes. Store no health text."""
from datetime import datetime, timezone
from contextlib import closing
import hashlib
import hmac
import math
from pathlib import Path
import sqlite3


class BudgetExceeded(Exception):
    pass


class TopicCooldown(BudgetExceeded):
    def __init__(self, remaining_seconds: float):
        minutes = max(1, math.ceil(remaining_seconds / 60))
        super().__init__(
            f"Repeated off-topic requests have paused your AI questions. Try again in about {minutes} minutes. "
            "The tool library and guided exercises are still available."
        )


class Budget:
    def __init__(self, path: Path, secret: str, daily_limit: int, user_limit: int,
                 off_topic_threshold: int = 3, off_topic_window_minutes: int = 10,
                 off_topic_cooldown_minutes: int = 30):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.secret = secret.encode()
        self.daily_limit = daily_limit
        self.user_limit = user_limit
        self.off_topic_threshold = off_topic_threshold
        self.off_topic_window_seconds = off_topic_window_minutes * 60
        self.off_topic_cooldown_seconds = off_topic_cooldown_minutes * 60
        with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS requests ("
                "day TEXT NOT NULL, scope TEXT NOT NULL, count INTEGER NOT NULL, "
                "PRIMARY KEY(day, scope))"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS off_topic_events (scope TEXT NOT NULL, occurred_at REAL NOT NULL)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS off_topic_scope_time ON off_topic_events(scope, occurred_at)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS off_topic_cooldowns (scope TEXT PRIMARY KEY, until_at REAL NOT NULL)"
            )

    def user_scope(self, user_id: int) -> str:
        return hmac.new(self.secret, str(user_id).encode(), hashlib.sha256).hexdigest()

    def record_off_topic(self, user_id: int, now: datetime | None = None) -> bool:
        timestamp = (now or datetime.now(timezone.utc)).timestamp()
        scope = self.user_scope(user_id)
        cutoff = timestamp - self.off_topic_window_seconds
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("DELETE FROM off_topic_events WHERE occurred_at <= ?", (cutoff,))
            connection.execute("INSERT INTO off_topic_events VALUES (?, ?)", (scope, timestamp))
            count = connection.execute(
                "SELECT count(*) FROM off_topic_events WHERE scope=? AND occurred_at>?", (scope, cutoff)
            ).fetchone()[0]
            if count >= self.off_topic_threshold:
                connection.execute(
                    "INSERT INTO off_topic_cooldowns VALUES (?, ?) "
                    "ON CONFLICT(scope) DO UPDATE SET until_at=max(until_at, excluded.until_at)",
                    (scope, timestamp + self.off_topic_cooldown_seconds),
                )
                return True
        return False

    def reserve(self, user_id: int, now: datetime | None = None):
        current = now or datetime.now(timezone.utc)
        day = current.astimezone(timezone.utc).date().isoformat()
        timestamp = current.timestamp()
        user = self.user_scope(user_id)
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            cooldown = connection.execute(
                "SELECT until_at FROM off_topic_cooldowns WHERE scope=?", (user,)
            ).fetchone()
            if cooldown and cooldown[0] > timestamp:
                raise TopicCooldown(cooldown[0] - timestamp)
            connection.execute("DELETE FROM off_topic_cooldowns WHERE until_at<=?", (timestamp,))
            connection.execute(
                "DELETE FROM off_topic_events WHERE occurred_at<=?", (timestamp - self.off_topic_window_seconds,)
            )
            for scope, limit in (("all", self.daily_limit), (user, self.user_limit)):
                row = connection.execute(
                    "SELECT count FROM requests WHERE day=? AND scope=?", (day, scope)
                ).fetchone()
                if (row[0] if row else 0) >= limit:
                    raise BudgetExceeded("The daily AI request limit has been reached.")
            for scope in ("all", user):
                connection.execute(
                    "INSERT INTO requests VALUES (?, ?, 1) "
                    "ON CONFLICT(day,scope) DO UPDATE SET count=count+1", (day, scope)
                )
            connection.execute("DELETE FROM requests WHERE day < date(?, '-7 days')", (day,))
