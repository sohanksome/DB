from datetime import date
from typing import Any

import psycopg

# A seat is free for the segment [a, b) of a train on a date when no *active*
# ticket of the same train/date/seat has a segment overlapping [a, b).
# int4range(a, b) is half-open, so touching segments (x->y and y->z) do not overlap.
# Used as a fragment by both the schedule search and the seat queries.
FREE_SEAT_CONDITION = """
    NOT EXISTS (
        SELECT 1
        FROM tickets tk
        WHERE tk.active
          AND tk.train_no    = s.train_no
          AND tk.travel_date = {date}
          AND tk.car_no      = s.car_no
          AND tk.row_no      = s.row_no
          AND tk.seat_letter = s.seat_letter
          AND tk.segment && int4range({a}, {b})
    )
"""


class TrainRepository:
    """Trains, their running days, stops and seats."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def runs_on(self, train_no: str, day: date) -> bool:
        """Does the train exist and run on that weekday?"""
        row = self.conn.execute(
            """
            SELECT EXISTS (
                SELECT 1 FROM train_days
                WHERE train_no = %s AND weekday = EXTRACT(ISODOW FROM %s::date)
            ) AS ok
            """,
            (train_no, day),
        ).fetchone()
        return row["ok"]

    def get_segment(
        self, train_no: str, from_station_id: str, to_station_id: str
    ) -> dict[str, Any] | None:
        """Stop numbers and times of a segment; None unless the train stops at
        both stations in that order."""
        return self.conn.execute(
            """
            SELECT f.stop_seq AS from_seq, t.stop_seq AS to_seq,
                   to_char(f.stop_time, 'HH24:MI') AS departure_time,
                   to_char(t.stop_time, 'HH24:MI') AS arrival_time
            FROM train_stops f
            JOIN train_stops t ON t.train_no = f.train_no
            WHERE f.train_no = %s AND f.station_id = %s AND t.station_id = %s
              AND f.stop_seq < t.stop_seq
            """,
            (train_no, from_station_id, to_station_id),
        ).fetchone()

    def search_schedules(
        self,
        day: date,
        from_station_id: str,
        to_station_id: str,
        time_from: str | None,
        time_to: str | None,
    ) -> list[dict[str, Any]]:
        """Trains running on `day` that stop at from and then to, with the number
        of seats free for that whole segment."""
        free = FREE_SEAT_CONDITION.format(
            date="%(day)s", a="fs.stop_seq", b="ts.stop_seq"
        )
        return self.conn.execute(
            f"""
            SELECT tr.train_no,
                   to_char(fs.stop_time, 'HH24:MI') AS departure_time,
                   to_char(ts.stop_time, 'HH24:MI') AS arrival_time,
                   (SELECT count(*) FROM seats s
                    WHERE s.train_no = tr.train_no AND {free})::int AS remain_seats
            FROM trains tr
            JOIN train_days d  ON d.train_no = tr.train_no
                              AND d.weekday = EXTRACT(ISODOW FROM %(day)s::date)
            JOIN train_stops fs ON fs.train_no = tr.train_no AND fs.station_id = %(from)s
            JOIN train_stops ts ON ts.train_no = tr.train_no AND ts.station_id = %(to)s
            WHERE fs.stop_seq < ts.stop_seq
              AND (%(tf)s::time IS NULL OR fs.stop_time >= %(tf)s::time)
              AND (%(tt)s::time IS NULL OR fs.stop_time <= %(tt)s::time)
            ORDER BY fs.stop_time, tr.train_no
            """,
            {
                "day": day,
                "from": from_station_id,
                "to": to_station_id,
                "tf": time_from,
                "tt": time_to,
            },
        ).fetchall()

    def free_seats(
        self, train_no: str, day: date, from_seq: int, to_seq: int
    ) -> list[dict[str, Any]]:
        """Seats free for the whole segment, sorted by car, row, letter."""
        free = FREE_SEAT_CONDITION.format(date="%(day)s", a="%(a)s", b="%(b)s")
        return self.conn.execute(
            f"""
            SELECT s.car_no, s.row_no, s.seat_letter
            FROM seats s
            WHERE s.train_no = %(train)s AND {free}
            ORDER BY s.car_no, s.row_no, s.seat_letter
            """,
            {"train": train_no, "day": day, "a": from_seq, "b": to_seq},
        ).fetchall()
