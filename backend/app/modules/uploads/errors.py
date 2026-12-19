from app.core.errors import Conflict, Forbidden, NotFound, ValidationFailed


class UnsupportedFileType(ValidationFailed):
    default_code = "UNSUPPORTED_FILE_TYPE"
    default_message = "This file type is not allowed here."


class FileTooLarge(ValidationFailed):
    default_code = "FILE_TOO_LARGE"
    default_message = "The file is too large."


class UploadNotFound(NotFound):
    # Also the answer for another user's upload.
    default_code = "UPLOAD_NOT_FOUND"
    default_message = "Upload not found."


class UploadNotReceived(Conflict):
    default_code = "UPLOAD_NOT_RECEIVED"
    default_message = "The file has not been uploaded yet."


class UploadMismatch(ValidationFailed):
    default_code = "UPLOAD_MISMATCH"
    default_message = "The uploaded file does not match the declared size or type. Upload again."


class UploadNotConfirmed(Conflict):
    default_code = "UPLOAD_NOT_CONFIRMED"
    default_message = "Confirm the upload before attaching it."


class UploadPurposeMismatch(ValidationFailed):
    default_code = "UPLOAD_PURPOSE_MISMATCH"
    default_message = "This upload was made for a different purpose."


class UploadUrlInvalid(Forbidden):
    # A relay URL that was changed, has expired, or was never issued.
    default_code = "UPLOAD_URL_INVALID"
    default_message = "This upload link is invalid or has expired. Start the upload again."


class UploadRelayNotFound(NotFound):
    # The relay exists only with STORAGE_PROVIDER=cloudinary.
    default_code = "NOT_FOUND"
    default_message = "Not found."
