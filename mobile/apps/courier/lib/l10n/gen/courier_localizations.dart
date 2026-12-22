import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart' as intl;

import 'courier_localizations_am.dart';
import 'courier_localizations_en.dart';
import 'courier_localizations_om.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of CourierLocalizations
/// returned by `CourierLocalizations.of(context)`.
///
/// Applications need to include `CourierLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'gen/courier_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: CourierLocalizations.localizationsDelegates,
///   supportedLocales: CourierLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the CourierLocalizations.supportedLocales
/// property.
abstract class CourierLocalizations {
  CourierLocalizations(String locale)
    : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static CourierLocalizations of(BuildContext context) {
    return Localizations.of<CourierLocalizations>(
      context,
      CourierLocalizations,
    )!;
  }

  static const LocalizationsDelegate<CourierLocalizations> delegate =
      _CourierLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegate, GlobalCupertinoLocalizations.delegate,
  /// and GlobalWidgetsLocalizations.delegate.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates =
      <LocalizationsDelegate<dynamic>>[
        delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
      ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('am'),
    Locale('en'),
    Locale('om'),
  ];

  /// No description provided for @offerTitle.
  ///
  /// In en, this message translates to:
  /// **'New delivery offer'**
  String get offerTitle;

  /// Countdown on the offer card.
  ///
  /// In en, this message translates to:
  /// **'{seconds} s'**
  String offerSecondsLeft(int seconds);

  /// Screen reader text for the countdown.
  ///
  /// In en, this message translates to:
  /// **'{seconds} seconds left to answer'**
  String offerSecondsLeftLabel(int seconds);

  /// No description provided for @offerYouEarn.
  ///
  /// In en, this message translates to:
  /// **'You earn'**
  String get offerYouEarn;

  /// No description provided for @offerToPickup.
  ///
  /// In en, this message translates to:
  /// **'To pickup'**
  String get offerToPickup;

  /// No description provided for @offerDeliveryDistance.
  ///
  /// In en, this message translates to:
  /// **'Delivery'**
  String get offerDeliveryDistance;

  /// No description provided for @offerItems.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 item} other{{count} items}}'**
  String offerItems(int count);

  /// No description provided for @offerAccept.
  ///
  /// In en, this message translates to:
  /// **'Accept'**
  String get offerAccept;

  /// No description provided for @offerDecline.
  ///
  /// In en, this message translates to:
  /// **'Decline'**
  String get offerDecline;

  /// No description provided for @offerExpired.
  ///
  /// In en, this message translates to:
  /// **'This offer has expired.'**
  String get offerExpired;

  /// No description provided for @offerTaken.
  ///
  /// In en, this message translates to:
  /// **'Another courier took this order.'**
  String get offerTaken;

  /// No description provided for @offerBusy.
  ///
  /// In en, this message translates to:
  /// **'Finish your current delivery before taking another.'**
  String get offerBusy;

  /// No description provided for @offerNotAvailable.
  ///
  /// In en, this message translates to:
  /// **'Go online to accept offers.'**
  String get offerNotAvailable;

  /// No description provided for @offerDeclineTitle.
  ///
  /// In en, this message translates to:
  /// **'Why are you declining?'**
  String get offerDeclineTitle;

  /// No description provided for @declineReasonTooFar.
  ///
  /// In en, this message translates to:
  /// **'Too far'**
  String get declineReasonTooFar;

  /// No description provided for @declineReasonLowEarning.
  ///
  /// In en, this message translates to:
  /// **'Earning too low'**
  String get declineReasonLowEarning;

  /// No description provided for @declineReasonBreak.
  ///
  /// In en, this message translates to:
  /// **'Taking a break'**
  String get declineReasonBreak;

  /// No description provided for @declineReasonOther.
  ///
  /// In en, this message translates to:
  /// **'Another reason'**
  String get declineReasonOther;

  /// No description provided for @offerNotificationBody.
  ///
  /// In en, this message translates to:
  /// **'Order {code}: open the app to answer before it expires.'**
  String offerNotificationBody(String code);

