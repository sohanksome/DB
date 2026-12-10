from dataclasses import asdict

from flask import Blueprint, jsonify, request

from app.services.seat_service import SeatService

seats_bp = Blueprint("seats", __name__)
seat_service = SeatService()


@seats_bp.get("/seats")
def available_seats():
    """GET /seats?train_no=&date=&from_station_id=&to_station_id="""
    return jsonify(asdict(seat_service.available(request.args.to_dict())))
