-- =============================================================================
-- Mini THSR schema (PostgreSQL 17)
--
-- Entities
--   users          passengers (from users.csv)
--   stations       stations in north-to-south order (from stations.csv)
--   trains         one row per train number (from timetable.csv)
--   train_days     weekdays a train runs on (1 = Mon ... 7 = Sun), from the "days" column
--   train_stops    one row per (train, station) the train stops at, from the station columns
--   seats          physical seats of each train, generated from trains.cars
--   train_runs     one row per (train, date) that has ever been booked; its row lock
--                  serialises all seat allocation for that train on that date
--   bookings       orders (1-5 tickets, same train / date / segment)
--   tickets        one seat of one booking
--
-- The CSV files are not normalised (timetable.csv packs days, cars and every stop
-- time into one row); db_init.py splits them into the tables above.
-- =============================================================================

-- Needed so the exclusion constraint on tickets can mix "=" on scalar columns with
-- "&&" (overlap) on a range column.
CREATE EXTENSION IF NOT EXISTS btree_gist;

CREATE TABLE users (
    user_id VARCHAR(20) PRIMARY KEY,
    name    VARCHAR(50) NOT NULL CHECK (btrim(name) <> ''),
    phone   VARCHAR(20)
);

CREATE TABLE stations (
    station_id VARCHAR(10) PRIMARY KEY,
    name       VARCHAR(50) NOT NULL CHECK (btrim(name) <> ''),
    seq        INTEGER     NOT NULL UNIQUE CHECK (seq >= 1)   -- 1 = northernmost
);

CREATE TABLE trains (
    train_no  VARCHAR(10) PRIMARY KEY,
    direction CHAR(1)     NOT NULL CHECK (direction IN ('S', 'N')),
    cars      INTEGER     NOT NULL CHECK (cars >= 1)
);

CREATE TABLE train_days (
    train_no VARCHAR(10) NOT NULL REFERENCES trains (train_no) ON DELETE CASCADE,
    weekday  SMALLINT    NOT NULL CHECK (weekday BETWEEN 1 AND 7),  -- ISO: 1 = Monday
    PRIMARY KEY (train_no, weekday)
);

-- stop_seq is the 1-based order of the stop in the train's direction of travel,
-- so for every train a segment from -> to is valid iff from.stop_seq < to.stop_seq.
-- stop_time is the departure time (the arrival time for the terminal station).
CREATE TABLE train_stops (
    train_no   VARCHAR(10) NOT NULL REFERENCES trains (train_no) ON DELETE CASCADE,
    station_id VARCHAR(10) NOT NULL REFERENCES stations (station_id),
    stop_seq   INTEGER     NOT NULL CHECK (stop_seq >= 1),
    stop_time  TIME        NOT NULL,
    PRIMARY KEY (train_no, station_id),
    UNIQUE (train_no, stop_seq)
);
CREATE INDEX idx_train_stops_station ON train_stops (station_id);

-- Seat layout: every car has rows 1-4, each row is A B C | aisle | D E.
CREATE TABLE seats (
    train_no    VARCHAR(10) NOT NULL REFERENCES trains (train_no) ON DELETE CASCADE,
    car_no      INTEGER     NOT NULL CHECK (car_no >= 1),
    row_no      INTEGER     NOT NULL CHECK (row_no BETWEEN 1 AND 4),
    seat_letter CHAR(1)     NOT NULL CHECK (seat_letter IN ('A', 'B', 'C', 'D', 'E')),
    PRIMARY KEY (train_no, car_no, row_no, seat_letter)
);

-- A (train, date) "service". Created lazily on the first booking; every booking or
-- cancellation of that service first locks this row with SELECT ... FOR UPDATE.
CREATE TABLE train_runs (
    train_no VARCHAR(10) NOT NULL REFERENCES trains (train_no),
    run_date DATE        NOT NULL,
    PRIMARY KEY (train_no, run_date)
);

CREATE SEQUENCE booking_no_seq;

CREATE TABLE bookings (
    booking_id      VARCHAR(20) PRIMARY KEY
                    DEFAULT ('B' || lpad(nextval('booking_no_seq')::text, 6, '0')),
    user_id         VARCHAR(20) NOT NULL REFERENCES users (user_id),
    train_no        VARCHAR(10) NOT NULL,
    travel_date     DATE        NOT NULL,
    from_station_id VARCHAR(10) NOT NULL,
    to_station_id   VARCHAR(10) NOT NULL,
    seat_count      INTEGER     NOT NULL CHECK (seat_count BETWEEN 1 AND 5),
    preference      VARCHAR(10) CHECK (preference IN ('window', 'aisle')),
    adjacent        BOOLEAN     NOT NULL DEFAULT FALSE,
    status          VARCHAR(10) NOT NULL DEFAULT 'confirmed'
                    CHECK (status IN ('confirmed', 'cancelled')),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    cancelled_at    TIMESTAMPTZ,
    FOREIGN KEY (train_no, travel_date) REFERENCES train_runs (train_no, run_date),
    FOREIGN KEY (train_no, from_station_id) REFERENCES train_stops (train_no, station_id),
    FOREIGN KEY (train_no, to_station_id)   REFERENCES train_stops (train_no, station_id),
    CHECK (from_station_id <> to_station_id),
    CHECK (preference IS NULL OR seat_count = 1),       -- preference: single ticket only
    CHECK (NOT adjacent OR seat_count >= 2),            -- adjacent: 2-5 tickets only
    CHECK ((status = 'cancelled') = (cancelled_at IS NOT NULL)),
    UNIQUE (booking_id, train_no, travel_date)          -- target of the tickets FK below
);
CREATE INDEX idx_bookings_user ON bookings (user_id, booking_id);

-- One ticket = one seat of one booking.
--
-- train_no / travel_date / segment / active repeat facts of the parent booking.
-- This is deliberate, controlled redundancy: it lets the database itself enforce
-- "no seat is held by two overlapping valid tickets" with an exclusion constraint,
-- as a last line of defence behind the row lock used by the application.
--   * (booking_id, train_no, travel_date) is a FK to bookings, so those can't drift;
--   * segment and active are written only together with the booking (same transaction).
-- segment = int4range(from_stop_seq, to_stop_seq) which is half-open [from, to),
-- so Taipei->Taichung and Taichung->Zuoying do NOT overlap (a seat freed at a station
-- can be boarded at that station).
CREATE TABLE tickets (
    booking_id  VARCHAR(20) NOT NULL,
    train_no    VARCHAR(10) NOT NULL,
    travel_date DATE        NOT NULL,
    car_no      INTEGER     NOT NULL,
    row_no      INTEGER     NOT NULL,
    seat_letter CHAR(1)     NOT NULL,
    segment     INT4RANGE   NOT NULL CHECK (NOT isempty(segment)),
    active      BOOLEAN     NOT NULL DEFAULT TRUE,
    PRIMARY KEY (booking_id, car_no, row_no, seat_letter),
    FOREIGN KEY (booking_id, train_no, travel_date)
        REFERENCES bookings (booking_id, train_no, travel_date) ON DELETE CASCADE,
    FOREIGN KEY (train_no, car_no, row_no, seat_letter)
        REFERENCES seats (train_no, car_no, row_no, seat_letter),
    EXCLUDE USING gist (
        train_no    WITH =,
        travel_date WITH =,
        car_no      WITH =,
        row_no      WITH =,
        seat_letter WITH =,
        segment     WITH &&
    ) WHERE (active)
);
CREATE INDEX idx_tickets_run ON tickets (train_no, travel_date) WHERE active;
