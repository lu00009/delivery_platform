import '../l10n/gen/core_localizations.dart';
import 'app_failure.dart';

/// The localized, user-facing text for a failure. This is the only text the UI
/// shows for an error: never `toString()` or the server's English `message`.
extension AppFailureMessage on AppFailure {
  String message(CoreLocalizations l) {
    return switch (this) {
      NoConnectionFailure() => l.errorNoConnection,
      TimeoutFailure() => l.errorTimeout,
      SessionExpiredFailure() => l.errorSessionExpired,
      CancelledFailure() => '',
      GoogleSignInFailure() => l.errorGoogleSignInFailed,
      UnknownFailure() => l.errorUnknown,
      final ServerFailure f => _server(f, l),
    };
  }

  /// "Reference: `request id`" for support, or null.
  String? reference(CoreLocalizations l) => switch (this) {
    ServerFailure(requestId: final String id) => l.errorReference(id),
    _ => null,
  };
}

String _server(ServerFailure f, CoreLocalizations l) {
  if (f.isAppOutdated) {
    return l.errorAppOutdated;
  }
  switch (f.code) {
    case 'INVALID_COURIER_STATUS':
    case 'COURIER_NOT_AVAILABLE':
      return l.errorCourierStatus;
    case 'ACTIVE_DELIVERY_IN_PROGRESS':
      return l.errorActiveDelivery;
    case 'COURIER_DOCUMENTS_REQUIRED':
      return l.errorCourierDocumentsRequired;
    case 'COURIER_INCOMPLETE':
      return l.errorCourierIncomplete;
    case 'PLATE_NUMBER_NOT_ALLOWED':
      return l.errorPlateNotAllowed;
    case 'COURIER_ALREADY_EXISTS':
      return l.errorCourierExists;
    case 'UPLOAD_NOT_RECEIVED':
    case 'UPLOAD_MISMATCH':
    case 'UPLOAD_NOT_FOUND':
    case 'UPLOAD_PURPOSE_MISMATCH':
    case 'UPLOAD_NOT_CONFIRMED':
    case 'DOCUMENT_ALREADY_ATTACHED':
    case 'FILE_TOO_LARGE':
    case 'UNSUPPORTED_FILE_TYPE':
      return l.errorUploadFailed;
    case 'INVALID_PHONE':
      return l.errorInvalidPhone;
    case 'OTP_INVALID':
      final left = f.attemptsRemaining;
      return left == null ? l.errorOtpInvalid : l.errorOtpInvalidAttempts(left);
    case 'OTP_EXPIRED':
      return l.errorOtpExpired;
    case 'OTP_ATTEMPTS_EXCEEDED':
      return l.errorOtpAttemptsExceeded;
    case 'RATE_LIMITED':
      final wait = f.retryAfterSeconds;
      return wait == null
          ? l.errorRateLimitedGeneric
          : l.errorRateLimited(wait);
    case 'PHONE_REQUIRED':
      return l.errorPhoneRequired;
    case 'PHONE_IN_USE':
      return l.errorPhoneInUse;
    case 'PHONE_ALREADY_VERIFIED':
      return l.errorPhoneAlreadyVerified;
    case 'GOOGLE_TOKEN_INVALID':
      return l.errorGoogleSignInFailed;
    case 'GOOGLE_ACCOUNT_IN_USE':
      return l.errorGoogleAccountInUse;
    case 'ACCOUNT_SUSPENDED':
      return l.errorAccountSuspended;
    case 'OUT_OF_STOCK':
      return l.errorOutOfStock;
    case 'PRODUCT_UNAVAILABLE':
      return l.errorProductUnavailable;
    case 'CART_MERCHANT_LIMIT_REACHED':
      return l.errorCartMerchantLimit;
    case 'OPTION_INVALID':
    case 'OPTION_SELECTION_INVALID':
      return l.errorOptionInvalid;
    case 'QUANTITY_LIMIT_EXCEEDED':
      return l.errorQuantityLimit;
    case 'CART_EMPTY':
      return l.errorCartEmpty;
    case 'CART_HAS_PROBLEMS':
      return l.errorCartHasProblems;
    case 'MERCHANT_CLOSED':
      return l.errorMerchantClosed;
    case 'ADDRESS_NOT_SERVED':
      return l.errorAddressNotServed;
    case 'DELIVERY_TOO_FAR':
      return l.errorDeliveryTooFar;
    case 'BELOW_MIN_ORDER':
      return l.errorBelowMinOrder;
    case 'PROMO_CODE_INVALID':
      return l.errorPromoInvalid;
    case 'PROMO_MIN_SUBTOTAL_NOT_MET':
      return l.errorPromoMinSubtotal;
    case 'PROMO_USAGE_LIMIT_REACHED':
    case 'PROMO_PER_USER_LIMIT_REACHED':
      return l.errorPromoUsedUp;
    case 'QUOTE_EXPIRED':
    case 'QUOTE_CHANGED':
      return l.errorPricesUpdated;
    case 'PAYMENT_PROVIDER_ERROR':
      return l.errorPaymentProvider;
    case 'ORDERS_NOT_PAYABLE':
      return l.errorOrdersNotPayable;
    case 'PAYMENT_ALREADY_CLOSED':
      return l.errorPaymentClosed;
    case 'PAYMENT_STILL_PENDING':
      return l.errorPaymentStillPending;
    case 'ADDRESS_LIMIT_REACHED':
      return l.errorAddressLimit;
    case 'INVALID_TRANSITION':
      return l.errorOrderMovedOn;
    case 'ORDER_NOT_FOUND':
      return l.errorOrderNotFound;
    case 'ORDER_NOT_DELIVERED':
      return l.errorOrderNotDelivered;
    case 'REVIEW_ALREADY_EXISTS':
      return l.errorReviewExists;
    case 'REVIEW_WINDOW_CLOSED':
      return l.errorReviewWindowClosed;
    case 'NO_COURIER_TO_REVIEW':
      return l.errorNoCourierToReview;
    case 'PARCELS_DISABLED':
      return l.errorParcelsDisabled;
    case 'PICKUP_NOT_SERVED':
      return l.errorPickupNotServed;
    case 'DROPOFF_NOT_SERVED':
      return l.errorDropoffNotServed;
    case 'PARCEL_TOO_FAR':
      return l.errorParcelTooFar;
    case 'RECIPIENT_IS_SENDER':
      return l.errorRecipientIsSender;
    case 'DECLARED_VALUE_TOO_HIGH':
      return l.errorDeclaredValueTooHigh;
    case 'PROHIBITED_ITEMS_NOT_CONFIRMED':
      return l.errorProhibitedNotConfirmed;
    case 'PARCEL_NOT_CANCELLABLE':
      return l.errorParcelNotCancellable;
    case 'PARCEL_NOT_FOUND':
      return l.errorParcelNotFound;
    case 'PAYOUT_ACCOUNT_NOT_FOUND':
      return l.errorPayoutAccountMissing;
    case 'PAYOUT_ACCOUNT_UNVERIFIED':
      return l.errorPayoutAccountUnverified;
    case 'WITHDRAWALS_PAUSED':
      return l.errorWithdrawalsPaused;
    case 'PAYEE_NOT_ACTIVE':
      return l.payoutBlockedNotActive;
    case 'WITHDRAWAL_BELOW_MINIMUM':
      return l.errorWithdrawalBelowMinimum;
    case 'WITHDRAWAL_LIMIT_REACHED':
      return l.errorWithdrawalLimit;
    case 'AVAILABLE_BALANCE_TOO_LOW':
      return l.errorAvailableBalanceTooLow;
    case 'INVALID_REFRESH_TOKEN':
    case 'REFRESH_TOKEN_EXPIRED':
    case 'REFRESH_TOKEN_REUSED':
      return l.errorSessionExpired;
  }
  return switch (f.statusCode) {
    401 => l.errorSessionExpired,
    403 => l.errorForbidden,
    404 => l.errorNotFound,
    409 => l.errorConflict,
    422 || 400 => l.errorValidation,
    429 => l.errorRateLimitedGeneric,
    502 || 503 || 504 => l.errorServerUnavailable,
    _ => l.errorUnknown,
  };
}
