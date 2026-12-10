from flask import Flask

from app.api.bookings import bookings_bp
from app.api.schedules import schedules_bp
from app.api.seats import seats_bp
from app.api.stations import stations_bp
from app.api.users import users_bp


def register_blueprints(app: Flask) -> None:
    """Register all API routes on the Flask app (one Blueprint per feature)."""
    app.register_blueprint(users_bp)
    app.register_blueprint(stations_bp)
    app.register_blueprint(schedules_bp)
    app.register_blueprint(seats_bp)
    app.register_blueprint(bookings_bp)
