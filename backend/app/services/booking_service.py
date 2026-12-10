"""Booking, booking lookup and cancellation.

Concurrency design
------------------
Creating a booking is one transaction:

    BEGIN
      lock the (train, date) row in train_runs   -- SELECT ... FOR UPDATE
      read the seats free for the segment
      choose seats (or fail with 409 -> ROLLBACK, nothing is left behind)
      INSERT booking + tickets
    COMMIT                                       -- lock released here

Because every booking/cancellation of the same train on the same date must first
take the same row lock, they run one after another, and each one sees the seats
committed by the previous one. Two requests can therefore never both pick the
same free seat, and a multi-ticket order is all-or-nothing. Requests for other
trains or dates use other rows and run in parallel.

As a second line of defence the tickets table has an exclusion constraint that
rejects two active tickets for the same seat with overlapping segments.
"""

from collections import defaultdict
from typing import Any

import psycopg

from app.core.database import get_connection
from app.core.errors import (
    AlreadyCancelled,
    InvalidParameter,
    NoAdjacentSeats,
    NoPreference,
    NoSeat,
    NotFound,
)
from app.core.validation import optional_str, parse_date, require_str
from app.repositories.booking_repository import BookingRepository
from app.repositories.train_repository import TrainRepository
from app.repositories.user_repository import UserRepository
from app.responses.booking import BookingResponse
from app.services.common import check_stations, resolve_segment

LETTERS = "ABCDE"
PREFERENCE_LETTERS = {"window": {"A", "E"}, "aisle": {"C", "D"}}
MAX_TICKETS = 5


def adjacent_groups(free: list[dict[str, Any]], n: int) -> list[list[dict]]:
    """All groups of n free seats in the same car and row with consecutive
    letters (the aisle between C and D is not a gap), in seat order."""
    by_row: dict[tuple[int, int], dict[str, dict]] = defaultdict(dict)
    for seat in free:
        by_row[(seat["car_no"], seat["row_no"])][seat["seat_letter"]] = seat
    groups = []
    for key in sorted(by_row):
        row = by_row[key]
        for start in range(len(LETTERS) - n + 1):
            letters = LETTERS[start : start + n]
            if all(letter in row for letter in letters):
                groups.append([row[letter] for letter in letters])
    return groups


def choose_seats(
    free: list[dict[str, Any]], n: int, preference: str | None, adjacent: bool
) -> list[dict[str, Any]]:
    """Pick n seats from `free` (sorted by car, row, letter) or raise the 409
    error the spec asks for. The checks run in the order the spec gives."""
    if len(free) < n:
        raise NoSeat("not enough seats on this segment")

    if preference is not None:  # only allowed with a single ticket
        matching = [
            s for s in free if s["seat_letter"] in PREFERENCE_LETTERS[preference]
        ]
        if not matching:
            raise NoPreference(f"no {preference} seat is available")
        return matching[:1]

    if n == 1:
        return free[:1]

    groups = adjacent_groups(free, n)
    if adjacent:
        if not groups:
            raise NoAdjacentSeats(f"no {n} adjacent seats are available")
        return groups[0]
    # Adjacency not required: still keep the party together when we can
    return groups[0] if groups else free[:n]


class BookingService:
    # ------------------------------------------------------------ create
    def create(self, body: dict) -> BookingResponse:
        user_id = require_str(body, "user_id")
        train_no = require_str(body, "train_no")
        from_id = require_str(body, "from_station_id")
        to_id = require_str(body, "to_station_id")
        day = parse_date(body.get("date"))

        seat_count = body.get("seat_count")
        # bool is a subclass of int in Python, so exclude it explicitly
        if not isinstance(seat_count, int) or isinstance(seat_count, bool):
            raise InvalidParameter("seat_count must be an integer")
        if not 1 <= seat_count <= MAX_TICKETS:
            raise InvalidParameter(f"seat_count must be between 1 and {MAX_TICKETS}")

        preference = body.get("preference")
        if preference is not None and preference not in PREFERENCE_LETTERS:
            raise InvalidParameter("preference must be 'window', 'aisle' or null")
        if preference is not None and seat_count != 1:
            raise InvalidParameter("preference is only allowed for a single ticket")

        adjacent = body.get("adjacent")
        if adjacent is None:
            adjacent = False
        if not isinstance(adjacent, bool):
            raise InvalidParameter("adjacent must be true or false")
        if adjacent and seat_count < 2:
            raise InvalidParameter("adjacent is only allowed for 2 or more tickets")

        with get_connection() as conn:
            if not UserRepository(conn).exists(user_id):
                raise InvalidParameter(f"user {user_id} does not exist")
            check_stations(conn, from_id, to_id)
            seg = resolve_segment(conn, train_no, day, from_id, to_id)

            bookings = BookingRepository(conn)
            try:
                # BEGIN ... COMMIT; any exception inside -> ROLLBACK
                with conn.transaction():
                    bookings.lock_train_run(train_no, day)
                    free = TrainRepository(conn).free_seats(
                        train_no, day, seg["from_seq"], seg["to_seq"]
                    )
                    chosen = choose_seats(free, seat_count, preference, adjacent)
                    booking_id = bookings.insert_booking(
                        user_id,
                        train_no,
                        day,
                        from_id,
                        to_id,
                        seat_count,
                        preference,
                        adjacent,
                    )
                    bookings.insert_tickets(
                        booking_id,
                        train_no,
                        day,
                        seg["from_seq"],
                        seg["to_seq"],
                        chosen,
                    )
                    row = bookings.find(user_id, booking_id)[0]
            except psycopg.errors.ExclusionViolation:
                # Cannot happen while the row lock is used; kept as a safety net
                raise NoSeat("seat was taken by another booking") from None
        return BookingResponse.from_row(row)

    # ------------------------------------------------------------ query
    def list_bookings(self, args: dict) -> list[BookingResponse]:
        user_id = require_str(args, "user_id")
        booking_id = optional_str(args, "booking_id")
        with get_connection() as conn:
            if not UserRepository(conn).exists(user_id):
                raise InvalidParameter(f"user {user_id} does not exist")
            rows = BookingRepository(conn).find(user_id, booking_id)
        return [BookingResponse.from_row(r) for r in rows]

    # ------------------------------------------------------------ cancel
    def cancel(self, booking_id: str, body: dict) -> BookingResponse:
        user_id = require_str(body, "user_id")
        with get_connection() as conn:
            bookings = BookingRepository(conn)
            with conn.transaction():
                # Lock the booking row: two concurrent cancels of the same order
                # are serialised, so only one succeeds and the other gets 409
                booking = bookings.get_for_update(booking_id, user_id)
                if booking is None:
                    raise NotFound(f"booking {booking_id} not found for user {user_id}")
                if booking["status"] == "cancelled":
                    raise AlreadyCancelled(f"booking {booking_id} is already cancelled")
                # Same lock as booking creation: seat changes of one train/date
                # happen one at a time
                bookings.lock_train_run(booking["train_no"], booking["travel_date"])
                bookings.cancel(booking_id)
                row = bookings.find(user_id, booking_id)[0]
        return BookingResponse.from_row(row)