  /// No description provided for @offerChannelName.
  ///
  /// In en, this message translates to:
  /// **'Delivery offers'**
  String get offerChannelName;

  /// No description provided for @offerChannelDescription.
  ///
  /// In en, this message translates to:
  /// **'Rings when a delivery is offered to you.'**
  String get offerChannelDescription;

  /// A distance, already formatted with one decimal.
  ///
  /// In en, this message translates to:
  /// **'{km} km'**
  String distanceKm(String km);

  /// No description provided for @pickupLabel.
  ///
  /// In en, this message translates to:
  /// **'Pickup'**
  String get pickupLabel;

  /// No description provided for @dropOffLabel.
  ///
  /// In en, this message translates to:
  /// **'Drop-off'**
  String get dropOffLabel;

  /// No description provided for @deliveryTitle.
  ///
  /// In en, this message translates to:
  /// **'Delivery {code}'**
  String deliveryTitle(String code);

  /// No description provided for @deliveryNone.
  ///
  /// In en, this message translates to:
  /// **'No active delivery'**
  String get deliveryNone;

  /// No description provided for @deliveryNoneBody.
  ///
  /// In en, this message translates to:
  /// **'Accepted offers appear here.'**
  String get deliveryNoneBody;

  /// No description provided for @stepArrivedAtMerchant.
  ///
  /// In en, this message translates to:
  /// **'Arrived at merchant'**
  String get stepArrivedAtMerchant;

  /// No description provided for @stepPickedUp.
  ///
  /// In en, this message translates to:
  /// **'Picked up'**
  String get stepPickedUp;

  /// No description provided for @stepArrivedAtCustomer.
  ///
  /// In en, this message translates to:
  /// **'Arrived at customer'**
  String get stepArrivedAtCustomer;

  /// No description provided for @stepEnterCode.
  ///
  /// In en, this message translates to:
  /// **'Enter delivery code'**
  String get stepEnterCode;

  /// No description provided for @stepDone.
  ///
  /// In en, this message translates to:
  /// **'Done'**
  String get stepDone;

  /// No description provided for @prepAccepted.
  ///
  /// In en, this message translates to:
  /// **'The merchant accepted the order and will start preparing it soon.'**
  String get prepAccepted;

  /// No description provided for @prepPreparing.
  ///
  /// In en, this message translates to:
  /// **'Being prepared: usually about {minutes} min.'**
  String prepPreparing(int minutes);

  /// No description provided for @prepReady.
  ///
  /// In en, this message translates to:
  /// **'Ready for pickup.'**
  String get prepReady;

  /// No description provided for @pickupLockedHint.
  ///
  /// In en, this message translates to:
  /// **'You can confirm pickup once the merchant marks the order ready.'**
  String get pickupLockedHint;

  /// No description provided for @orderNotReady.
  ///
  /// In en, this message translates to:
  /// **'The order isn\'t ready yet.'**
  String get orderNotReady;

  /// No description provided for @navigate.
  ///
  /// In en, this message translates to:
  /// **'Navigate'**
  String get navigate;

  /// No description provided for @navigateFailed.
  ///
  /// In en, this message translates to:
  /// **'No map app could open this place.'**
  String get navigateFailed;

  /// No description provided for @landmarkLine.
  ///
  /// In en, this message translates to:
  /// **'Landmark: {text}'**
  String landmarkLine(String text);

  /// No description provided for @instructionsLine.
  ///
  /// In en, this message translates to:
  /// **'Instructions: {text}'**
  String instructionsLine(String text);

  /// No description provided for @phoneLine.
  ///
  /// In en, this message translates to:
  /// **'Phone: {phone}'**
  String phoneLine(String phone);

  /// No description provided for @itemsTitle.
  ///
  /// In en, this message translates to:
  /// **'Items'**
  String get itemsTitle;

  /// No description provided for @itemLine.
  ///
  /// In en, this message translates to:
  /// **'{quantity} × {name}'**
  String itemLine(int quantity, String name);

