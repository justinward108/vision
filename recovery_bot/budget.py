"""Reserve requests atomically across restarts and processes. Store no health text."""
from datetime import datetime, timezone
from contextlib import closing
import hashlib
import hmac
from pathlib import Path
import sqlite3


class BudgetExceeded(Exception):
    pass


class Budget:
    def __init__(self, path: Path, secret: str, daily_limit: int, user_limit: int):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.secret = secret.encode()
        self.daily_limit = daily_limit
        self.user_limit = user_limit
        with closing(sqlite3.connect(path, timeout=10)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS requests ("
                "day TEXT NOT NULL, scope TEXT NOT NULL, count INTEGER NOT NULL, "
                "PRIMARY KEY(day, scope))"
            )

    def reserve(self, user_id: int, now: datetime | None = None):
        day = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).date().isoformat()
        user = hmac.new(self.secret, str(user_id).encode(), hashlib.sha256).hexdigest()
        with closing(sqlite3.connect(self.path, timeout=10)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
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
