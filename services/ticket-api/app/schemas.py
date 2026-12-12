"""API 응답 형식."""

from typing import Literal

from pydantic import BaseModel


class Seat(BaseModel):
    id: int
    seat_no: str
    status: Literal["available", "held", "sold"]


class Hold(BaseModel):
    reservation_id: int
    seat_id: int


class Payment(BaseModel):
    reservation_id: int
    status: Literal["paid"]
