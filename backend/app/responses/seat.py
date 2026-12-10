from dataclasses import dataclass, field


@dataclass
class SeatResponse:
    seat_id: str  # "car-rowLETTER", e.g. "2-3A"
    car_no: int
    row_no: int
    seat_letter: str

    @classmethod
    def from_row(cls, row: dict) -> "SeatResponse":
        return cls(
            seat_id=f"{row['car_no']}-{row['row_no']}{row['seat_letter']}",
            car_no=row["car_no"],
            row_no=row["row_no"],
            seat_letter=row["seat_letter"],
        )


@dataclass
class SeatAvailabilityResponse:
    available_seat_count: int
    seats: list[SeatResponse] = field(default_factory=list)
