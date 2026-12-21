// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'courier_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class CourierLocalizationsEn extends CourierLocalizations {
  CourierLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get offerTitle => 'New delivery offer';

  @override
  String offerSecondsLeft(int seconds) {
    return '$seconds s';
  }

  @override
  String offerSecondsLeftLabel(int seconds) {
    return '$seconds seconds left to answer';
  }

  @override
  String get offerYouEarn => 'You earn';

  @override
  String get offerToPickup => 'To pickup';

  @override
  String get offerDeliveryDistance => 'Delivery';

  @override
  String offerItems(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count items',
      one: '1 item',
    );
    return '$_temp0';
  }

  @override
  String get offerAccept => 'Accept';

  @override
  String get offerDecline => 'Decline';

  @override
  String get offerExpired => 'This offer has expired.';

  @override
  String get offerTaken => 'Another courier took this order.';

  @override
  String get offerBusy => 'Finish your current delivery before taking another.';

  @override
  String get offerNotAvailable => 'Go online to accept offers.';

  @override
  String get offerDeclineTitle => 'Why are you declining?';

  @override
  String get declineReasonTooFar => 'Too far';

  @override
  String get declineReasonLowEarning => 'Earning too low';

  @override
  String get declineReasonBreak => 'Taking a break';

  @override
  String get declineReasonOther => 'Another reason';

  @override
  String offerNotificationBody(String code) {
    return 'Order $code: open the app to answer before it expires.';
  }

  @override
  String get offerChannelName => 'Delivery offers';

  @override
  String get offerChannelDescription =>
      'Rings when a delivery is offered to you.';

  @override
  String distanceKm(String km) {
    return '$km km';
  }

  @override
  String get pickupLabel => 'Pickup';

  @override
  String get dropOffLabel => 'Drop-off';

  @override
  String deliveryTitle(String code) {
    return 'Delivery $code';
  }

  @override
  String get deliveryNone => 'No active delivery';

  @override
  String get deliveryNoneBody => 'Accepted offers appear here.';

  @override
  String get stepArrivedAtMerchant => 'Arrived at merchant';

  @override
  String get stepPickedUp => 'Picked up';

  @override
  String get stepArrivedAtCustomer => 'Arrived at customer';

  @override
  String get stepEnterCode => 'Enter delivery code';

  @override
  String get stepDone => 'Done';

  @override
  String get prepAccepted =>
      'The merchant accepted the order and will start preparing it soon.';

  @override
  String prepPreparing(int minutes) {
    return 'Being prepared: usually about $minutes min.';
  }

  @override
  String get prepReady => 'Ready for pickup.';

  @override
  String get pickupLockedHint =>
      'You can confirm pickup once the merchant marks the order ready.';

  @override
  String get orderNotReady => 'The order isn\'t ready yet.';

  @override
  String get navigate => 'Navigate';

  @override
  String get navigateFailed => 'No map app could open this place.';

  @override
  String landmarkLine(String text) {
    return 'Landmark: $text';
  }

  @override
  String instructionsLine(String text) {
    return 'Instructions: $text';
  }

  @override
  String phoneLine(String phone) {
    return 'Phone: $phone';
  }

  @override
  String get itemsTitle => 'Items';

  @override
  String itemLine(int quantity, String name) {
    return '$quantity × $name';
  }

  @override
  String get earningLabel => 'Earning';

  @override
  String get codeLabel => 'Customer\'s 4-digit code';

  @override
  String get codeHint => 'The customer sees it in their app.';

  @override
  String get codeConfirm => 'Confirm delivery';

  @override
  String codeWrong(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count tries left.',
      one: '1 try left.',
    );
    return 'Wrong code. $_temp0';
  }

  @override
  String get codeLocked =>
      'Too many wrong codes. Contact support to finish this delivery.';

  @override
  String get deliveredTitle => 'Delivered';

  @override
  String deliveredBody(String amount) {
    return 'Well done. You earned $amount.';
  }

  @override
  String get deliveryEnded => 'This delivery is no longer assigned to you.';

  @override
  String get backToHome => 'Back to home';

  @override
  String get issueOpen => 'Report a problem';

  @override
  String get issueTitle => 'What went wrong?';

  @override
  String get issueCustomerUnreachable => 'Customer can\'t be reached';

  @override
  String get issueWrongLocation => 'Wrong drop-off location';

  @override
  String get issueMerchantNotReady => 'Merchant isn\'t ready';

  @override
  String get issueOrderUnavailable => 'Order not available';

  @override
  String get issueOther => 'Something else';

  @override
  String get issueChooseType => 'Choose what happened.';

  @override
  String get issueNoteLabel => 'Details (optional)';

  @override
  String get issueNoteLabelRequired => 'Details';

  @override
  String get issueNoteRequired => 'Describe the problem.';

  @override
  String get issueAddPhoto => 'Add a photo (optional)';

  @override
  String get issueTakePhoto => 'Take a photo';

  @override
  String get issueChoosePhoto => 'Choose from gallery';

  @override
  String get issueRemovePhoto => 'Remove photo';

  @override
  String get issuePhotoUploading => 'Uploading photo…';

  @override
  String get issuePhotoFailed => 'The photo could not be uploaded.';

  @override
  String get issuePhotoTooLarge => 'This photo is too large. Try another one.';

  @override
  String get issuePhotoUnreadable =>
      'This photo can\'t be read. Try another one.';

  @override
  String get issueSend => 'Send report';

  @override
  String get issueSent => 'Report sent. Support will look at it shortly.';

  @override
  String get earningsTitle => 'Earnings';

  @override
  String get earningsToday => 'Today';

  @override
  String get earningsWeek => 'This week';

  @override
  String get earningsMonth => 'This month';

  @override
  String earningsDeliveryCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count deliveries',
      one: '1 delivery',
      zero: 'No deliveries',
    );
    return '$_temp0';
  }

  @override
  String earningsPending(String amount) {
    return 'Not yet paid out: $amount';
  }

  @override
  String get earningsTabDeliveries => 'Deliveries';

  @override
  String get earningsTabPayouts => 'Payouts';

  @override
  String get deliveriesEmpty => 'No deliveries yet';

  @override
  String get payoutsEmpty => 'No payouts yet';

  @override
  String get loadMoreFailed => 'Couldn\'t load more.';

  @override
  String payoutPeriod(String start, String end) {
    return '$start – $end';
  }

  @override
  String get payoutRequested => 'Requested';

  @override
  String get payoutPaid => 'Paid';

  @override
  String get payoutCancelled => 'Cancelled';

  @override
  String payoutViaBank(String reference) {
    return 'Bank transfer · $reference';
  }

  @override
  String payoutViaTelebirr(String reference) {
    return 'Telebirr · $reference';
  }

  @override
  String homeActiveDelivery(String code) {
    return 'Delivery $code in progress';
  }

  @override
  String get homeOpenDelivery => 'Open';

  @override
  String get homeSeeEarnings => 'See earnings';

  @override
  String get payoutAccountTitle => 'Payout account';

  @override
  String get payoutAccountIntro =>
      'We send your earnings here. The name must match the bank account or Telebirr wallet.';

  @override
  String get payoutMethodBank => 'Bank account';

  @override
  String get payoutMethodTelebirr => 'Telebirr';

  @override
  String get payoutHolderName => 'Account holder\'s name';

  @override
  String get payoutHolderNameInvalid => 'Enter the name on the account.';

  @override
  String get payoutBankName => 'Bank';

  @override
  String get payoutBankNameHint => 'e.g. Commercial Bank of Ethiopia';

  @override
  String get payoutBankNameInvalid => 'Enter the bank\'s name.';

  @override
  String get payoutAccountNumber => 'Account number';

  @override
  String get payoutAccountNumberInvalid => 'Use 6 to 30 digits.';

  @override
  String get payoutTelebirrPhone => 'Telebirr phone number';

  @override
  String get payoutTelebirrPhoneInvalid =>
      'Enter an Ethiopian mobile number, e.g. 0911234567.';

  @override
  String get payoutAccountSaved => 'Payout account saved.';

  @override
  String get payoutAccountMissing => 'Not added yet. You need it to submit.';

  @override
  String get payoutAccountAdd => 'Add';

  @override
  String get payoutAccountChange => 'Change';
}
