from typing import Any

import psycopg


class StationRepository:
    """Database access for the stations table."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def list_all(self) -> list[dict[str, Any]]:
        """All stations, north to south."""
        return self.conn.execute(
            "SELECT station_id, name FROM stations ORDER BY seq"
        ).fetchall()

    def count_existing(self, *station_ids: str) -> int:
        """How many of the given (distinct) station IDs exist."""
        row = self.conn.execute(
            "SELECT count(*) AS n FROM stations WHERE station_id = ANY(%s)",
            (list(set(station_ids)),),
        ).fetchone()
        return row["n"]
