"""Checks shared by the schedule, seat and booking services."""

from datetime import date

import psycopg

from app.core import config
from app.core.errors import InvalidParameter, NotFound
from app.repositories.station_repository import StationRepository
from app.repositories.train_repository import TrainRepository


def in_service_period(day: date) -> bool:
    return config.SERVICE_START <= day.isoformat() <= config.SERVICE_END


def check_stations(conn: psycopg.Connection, from_id: str, to_id: str) -> None:
    """422 if a station is unknown or both are the same."""
    if from_id == to_id:
        raise InvalidParameter("from_station_id and to_station_id must differ")
    if StationRepository(conn).count_existing(from_id, to_id) != 2:
        raise InvalidParameter("unknown station")


def resolve_segment(
    conn: psycopg.Connection, train_no: str, day: date, from_id: str, to_id: str
) -> dict:
    """Check that the train runs on `day` (else 404) and stops at from then to
    (else 422). Returns from_seq, to_seq, departure_time, arrival_time."""
    trains = TrainRepository(conn)
    if not in_service_period(day) or not trains.runs_on(train_no, day):
        raise NotFound(f"train {train_no} does not run on {day.isoformat()}")
    segment = trains.get_segment(train_no, from_id, to_id)
    if segment is None:
        raise InvalidParameter(
            f"train {train_no} does not stop at {from_id} and then {to_id}"
        )
    return segment