  /// No description provided for @earningLabel.
  ///
  /// In en, this message translates to:
  /// **'Earning'**
  String get earningLabel;

  /// No description provided for @codeLabel.
  ///
  /// In en, this message translates to:
  /// **'Customer\'s 4-digit code'**
  String get codeLabel;

  /// No description provided for @codeHint.
  ///
  /// In en, this message translates to:
  /// **'The customer sees it in their app.'**
  String get codeHint;

  /// No description provided for @codeConfirm.
  ///
  /// In en, this message translates to:
  /// **'Confirm delivery'**
  String get codeConfirm;

  /// No description provided for @codeWrong.
  ///
  /// In en, this message translates to:
  /// **'Wrong code. {count, plural, =1{1 try left.} other{{count} tries left.}}'**
  String codeWrong(int count);

  /// No description provided for @codeLocked.
  ///
  /// In en, this message translates to:
  /// **'Too many wrong codes. Contact support to finish this delivery.'**
  String get codeLocked;

  /// No description provided for @deliveredTitle.
  ///
  /// In en, this message translates to:
  /// **'Delivered'**
  String get deliveredTitle;

  /// No description provided for @deliveredBody.
  ///
  /// In en, this message translates to:
  /// **'Well done. You earned {amount}.'**
  String deliveredBody(String amount);

  /// No description provided for @deliveryEnded.
  ///
  /// In en, this message translates to:
  /// **'This delivery is no longer assigned to you.'**
  String get deliveryEnded;

  /// No description provided for @backToHome.
  ///
  /// In en, this message translates to:
  /// **'Back to home'**
  String get backToHome;

  /// No description provided for @issueOpen.
  ///
  /// In en, this message translates to:
  /// **'Report a problem'**
  String get issueOpen;

  /// No description provided for @issueTitle.
  ///
  /// In en, this message translates to:
  /// **'What went wrong?'**
  String get issueTitle;

  /// No description provided for @issueCustomerUnreachable.
  ///
  /// In en, this message translates to:
  /// **'Customer can\'t be reached'**
  String get issueCustomerUnreachable;

  /// No description provided for @issueWrongLocation.
  ///
  /// In en, this message translates to:
  /// **'Wrong drop-off location'**
  String get issueWrongLocation;

  /// No description provided for @issueMerchantNotReady.
  ///
  /// In en, this message translates to:
  /// **'Merchant isn\'t ready'**
  String get issueMerchantNotReady;

  /// No description provided for @issueOrderUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Order not available'**
  String get issueOrderUnavailable;

  /// No description provided for @issueOther.
  ///
  /// In en, this message translates to:
  /// **'Something else'**
  String get issueOther;

  /// No description provided for @issueChooseType.
  ///
  /// In en, this message translates to:
  /// **'Choose what happened.'**
  String get issueChooseType;

  /// No description provided for @issueNoteLabel.
  ///
  /// In en, this message translates to:
  /// **'Details (optional)'**
  String get issueNoteLabel;

  /// No description provided for @issueNoteLabelRequired.
  ///
  /// In en, this message translates to:
  /// **'Details'**
  String get issueNoteLabelRequired;

  /// No description provided for @issueNoteRequired.
  ///
  /// In en, this message translates to:
  /// **'Describe the problem.'**
  String get issueNoteRequired;

  /// No description provided for @issueAddPhoto.
  ///
  /// In en, this message translates to:
  /// **'Add a photo (optional)'**
  String get issueAddPhoto;

  /// No description provided for @issueTakePhoto.
  ///
  /// In en, this message translates to:
  /// **'Take a photo'**
  String get issueTakePhoto;

  /// No description provided for @issueChoosePhoto.
  ///
  /// In en, this message translates to:
  /// **'Choose from gallery'**
  String get issueChoosePhoto;

  /// No description provided for @issueRemovePhoto.
  ///
  /// In en, this message translates to:
  /// **'Remove photo'**
  String get issueRemovePhoto;

  /// No description provided for @issuePhotoUploading.
  ///
  /// In en, this message translates to:
  /// **'Uploading photo…'**
  String get issuePhotoUploading;

