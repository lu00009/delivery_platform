from app.core.errors import NotFound


class LandmarkNotFound(NotFound):
    default_code = "LANDMARK_NOT_FOUND"
    default_message = "Landmark not found."
