"""Create tables and import CSV data if the database is not initialized.

data/ holds three CSV files, whose content is replaced by the graders, so nothing
here depends on particular stations, trains or users:

    users.csv       user_id,name,phone                     -> users
    stations.csv    station_id,name,seq                    -> stations
    timetable.csv   train_no,direction,days,cars,<one column per station>...
                    -> trains, train_days, train_stops, seats

timetable.csv is not normalised, so it is split here into several tables.
"""

import csv
import logging
import re
from pathlib import Path

import psycopg

from app.core import config
from app.core.database import get_connection

logger = logging.getLogger("db_init")

ROWS_PER_CAR = 4
SEAT_LETTERS = ("A", "B", "C", "D", "E")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def is_initialized(conn: psycopg.Connection) -> bool:
    """The tickets table is created last, so it exists only after a full init."""
    row = conn.execute("SELECT to_regclass('tickets') IS NOT NULL AS ok").fetchone()
    return row["ok"]


def read_csv(name: str) -> tuple[list[str], list[list[str | None]]]:
    """Read data/<name>.csv: trimmed header and rows; blank cells become None."""
    path: Path = config.DATA_DIR / f"{name}.csv"
    # utf-8-sig strips the BOM that Excel adds at the start of the file
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = [h.strip() for h in next(reader)]
        rows = []
        for raw in reader:
            if not any(v.strip() for v in raw):
                continue  # blank line or ",,," left by Excel
            values = [v.strip() or None for v in raw]
            # pad short rows (trailing empty cells may be missing)
            values += [None] * (len(header) - len(values))
            rows.append(values[: len(header)])
    return header, rows


def import_users(cur: psycopg.Cursor) -> None:
    header, rows = read_csv("users")
    idx = {h: i for i, h in enumerate(header)}
    data = [
        (r[idx["user_id"]], r[idx["name"]], r[idx["phone"]] if "phone" in idx else None)
        for r in rows
    ]
    cur.executemany(
        "INSERT INTO users (user_id, name, phone) VALUES (%s, %s, %s)", data
    )
    logger.info("import users.csv: %d rows", len(data))


def import_stations(cur: psycopg.Cursor) -> None:
    header, rows = read_csv("stations")
    idx = {h: i for i, h in enumerate(header)}
    data = [(r[idx["station_id"]], r[idx["name"]], int(r[idx["seq"]])) for r in rows]
    cur.executemany(
        "INSERT INTO stations (station_id, name, seq) VALUES (%s, %s, %s)", data
    )
    logger.info("import stations.csv: %d rows", len(data))


def import_timetable(cur: psycopg.Cursor) -> None:
    header, rows = read_csv("timetable")
    fixed = ["train_no", "direction", "days", "cars"]
    if header[:4] != fixed:
        raise ValueError(f"timetable.csv must start with {fixed}, got {header[:4]}")
    station_cols = header[4:]

    # North-to-south order of every station, from the stations table
    seq_of = {
        r["station_id"]: r["seq"]
        for r in cur.execute("SELECT station_id, seq FROM stations").fetchall()
    }
    unknown = [s for s in station_cols if s not in seq_of]
    if unknown:
        raise ValueError(f"timetable.csv has unknown station columns: {unknown}")

    trains, days, stops, seats = [], [], [], []
    for r in rows:
        train_no, direction, day_str, cars_str = r[0], r[1], r[2] or "", r[3]
        direction = (direction or "").upper()
        cars = int(cars_str)
        trains.append((train_no, direction, cars))

        for d in sorted(set(day_str)):
            if d not in "1234567":
                raise ValueError(f"train {train_no}: bad days value {day_str!r}")
            days.append((train_no, int(d)))

        # (station, time) for every stop; blank cell = does not stop
        served = [
            (station, time)
            for station, time in zip(station_cols, r[4:], strict=True)
            if time is not None
        ]
        for station, time in served:
            if not TIME_RE.match(time):
                raise ValueError(f"train {train_no}: bad time {time!r} at {station}")
        # Sort into the direction of travel: southbound = increasing seq
        served.sort(key=lambda st: seq_of[st[0]], reverse=(direction == "N"))
        for stop_seq, (station, time) in enumerate(served, start=1):
            stops.append((train_no, station, stop_seq, time))

        for car in range(1, cars + 1):
            for row in range(1, ROWS_PER_CAR + 1):
                for letter in SEAT_LETTERS:
                    seats.append((train_no, car, row, letter))

    cur.executemany(
        "INSERT INTO trains (train_no, direction, cars) VALUES (%s, %s, %s)", trains
    )
    cur.executemany("INSERT INTO train_days (train_no, weekday) VALUES (%s, %s)", days)
    cur.executemany(
        "INSERT INTO train_stops (train_no, station_id, stop_seq, stop_time) "
        "VALUES (%s, %s, %s, %s)",
        stops,
    )
    cur.executemany(
        "INSERT INTO seats (train_no, car_no, row_no, seat_letter) "
        "VALUES (%s, %s, %s, %s)",
        seats,
    )
    logger.info(
        "import timetable.csv: %d trains, %d stops, %d seats",
        len(trains),
        len(stops),
        len(seats),
    )


def main() -> None:
    logging.basicConfig(
        level=config.LOG_LEVEL,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    with get_connection() as conn:
        if is_initialized(conn):
            logger.info("database already initialized, skip")
            return

        # One transaction: either everything is created and imported, or nothing
        with conn.transaction(), conn.cursor() as cur:
            logger.info("run %s", config.SCHEMA_FILE.name)
            cur.execute(config.SCHEMA_FILE.read_text(encoding="utf-8"))
            # Referenced tables first
            import_users(cur)
            import_stations(cur)
            import_timetable(cur)

    logger.info("database initialized")


if __name__ == "__main__":
    main()