  /// No description provided for @issuePhotoFailed.
  ///
  /// In en, this message translates to:
  /// **'The photo could not be uploaded.'**
  String get issuePhotoFailed;

  /// No description provided for @issuePhotoTooLarge.
  ///
  /// In en, this message translates to:
  /// **'This photo is too large. Try another one.'**
  String get issuePhotoTooLarge;

  /// No description provided for @issuePhotoUnreadable.
  ///
  /// In en, this message translates to:
  /// **'This photo can\'t be read. Try another one.'**
  String get issuePhotoUnreadable;

  /// No description provided for @issueSend.
  ///
  /// In en, this message translates to:
  /// **'Send report'**
  String get issueSend;

  /// No description provided for @issueSent.
  ///
  /// In en, this message translates to:
  /// **'Report sent. Support will look at it shortly.'**
  String get issueSent;

  /// No description provided for @earningsTitle.
  ///
  /// In en, this message translates to:
  /// **'Earnings'**
  String get earningsTitle;

  /// No description provided for @earningsToday.
  ///
  /// In en, this message translates to:
  /// **'Today'**
  String get earningsToday;

  /// No description provided for @earningsWeek.
  ///
  /// In en, this message translates to:
  /// **'This week'**
  String get earningsWeek;

  /// No description provided for @earningsMonth.
  ///
  /// In en, this message translates to:
  /// **'This month'**
  String get earningsMonth;

  /// No description provided for @earningsDeliveryCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{No deliveries} =1{1 delivery} other{{count} deliveries}}'**
  String earningsDeliveryCount(int count);

  /// No description provided for @earningsPending.
  ///
  /// In en, this message translates to:
  /// **'Not yet paid out: {amount}'**
  String earningsPending(String amount);

  /// No description provided for @earningsTabDeliveries.
  ///
  /// In en, this message translates to:
  /// **'Deliveries'**
  String get earningsTabDeliveries;

  /// No description provided for @earningsTabPayouts.
  ///
  /// In en, this message translates to:
  /// **'Payouts'**
  String get earningsTabPayouts;

  /// No description provided for @deliveriesEmpty.
  ///
  /// In en, this message translates to:
  /// **'No deliveries yet'**
  String get deliveriesEmpty;

  /// No description provided for @payoutsEmpty.
  ///
  /// In en, this message translates to:
  /// **'No payouts yet'**
  String get payoutsEmpty;

  /// No description provided for @loadMoreFailed.
  ///
  /// In en, this message translates to:
  /// **'Couldn\'t load more.'**
  String get loadMoreFailed;

  /// No description provided for @payoutPeriod.
  ///
  /// In en, this message translates to:
  /// **'{start} – {end}'**
  String payoutPeriod(String start, String end);

  /// No description provided for @payoutRequested.
  ///
  /// In en, this message translates to:
  /// **'Requested'**
  String get payoutRequested;

  /// No description provided for @payoutPaid.
  ///
  /// In en, this message translates to:
  /// **'Paid'**
  String get payoutPaid;

  /// No description provided for @payoutCancelled.
  ///
  /// In en, this message translates to:
  /// **'Cancelled'**
  String get payoutCancelled;

  /// No description provided for @payoutViaBank.
  ///
  /// In en, this message translates to:
  /// **'Bank transfer · {reference}'**
  String payoutViaBank(String reference);

  /// No description provided for @payoutViaTelebirr.
  ///
  /// In en, this message translates to:
  /// **'Telebirr · {reference}'**
  String payoutViaTelebirr(String reference);

  /// No description provided for @homeActiveDelivery.
  ///
  /// In en, this message translates to:
  /// **'Delivery {code} in progress'**
  String homeActiveDelivery(String code);

  /// No description provided for @homeOpenDelivery.
  ///
  /// In en, this message translates to:
  /// **'Open'**
  String get homeOpenDelivery;

  /// No description provided for @homeSeeEarnings.
  ///
  /// In en, this message translates to:
  /// **'See earnings'**
  String get homeSeeEarnings;

