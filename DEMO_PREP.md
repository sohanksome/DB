# Mini THSR — Group 23 Demo Prep

Demo ≈ 30 min: script test (~1 min) → Q&A (30%) → live code change (20%).
Absent members get 0 for both. **Everyone** should be able to answer every question below.

---

## 1. Where things are (learn this first)

| Want to change… | File |
| --- | --- |
| Tables / constraints | `schema/schema.sql` |
| CSV import | `backend/db_init.py` |
| SQL queries | `backend/app/repositories/*.py` |
| Business rules (validation, seat choice, transaction) | `backend/app/services/*.py` |
| URL routes | `backend/app/api/*.py` (+ register in `api/__init__.py`) |
| JSON response fields | `backend/app/responses/*.py` |
| Error codes | `backend/app/core/errors.py` |
| Frontend calls | `frontend/js/main.js`; proxy paths in `frontend/nginx.conf` |

Request flow: `api` (route) → `services` (rules) → `repositories` (SQL) → PostgreSQL.

After changing the schema or CSV handling: `docker compose down -v && docker compose up --build`
(init only runs on an empty database). After changing Python only: `docker compose up --build`.

---

## 2. Likely Q&A questions

### Database design / normalization

**Q: Why not store timetable.csv as one table?**
It violates 1NF/3NF: `days` packs several weekdays into one string (not atomic), and one row
holds every station's time as separate columns (repeating group; adding a station means
adding a column). We split it into:
- `trains(train_no, direction, cars)` — facts about the train only
- `train_days(train_no, weekday)` — one row per running day (atomic)
- `train_stops(train_no, station_id, stop_seq, stop_time)` — one row per stop
- `seats(train_no, car_no, row_no, seat_letter)` — generated from `cars`

