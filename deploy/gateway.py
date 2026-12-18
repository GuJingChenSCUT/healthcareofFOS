"""Isolated retired gateway. No access codes or database required."""
def create_app():
    from backend.containment import app
    return app
