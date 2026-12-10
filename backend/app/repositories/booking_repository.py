from datetime import date
from typing import Any

import psycopg

BOOKING_COLUMNS = """
    b.booking_id, b.user_id, b.train_no,
    to_char(b.travel_date, 'YYYY-MM-DD') AS date,
    b.from_station_id, b.to_station_id,
    to_char(f.stop_time, 'HH24:MI') AS departure_time,
    to_char(t.stop_time, 'HH24:MI') AS arrival_time,
    b.seat_count, b.preference, b.adjacent, b.status
"""

BOOKING_FROM = """
    FROM bookings b
    JOIN train_stops f ON f.train_no = b.train_no AND f.station_id = b.from_station_id
    JOIN train_stops t ON t.train_no = b.train_no AND t.station_id = b.to_station_id
"""


class BookingRepository:
    """Bookings, their tickets, and the per-(train, date) lock row."""

    def __init__(self, conn: psycopg.Connection):
        self.conn = conn

    def lock_train_run(self, train_no: str, day: date) -> None:
        """Take an exclusive row lock on (train, date), creating the row if needed.

        Every transaction that allocates or releases seats of this train on this
        date calls this first, so they run one at a time: two requests can never
        both see the same seat as free. The lock is held until COMMIT/ROLLBACK.
        Requests for other trains/dates lock other rows and are not blocked.
        """
        self.conn.execute(
            "INSERT INTO train_runs (train_no, run_date) VALUES (%s, %s) "
            "ON CONFLICT (train_no, run_date) DO NOTHING",
            (train_no, day),
        )
        self.conn.execute(
            "SELECT 1 FROM train_runs WHERE train_no = %s AND run_date = %s FOR UPDATE",
            (train_no, day),
        )

    def insert_booking(
        self,
        user_id: str,
        train_no: str,
        day: date,
        from_station_id: str,
        to_station_id: str,
        seat_count: int,
        preference: str | None,
        adjacent: bool,
    ) -> str:
        row = self.conn.execute(
            """
            INSERT INTO bookings (user_id, train_no, travel_date, from_station_id,
                                  to_station_id, seat_count, preference, adjacent)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING booking_id
            """,
            (
                user_id,
                train_no,
                day,
                from_station_id,
                to_station_id,
                seat_count,
                preference,
                adjacent,
            ),
        ).fetchone()
        return row["booking_id"]

    def insert_tickets(
        self,
        booking_id: str,
        train_no: str,
        day: date,
        from_seq: int,
        to_seq: int,
        seats: list[dict[str, Any]],
    ) -> None:
        with self.conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO tickets (booking_id, train_no, travel_date,
                                     car_no, row_no, seat_letter, segment)
                VALUES (%s, %s, %s, %s, %s, %s, int4range(%s, %s))
                """,
                [
                    (
                        booking_id,
                        train_no,
                        day,
                        s["car_no"],
                        s["row_no"],
                        s["seat_letter"],
                        from_seq,
                        to_seq,
                    )
                    for s in seats
                ],
            )

    def find(self, user_id: str, booking_id: str | None = None) -> list[dict[str, Any]]:
        """A user's bookings (optionally only one), oldest first, with seats."""
        rows = self.conn.execute(
            f"""
            SELECT {BOOKING_COLUMNS}
            {BOOKING_FROM}
            WHERE b.user_id = %(user)s
              AND (%(bid)s::varchar IS NULL OR b.booking_id = %(bid)s)
            ORDER BY b.created_at, b.booking_id
            """,
            {"user": user_id, "bid": booking_id},
        ).fetchall()
        if not rows:
            return rows

        seats_by_booking: dict[str, list] = {r["booking_id"]: [] for r in rows}
        for s in self.conn.execute(
            """
            SELECT booking_id, car_no, row_no, seat_letter
            FROM tickets
            WHERE booking_id = ANY(%s)
            ORDER BY booking_id, car_no, row_no, seat_letter
            """,
            (list(seats_by_booking),),
        ).fetchall():
            seats_by_booking[s["booking_id"]].append(s)
        for r in rows:
            r["seats"] = seats_by_booking[r["booking_id"]]
        return rows

    def get_for_update(self, booking_id: str, user_id: str) -> dict[str, Any] | None:
        """Lock one of the user's bookings (None if it is not theirs / missing)."""
        return self.conn.execute(
            """
            SELECT booking_id, train_no, travel_date, status
            FROM bookings
            WHERE booking_id = %s AND user_id = %s
            FOR UPDATE
            """,
            (booking_id, user_id),
        ).fetchone()

    def cancel(self, booking_id: str) -> None:
        """Mark the booking cancelled and release all of its seats."""
        self.conn.execute(
            "UPDATE bookings SET status = 'cancelled', cancelled_at = now() "
            "WHERE booking_id = %s",
            (booking_id,),
        )
        self.conn.execute(
            "UPDATE tickets SET active = FALSE WHERE booking_id = %s", (booking_id,)
        )
