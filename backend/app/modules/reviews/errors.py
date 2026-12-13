from app.core.errors import Conflict


class OrderNotDelivered(Conflict):
    # details: status
    default_code = "ORDER_NOT_DELIVERED"
    default_message = "Only a delivered order can be reviewed."


class ReviewWindowClosed(Conflict):
    # details: delivered_at, window_days
    default_code = "REVIEW_WINDOW_CLOSED"
    default_message = "Orders can be reviewed only within 7 days of delivery."


class ReviewAlreadyExists(Conflict):
    # details: order_id, target
    default_code = "REVIEW_ALREADY_EXISTS"
    default_message = "This order already has a review for that target."


class NoCourierToReview(Conflict):
    default_code = "NO_COURIER_TO_REVIEW"
    default_message = "This order had no courier."
