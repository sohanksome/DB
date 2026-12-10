from dataclasses import dataclass

from app.responses.seat import SeatResponse


@dataclass
class BookingResponse:
    booking_id: str
    user_id: str
    train_no: str
    date: str
    from_station_id: str
    to_station_id: str
    departure_time: str
    arrival_time: str
    seat_count: int
    seats: list[SeatResponse]
    preference: str | None
    preference_met: bool | None  # None: no preference requested
    adjacent_met: bool | None  # None: adjacent seats not requested
    status: str  # "confirmed" | "cancelled"

    @classmethod
    def from_row(cls, row: dict) -> "BookingResponse":
        # A booking only exists if its requirements were met when it was made,
        # so a requested preference / adjacency is always "met".
        return cls(
            booking_id=row["booking_id"],
            user_id=row["user_id"],
            train_no=row["train_no"],
            date=row["date"],
            from_station_id=row["from_station_id"],
            to_station_id=row["to_station_id"],
            departure_time=row["departure_time"],
            arrival_time=row["arrival_time"],
            seat_count=row["seat_count"],
            seats=[SeatResponse.from_row(s) for s in row["seats"]],
            preference=row["preference"],
            preference_met=True if row["preference"] is not None else None,
            adjacent_met=True if row["adjacent"] else None,
            status=row["status"],
        )
