from app.core.errors import NotFound, ValidationFailed


class ReportRangeTooLong(ValidationFailed):
    # details: max_days
    default_code = "REPORT_RANGE_TOO_LONG"
    default_message = "A report covers at most one year."


class ExportNotFound(NotFound):
    # Also the answer for another admin's export.
    default_code = "EXPORT_NOT_FOUND"
    default_message = "The export does not exist."