  /// No description provided for @payoutAccountTitle.
  ///
  /// In en, this message translates to:
  /// **'Payout account'**
  String get payoutAccountTitle;

  /// No description provided for @payoutAccountIntro.
  ///
  /// In en, this message translates to:
  /// **'We send your earnings here. The name must match the bank account or Telebirr wallet.'**
  String get payoutAccountIntro;

  /// No description provided for @payoutMethodBank.
  ///
  /// In en, this message translates to:
  /// **'Bank account'**
  String get payoutMethodBank;

  /// No description provided for @payoutMethodTelebirr.
  ///
  /// In en, this message translates to:
  /// **'Telebirr'**
  String get payoutMethodTelebirr;

  /// No description provided for @payoutHolderName.
  ///
  /// In en, this message translates to:
  /// **'Account holder\'s name'**
  String get payoutHolderName;

  /// No description provided for @payoutHolderNameInvalid.
  ///
  /// In en, this message translates to:
  /// **'Enter the name on the account.'**
  String get payoutHolderNameInvalid;

  /// No description provided for @payoutBankName.
  ///
  /// In en, this message translates to:
  /// **'Bank'**
  String get payoutBankName;

  /// No description provided for @payoutBankNameHint.
  ///
  /// In en, this message translates to:
  /// **'e.g. Commercial Bank of Ethiopia'**
  String get payoutBankNameHint;

  /// No description provided for @payoutBankNameInvalid.
  ///
  /// In en, this message translates to:
  /// **'Enter the bank\'s name.'**
  String get payoutBankNameInvalid;

  /// No description provided for @payoutAccountNumber.
  ///
  /// In en, this message translates to:
  /// **'Account number'**
  String get payoutAccountNumber;

  /// No description provided for @payoutAccountNumberInvalid.
  ///
  /// In en, this message translates to:
  /// **'Use 6 to 30 digits.'**
  String get payoutAccountNumberInvalid;

  /// No description provided for @payoutTelebirrPhone.
  ///
  /// In en, this message translates to:
  /// **'Telebirr phone number'**
  String get payoutTelebirrPhone;

  /// No description provided for @payoutTelebirrPhoneInvalid.
  ///
  /// In en, this message translates to:
  /// **'Enter an Ethiopian mobile number, e.g. 0911234567.'**
  String get payoutTelebirrPhoneInvalid;

  /// No description provided for @payoutAccountSaved.
  ///
  /// In en, this message translates to:
  /// **'Payout account saved.'**
  String get payoutAccountSaved;

  /// No description provided for @payoutAccountMissing.
  ///
  /// In en, this message translates to:
  /// **'Not added yet. You need it to submit.'**
  String get payoutAccountMissing;

  /// No description provided for @payoutAccountAdd.
  ///
  /// In en, this message translates to:
  /// **'Add'**
  String get payoutAccountAdd;

  /// No description provided for @payoutAccountChange.
  ///
  /// In en, this message translates to:
  /// **'Change'**
  String get payoutAccountChange;

  /// No description provided for @parcelLabel.
  ///
  /// In en, this message translates to:
  /// **'Package'**
  String get parcelLabel;

  /// No description provided for @parcelTitle.
  ///
  /// In en, this message translates to:
  /// **'Package {code}'**
  String parcelTitle(String code);

  /// No description provided for @parcelNone.
  ///
  /// In en, this message translates to:
  /// **'No active package'**
  String get parcelNone;

  /// No description provided for @parcelCodeLabel.
  ///
  /// In en, this message translates to:
  /// **'Code'**
  String get parcelCodeLabel;

  /// No description provided for @parcelAreaUnknown.
  ///
  /// In en, this message translates to:
  /// **'Outside a named area'**
  String get parcelAreaUnknown;

  /// No description provided for @parcelOfferAddressesLater.
  ///
  /// In en, this message translates to:
  /// **'You see the full addresses and phone numbers after you accept.'**
  String get parcelOfferAddressesLater;

