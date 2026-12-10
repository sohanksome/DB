from dataclasses import asdict

from flask import Blueprint, jsonify, request

from app.services.schedule_service import ScheduleService

schedules_bp = Blueprint("schedules", __name__)
schedule_service = ScheduleService()


@schedules_bp.get("/schedules")
def search_schedules():
    """GET /schedules?date=&from_station_id=&to_station_id=
    [&departure_time_from=HH:MM][&departure_time_to=HH:MM]"""
    schedules = schedule_service.search(request.args.to_dict())
    return jsonify([asdict(s) for s in schedules])
