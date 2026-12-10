from app.core.database import get_connection
from app.core.validation import parse_date, parse_time, require_str
from app.repositories.train_repository import TrainRepository
from app.responses.schedule import ScheduleResponse
from app.services.common import check_stations, in_service_period


class ScheduleService:
    def search(self, args: dict) -> list[ScheduleResponse]:
        day = parse_date(args.get("date"))
        from_id = require_str(args, "from_station_id")
        to_id = require_str(args, "to_station_id")
        time_from = args.get("departure_time_from") or None
        time_to = args.get("departure_time_to") or None
        if time_from is not None:
            parse_time(time_from, "departure_time_from")
        if time_to is not None:
            parse_time(time_to, "departure_time_to")
        # time_from > time_to is not an error: no train matches, so the list is empty

        with get_connection() as conn:
            check_stations(conn, from_id, to_id)
            if not in_service_period(day):
                return []
            rows = TrainRepository(conn).search_schedules(
                day, from_id, to_id, time_from, time_to
            )
        return [ScheduleResponse(date=day.isoformat(), **row) for row in rows]