  /// No description provided for @homeActiveParcel.
  ///
  /// In en, this message translates to:
  /// **'You are carrying package {code}.'**
  String homeActiveParcel(String code);

  /// No description provided for @parcelBackToSender.
  ///
  /// In en, this message translates to:
  /// **'Back to the sender'**
  String get parcelBackToSender;

  /// No description provided for @parcelSenderLine.
  ///
  /// In en, this message translates to:
  /// **'Sender: {name}'**
  String parcelSenderLine(String name);

  /// No description provided for @parcelRecipientLine.
  ///
  /// In en, this message translates to:
  /// **'Recipient: {name}'**
  String parcelRecipientLine(String name);

  /// No description provided for @parcelContactLine.
  ///
  /// In en, this message translates to:
  /// **'Hand it to: {name}, {phone}'**
  String parcelContactLine(String name, String phone);

  /// No description provided for @parcelStepGoToPickup.
  ///
  /// In en, this message translates to:
  /// **'Go to pickup'**
  String get parcelStepGoToPickup;

  /// No description provided for @parcelStepCheckItem.
  ///
  /// In en, this message translates to:
  /// **'Check the item'**
  String get parcelStepCheckItem;

  /// No description provided for @parcelStepPickupCode.
  ///
  /// In en, this message translates to:
  /// **'Pickup code'**
  String get parcelStepPickupCode;

  /// No description provided for @parcelStepGoToDropoff.
  ///
  /// In en, this message translates to:
  /// **'Go to drop-off'**
  String get parcelStepGoToDropoff;

  /// No description provided for @parcelStepDeliveryCode.
  ///
  /// In en, this message translates to:
  /// **'Delivery code'**
  String get parcelStepDeliveryCode;

  /// No description provided for @parcelArrivedAtPickup.
  ///
  /// In en, this message translates to:
  /// **'Arrived at pickup'**
  String get parcelArrivedAtPickup;

  /// No description provided for @parcelArrivedAtDropoff.
  ///
  /// In en, this message translates to:
  /// **'Arrived at drop-off'**
  String get parcelArrivedAtDropoff;

  /// No description provided for @parcelWaiting.
  ///
  /// In en, this message translates to:
  /// **'Waiting {time}'**
  String parcelWaiting(String time);

  /// No description provided for @parcelWaitFreeLeft.
  ///
  /// In en, this message translates to:
  /// **'Free wait left: {time}'**
  String parcelWaitFreeLeft(String time);

  /// No description provided for @parcelWaitOver.
  ///
  /// In en, this message translates to:
  /// **'{minutes, plural, =1{1 minute} other{{minutes} minutes}} over the free wait. Support can see it.'**
  String parcelWaitOver(int minutes);

  /// No description provided for @parcelWaitNoFree.
  ///
  /// In en, this message translates to:
  /// **'Support can see how long you waited.'**
  String get parcelWaitNoFree;

  /// No description provided for @parcelCheckTitle.
  ///
  /// In en, this message translates to:
  /// **'Check the item'**
  String get parcelCheckTitle;

  /// No description provided for @parcelCheckHint.
  ///
  /// In en, this message translates to:
  /// **'Compare the package with what the sender declared before you take it.'**
  String get parcelCheckHint;

  /// No description provided for @parcelDescriptionLabel.
  ///
  /// In en, this message translates to:
  /// **'What\'s inside'**
  String get parcelDescriptionLabel;

  /// No description provided for @parcelDeclaredValueLabel.
  ///
  /// In en, this message translates to:
  /// **'Declared value'**
  String get parcelDeclaredValueLabel;

  /// No description provided for @parcelSenderPhotosLabel.
  ///
  /// In en, this message translates to:
  /// **'Sender\'s photos'**
  String get parcelSenderPhotosLabel;

  /// No description provided for @parcelCheckPhotoPrompt.
  ///
  /// In en, this message translates to:
  /// **'Take a photo of the package'**
  String get parcelCheckPhotoPrompt;

  /// No description provided for @parcelCheckPhotoRequired.
  ///
  /// In en, this message translates to:
  /// **'A photo is required before pickup.'**
  String get parcelCheckPhotoRequired;

