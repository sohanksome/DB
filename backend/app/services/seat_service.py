from app.core.database import get_connection
from app.core.validation import parse_date, require_str
from app.repositories.train_repository import TrainRepository
from app.responses.seat import SeatAvailabilityResponse, SeatResponse
from app.services.common import check_stations, resolve_segment


class SeatService:
    def available(self, args: dict) -> SeatAvailabilityResponse:
        train_no = require_str(args, "train_no")
        day = parse_date(args.get("date"))
        from_id = require_str(args, "from_station_id")
        to_id = require_str(args, "to_station_id")

        with get_connection() as conn:
            check_stations(conn, from_id, to_id)
            seg = resolve_segment(conn, train_no, day, from_id, to_id)
            rows = TrainRepository(conn).free_seats(
                train_no, day, seg["from_seq"], seg["to_seq"]
            )
        seats = [SeatResponse.from_row(r) for r in rows]
        return SeatAvailabilityResponse(available_seat_count=len(seats), seats=seats)
