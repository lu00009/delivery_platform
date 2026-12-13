from app.core.errors import Conflict, NotFound, ValidationFailed


class ComplaintNotFound(NotFound):
    # Also the answer for someone else's complaint.
    default_code = "COMPLAINT_NOT_FOUND"
    default_message = "Complaint not found."


class InvalidComplaintTransition(Conflict):
    # details: current_status, requested_status, allowed_next_statuses
    default_code = "INVALID_COMPLAINT_TRANSITION"
    default_message = "The complaint cannot move to that status now."


class ComplaintClosed(Conflict):
    # details: status
    default_code = "COMPLAINT_CLOSED"
    default_message = "The complaint is closed."


class ResolutionNoteRequired(ValidationFailed):
    default_code = "RESOLUTION_NOTE_REQUIRED"
    default_message = "A resolution note is required to resolve or reject a complaint."


class AssigneeNotAdmin(ValidationFailed):
    # details: admin_id
    default_code = "ASSIGNEE_NOT_ADMIN"
    default_message = "Complaints can be assigned only to an active admin."