  /// No description provided for @parcelCheckOk.
  ///
  /// In en, this message translates to:
  /// **'Item matches, continue'**
  String get parcelCheckOk;

  /// No description provided for @parcelRefuse.
  ///
  /// In en, this message translates to:
  /// **'Refuse'**
  String get parcelRefuse;

  /// No description provided for @parcelRefuseTitle.
  ///
  /// In en, this message translates to:
  /// **'Why are you refusing this package?'**
  String get parcelRefuseTitle;

  /// No description provided for @parcelRefuseBody.
  ///
  /// In en, this message translates to:
  /// **'The sender is refunded minus the cancellation fee, which you receive.'**
  String get parcelRefuseBody;

  /// No description provided for @parcelPickupCodeLabel.
  ///
  /// In en, this message translates to:
  /// **'Sender\'s pickup code'**
  String get parcelPickupCodeLabel;

  /// No description provided for @parcelPickupCodeHint.
  ///
  /// In en, this message translates to:
  /// **'Ask the sender for the 4-digit code.'**
  String get parcelPickupCodeHint;

  /// No description provided for @parcelPickupConfirm.
  ///
  /// In en, this message translates to:
  /// **'Confirm pickup'**
  String get parcelPickupConfirm;

  /// No description provided for @parcelRetakePhoto.
  ///
  /// In en, this message translates to:
  /// **'Check the item again'**
  String get parcelRetakePhoto;

  /// No description provided for @parcelDeliveryCodeLabel.
  ///
  /// In en, this message translates to:
  /// **'Recipient\'s delivery code'**
  String get parcelDeliveryCodeLabel;

  /// No description provided for @parcelDeliveryCodeHint.
  ///
  /// In en, this message translates to:
  /// **'The recipient got the 4-digit code by SMS.'**
  String get parcelDeliveryCodeHint;

  /// No description provided for @parcelCodeLocked.
  ///
  /// In en, this message translates to:
  /// **'Too many wrong codes. Contact support to continue with this package.'**
  String get parcelCodeLocked;

  /// No description provided for @parcelReturnTitle.
  ///
  /// In en, this message translates to:
  /// **'Bring the package back'**
  String get parcelReturnTitle;

  /// No description provided for @parcelReturnBody.
  ///
  /// In en, this message translates to:
  /// **'Support asked you to return this package to the sender. The sender has a new code for you.'**
  String get parcelReturnBody;

  /// No description provided for @parcelReturnStart.
  ///
  /// In en, this message translates to:
  /// **'Go back to the sender'**
  String get parcelReturnStart;

  /// No description provided for @parcelReturningBanner.
  ///
  /// In en, this message translates to:
  /// **'Returning to the sender'**
  String get parcelReturningBanner;

  /// No description provided for @parcelArrivedAtSender.
  ///
  /// In en, this message translates to:
  /// **'Arrived at the sender'**
  String get parcelArrivedAtSender;

  /// No description provided for @parcelStepBackToSender.
  ///
  /// In en, this message translates to:
  /// **'Back at the sender'**
  String get parcelStepBackToSender;

  /// No description provided for @parcelStepReturnCode.
  ///
  /// In en, this message translates to:
  /// **'Return code'**
  String get parcelStepReturnCode;

  /// No description provided for @parcelReturnCodeLabel.
  ///
  /// In en, this message translates to:
  /// **'Sender\'s return code'**
  String get parcelReturnCodeLabel;

  /// No description provided for @parcelReturnCodeHint.
  ///
  /// In en, this message translates to:
  /// **'The sender got the 4-digit code by SMS.'**
  String get parcelReturnCodeHint;

  /// No description provided for @parcelReturnConfirm.
  ///
  /// In en, this message translates to:
  /// **'Confirm return'**
  String get parcelReturnConfirm;

  /// No description provided for @parcelReturnedTitle.
  ///
  /// In en, this message translates to:
  /// **'Returned'**
  String get parcelReturnedTitle;