**Q: What are the keys of `train_stops`? Any partial dependency?**
PK `(train_no, station_id)`; also UNIQUE `(train_no, stop_seq)`. `stop_seq` and `stop_time`
depend on the whole key (a station's time differs per train) → 2NF. No non-key column
depends on another non-key column → 3NF.

**Q: What is `stop_seq` and why store it?**
Stop number in the train's **direction of travel** (1 = first stop). With it, "from comes
before to" is just `from.stop_seq < to.stop_seq` for both southbound and northbound
trains, so there's no special case for direction N.

**Q: Why is there redundancy in `tickets` (train_no, travel_date, segment, active)?**
On purpose, so the database can enforce "no double-booked seat" itself with an
**exclusion constraint** (a constraint can only look at columns of its own row).
Consistency is protected: `(booking_id, train_no, travel_date)` is a foreign key to
`bookings`, and segment/active are only written in the same transaction as the booking.

**Q: Show me the constraints you use.**
PK/FK everywhere; CHECKs: `direction IN ('S','N')`, `cars >= 1`, `weekday 1..7`,
`row_no 1..4`, `seat_letter IN (A..E)`, `seat_count 1..5`, `preference IN (window, aisle)`,
`status IN (confirmed, cancelled)`, `from <> to`, "preference only with 1 ticket",
"adjacent only with ≥2 tickets", "cancelled_at set iff status = cancelled";
EXCLUDE constraint on overlapping active tickets.

**Q: How is `booking_id` generated?**
A sequence: `'B' || lpad(nextval('booking_no_seq'), 6, '0')` → `B000001`. Sequences are
safe under concurrency (never hand out the same number twice).

### Segment (interval) logic

**Q: How do you decide if a seat is free from A to B?**
Each ticket stores `segment = int4range(from_stop_seq, to_stop_seq)`, a **half-open**
range `[from, to)`. A seat is free if no *active* ticket for the same train, date and seat
has a segment that overlaps (`&&`) ours. See `FREE_SEAT_CONDITION` in
`repositories/train_repository.py`.

**Q: Taipei→Taichung is sold. Can Taichung→Zuoying use the same seat? Why?**
Yes. Stops 1–5 → `[1,5)`, Taichung→Zuoying → `[5,8)`. Half-open ranges that only touch
do not overlap, so passenger 1 gets off at Taichung and passenger 2 gets on there.
Banqiao→Hsinchu `[2,4)` overlaps `[1,5)` → not sellable.

**Q: How is `remain_seats` in /schedules computed?**
Same rule, as a `count(*)` subquery per train in the schedule SQL, so it always matches
`/seats` for the same segment.

### Transactions & concurrency

**Q: Two people book the last seat at the same moment. What happens?**
Each booking transaction first runs
`SELECT ... FROM train_runs WHERE train_no=? AND run_date=? FOR UPDATE`.
Only one transaction can hold that row lock; the second **waits**. The first picks the
seat, inserts, COMMITs (releases the lock). The second then reads free seats again, sees
0, raises `NO_SEAT` → ROLLBACK. Exactly one succeeds.

**Q: Why lock a `train_runs` row and not the seat rows?**
Free seats are computed from tickets that **don't exist yet**; you can't lock a row that
isn't there (a "phantom"). Locking one row per (train, date) serializes all seat changes
for that train/day, while other trains/days run in parallel.

**Q: Where does the `train_runs` row come from?**
`INSERT ... ON CONFLICT DO NOTHING` right before the `FOR UPDATE`. If two transactions
insert at once, the second waits on the unique key, then does nothing and locks the row.

**Q: Which isolation level? Is it enough?**
PostgreSQL default READ COMMITTED. Enough because every statement after taking the lock
sees all previously committed bookings.

**Q: A 3-ticket order but only 2 seats left — what's left in the DB?**
Nothing. Seat check happens before any INSERT and everything is inside
`with conn.transaction():`; any exception → ROLLBACK. Multi-ticket orders are all-or-nothing.

**Q: Where exactly is BEGIN / COMMIT / ROLLBACK in your code?**
`booking_service.py`: `with conn.transaction():` issues BEGIN; leaving the block normally
→ COMMIT; leaving by exception (e.g. `NoSeat`) → ROLLBACK. Connections are autocommit
otherwise (`core/database.py`).

**Q: Can cancel and book deadlock?**
No. Booking locks only `train_runs`. Cancel locks the booking row, then `train_runs`.
There's no cycle (booking never waits for a booking row held by cancel).

**Q: What if two requests cancel the same order at once?**
Cancel locks the booking row with `FOR UPDATE`; the second waits, then sees
`status = cancelled` → `409 ALREADY_CANCELLED`.

**Q: What if your lock logic had a bug?**
The exclusion constraint would reject the INSERT (we map that to `NO_SEAT`).

### Seat allocation

**Q: How do you choose seats?** (`choose_seats` in `booking_service.py`, in spec order)
1. free < requested → `NO_SEAT`
2. preference (1 ticket): window = A/E, aisle = C/D; none → `NO_PREFERENCE`
3. adjacent (2–5): same car + row + consecutive letters (C–D across the aisle counts);
   none → `NO_ADJACENT_SEATS`
4. otherwise: an adjacent group if there is one, else the first free seats.

### API / errors

| Case | Response |
| --- | --- |
| body not JSON | 400 INVALID_JSON |
| missing field, bad format, unknown user/station, wrong order, seat_count ∉ 1..5, bad preference, preference with >1 ticket, adjacent with 1 ticket | 422 INVALID_PARAMETER |
| train doesn't exist / doesn't run that day / outside 2026-12-01..2027-01-31 | 404 NOT_FOUND |
| cancel: order not found or belongs to someone else | 404 NOT_FOUND |
| GET /bookings for someone else's order | 200 `[]` |

**Q: Why no ORM / how do you prevent SQL injection?**
ORMs are forbidden. All SQL is hand-written with `%s` placeholders; psycopg sends values
separately from the SQL text, so input is never executed as SQL.

---

## 3. Live-change practice (do each once, timed, on a fresh branch)

1. **Add `email` to users.** `schema.sql` (column), `users.csv` handling in
   `db_init.import_users`, return it in `UserResponse` + `user_repository.list_all`.
2. **New endpoint `GET /trains/<train_no>`** returning direction, cars, stops in order.
   New repo method → service → blueprint → register in `api/__init__.py` → nginx path.
3. **Cars have 5 rows instead of 4.** `ROWS_PER_CAR` in `db_init.py` + `row_no` CHECK in
   schema (+ test the `/seats` count).
4. **Max 6 tickets per order.** `MAX_TICKETS` in `booking_service.py` + CHECK in schema.
5. **Add a "middle" preference (B seats).** `PREFERENCE_LETTERS` + schema CHECK.
6. **Show only trains with seats left** (`?available_only=true` on /schedules).
   Add a param in `schedule_service.search` and a `HAVING`/`WHERE remain_seats > 0`.
7. **Can't cancel on/after the travel date.** In `cancel()`, compare `travel_date` with
   today → new 409 error class in `errors.py`.
8. **Count a user's bookings** (`GET /users/<id>/stats`): `SELECT status, count(*) ... GROUP BY status`.

Tip: run `docker compose logs -f backend` while testing — Python tracebacks appear there.
