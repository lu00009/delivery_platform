from app.core.errors import Conflict, NotFound


class CustomerNotFound(NotFound):
    default_code = "CUSTOMER_NOT_FOUND"
    default_message = "Customer not found."


class InvalidCustomerStatus(Conflict):
    default_code = "INVALID_CUSTOMER_STATUS"
    default_message = "This action is not allowed in the customer's current status."