  /// No description provided for @parcelReturnedBody.
  ///
  /// In en, this message translates to:
  /// **'The package is back with the sender. You earned {amount}.'**
  String parcelReturnedBody(String amount);

  /// No description provided for @parcelRefusedTitle.
  ///
  /// In en, this message translates to:
  /// **'Package refused'**
  String get parcelRefusedTitle;

  /// No description provided for @parcelRefusedBody.
  ///
  /// In en, this message translates to:
  /// **'Support has been told. You receive the cancellation fee.'**
  String get parcelRefusedBody;

  /// No description provided for @parcelEnded.
  ///
  /// In en, this message translates to:
  /// **'This package is no longer assigned to you.'**
  String get parcelEnded;

  /// No description provided for @parcelIssueSenderUnreachable.
  ///
  /// In en, this message translates to:
  /// **'Sender can\'t be reached'**
  String get parcelIssueSenderUnreachable;

  /// No description provided for @parcelIssueRecipientUnreachable.
  ///
  /// In en, this message translates to:
  /// **'Recipient can\'t be reached'**
  String get parcelIssueRecipientUnreachable;

  /// No description provided for @parcelIssueWrongLocation.
  ///
  /// In en, this message translates to:
  /// **'Wrong location'**
  String get parcelIssueWrongLocation;

  /// No description provided for @parcelIssueDamaged.
  ///
  /// In en, this message translates to:
  /// **'Package damaged'**
  String get parcelIssueDamaged;

  /// No description provided for @earningsTabParcels.
  ///
  /// In en, this message translates to:
  /// **'Packages'**
  String get earningsTabParcels;

  /// No description provided for @parcelEarningsEmpty.
  ///
  /// In en, this message translates to:
  /// **'No package earnings yet'**
  String get parcelEarningsEmpty;

  /// No description provided for @earningsParcelCount.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =1{1 package} other{{count} packages}}'**
  String earningsParcelCount(int count);

  /// No description provided for @earningsMonthSplit.
  ///
  /// In en, this message translates to:
  /// **'This month: packages {parcels} · cancellation fees {fees}'**
  String earningsMonthSplit(String parcels, String fees);

  /// No description provided for @parcelCancellationFee.
  ///
  /// In en, this message translates to:
  /// **'Cancellation fee'**
  String get parcelCancellationFee;

  /// No description provided for @parcelOutcomeDelivered.
  ///
  /// In en, this message translates to:
  /// **'Delivered'**
  String get parcelOutcomeDelivered;

  /// No description provided for @parcelOutcomeReturned.
  ///
  /// In en, this message translates to:
  /// **'Returned to sender'**
  String get parcelOutcomeReturned;

  /// No description provided for @parcelOutcomeFailed.
  ///
  /// In en, this message translates to:
  /// **'Closed by support'**
  String get parcelOutcomeFailed;

  /// No description provided for @parcelOutcomeRefused.
  ///
  /// In en, this message translates to:
  /// **'Refused at pickup'**
  String get parcelOutcomeRefused;

  /// No description provided for @parcelOutcomeCancelled.
  ///
  /// In en, this message translates to:
  /// **'Cancelled by the sender'**
  String get parcelOutcomeCancelled;
}

class _CourierLocalizationsDelegate
    extends LocalizationsDelegate<CourierLocalizations> {
  const _CourierLocalizationsDelegate();

  @override
  Future<CourierLocalizations> load(Locale locale) {
    return SynchronousFuture<CourierLocalizations>(
      lookupCourierLocalizations(locale),
    );
  }

  @override
  bool isSupported(Locale locale) =>
      <String>['am', 'en', 'om'].contains(locale.languageCode);

  @override
  bool shouldReload(_CourierLocalizationsDelegate old) => false;
}

CourierLocalizations lookupCourierLocalizations(Locale locale) {
  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'am':
      return CourierLocalizationsAm();
    case 'en':
      return CourierLocalizationsEn();
    case 'om':
      return CourierLocalizationsOm();
  }

  throw FlutterError(
    'CourierLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.',
  );
}
