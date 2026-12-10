from dataclasses import asdict

from flask import Blueprint, jsonify, request

from app.core.validation import json_body
from app.services.booking_service import BookingService

bookings_bp = Blueprint("bookings", __name__)
booking_service = BookingService()


@bookings_bp.post("/bookings")
def create_booking():
    """POST /bookings: book 1-5 seats on one train / date / segment."""
    booking = booking_service.create(json_body(request))
    return jsonify(asdict(booking))


@bookings_bp.get("/bookings")
def list_bookings():
    """GET /bookings?user_id=[&booking_id=]: always a list."""
    bookings = booking_service.list_bookings(request.args.to_dict())
    return jsonify([asdict(b) for b in bookings])


@bookings_bp.post("/bookings/<booking_id>/cancel")
def cancel_booking(booking_id: str):
    """POST /bookings/{booking_id}/cancel with {"user_id": ...}"""
    booking = booking_service.cancel(booking_id, json_body(request))
    return jsonify(asdict(booking))
