// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'courier_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Amharic (`am`).
class CourierLocalizationsAm extends CourierLocalizations {
  CourierLocalizationsAm([String locale = 'am']) : super(locale);

  @override
  String get offerTitle => 'አዲስ የማድረስ ጥያቄ';

  @override
  String offerSecondsLeft(int seconds) {
    return '$seconds ሰ';
  }

  @override
  String offerSecondsLeftLabel(int seconds) {
    return 'ለመመለስ $seconds ሰከንድ ቀርቷል';
  }

  @override
  String get offerYouEarn => 'የሚያገኙት';

  @override
  String get offerToPickup => 'እስከ መውሰጃ';

  @override
  String get offerDeliveryDistance => 'ማድረስ';

  @override
  String offerItems(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count ዕቃዎች',
      one: '1 ዕቃ',
    );
    return '$_temp0';
  }

  @override
  String get offerAccept => 'ተቀበል';

  @override
  String get offerDecline => 'አትቀበል';

  @override
  String get offerExpired => 'ይህ ጥያቄ ጊዜው አልፏል።';

  @override
  String get offerTaken => 'ሌላ አድራሽ ይህን ትዕዛዝ ወስዷል።';

  @override
  String get offerBusy => 'ሌላ ከመውሰድዎ በፊት አሁን ያለውን ማድረስ ይጨርሱ።';

  @override
  String get offerNotAvailable => 'ጥያቄዎችን ለመቀበል መስመር ላይ ይሁኑ።';

  @override
  String get offerDeclineTitle => 'ለምን አልተቀበሉም?';

  @override
  String get declineReasonTooFar => 'በጣም ሩቅ ነው';

  @override
  String get declineReasonLowEarning => 'ክፍያው አነስተኛ ነው';

  @override
  String get declineReasonBreak => 'እረፍት ላይ ነኝ';

  @override
  String get declineReasonOther => 'ሌላ ምክንያት';

  @override
  String offerNotificationBody(String code) {
    return 'ትዕዛዝ $code: ጊዜው ከማለፉ በፊት ለመመለስ መተግበሪያውን ይክፈቱ።';
  }

  @override
  String get offerChannelName => 'የማድረስ ጥያቄዎች';

  @override
  String get offerChannelDescription => 'ማድረስ ሲቀርብልዎ ይደውላል።';

  @override
  String distanceKm(String km) {
    return '$km ኪ.ሜ';
  }

  @override
  String get pickupLabel => 'መውሰጃ';

  @override
  String get dropOffLabel => 'ማድረሻ';

  @override
  String deliveryTitle(String code) {
    return 'ማድረስ $code';
  }

  @override
  String get deliveryNone => 'ንቁ ማድረስ የለም';

  @override
  String get deliveryNoneBody => 'የተቀበሏቸው ጥያቄዎች እዚህ ይታያሉ።';

  @override
  String get stepArrivedAtMerchant => 'ነጋዴው ጋር ደርሻለሁ';

  @override
  String get stepPickedUp => 'ወስጃለሁ';

  @override
  String get stepArrivedAtCustomer => 'ደንበኛው ጋር ደርሻለሁ';

  @override
  String get stepEnterCode => 'የማድረሻ ኮድ ያስገቡ';

  @override
  String get stepDone => 'ተጠናቋል';

  @override
  String get prepAccepted => 'ነጋዴው ትዕዛዙን ተቀብሏል፤ በቅርቡ ማዘጋጀት ይጀምራል።';

  @override
  String prepPreparing(int minutes) {
    return 'በመዘጋጀት ላይ፦ አብዛኛውን ጊዜ $minutes ደቂቃ ገደማ።';
  }

  @override
  String get prepReady => 'ለመውሰድ ዝግጁ ነው።';

  @override
  String get pickupLockedHint => 'ነጋዴው ትዕዛዙን ዝግጁ ብሎ ሲያመለክት መውሰድዎን ማረጋገጥ ይችላሉ።';

  @override
  String get orderNotReady => 'ትዕዛዙ ገና ዝግጁ አይደለም።';

  @override
  String get navigate => 'አቅጣጫ';

  @override
  String get navigateFailed => 'ይህን ቦታ የሚከፍት የካርታ መተግበሪያ አልተገኘም።';

  @override
  String landmarkLine(String text) {
    return 'መለያ ምልክት፦ $text';
  }

  @override
  String instructionsLine(String text) {
    return 'መመሪያ፦ $text';
  }

  @override
  String phoneLine(String phone) {
    return 'ስልክ፦ $phone';
  }

  @override
  String get itemsTitle => 'ዕቃዎች';

  @override
  String itemLine(int quantity, String name) {
    return '$quantity × $name';
  }

  @override
  String get earningLabel => 'ገቢ';

  @override
  String get codeLabel => 'የደንበኛው ባለ 4 አሃዝ ኮድ';

  @override
  String get codeHint => 'ደንበኛው በመተግበሪያቸው ውስጥ ያዩታል።';

  @override
  String get codeConfirm => 'ማድረሱን አረጋግጥ';

  @override
  String codeWrong(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count ሙከራዎች ቀርተዋል።',
      one: '1 ሙከራ ቀርቷል።',
    );
    return 'የተሳሳተ ኮድ። $_temp0';
  }

  @override
  String get codeLocked => 'ብዙ የተሳሳቱ ኮዶች ገብተዋል። ማድረሱን ለመጨረስ ድጋፍ ሰጪን ያነጋግሩ።';

  @override
  String get deliveredTitle => 'ደርሷል';

  @override
  String deliveredBody(String amount) {
    return 'በርቱ! $amount አግኝተዋል።';
  }

  @override
  String get deliveryEnded => 'ይህ ማድረስ ከእንግዲህ ለእርስዎ አልተመደበም።';

  @override
  String get backToHome => 'ወደ መነሻ ተመለስ';

  @override
  String get issueOpen => 'ችግር ሪፖርት ያድርጉ';

  @override
  String get issueTitle => 'ምን ችግር ተፈጠረ?';

  @override
  String get issueCustomerUnreachable => 'ደንበኛው አይገኝም';

  @override
  String get issueWrongLocation => 'የተሳሳተ የማድረሻ ቦታ';

  @override
  String get issueMerchantNotReady => 'ነጋዴው ዝግጁ አይደለም';

  @override
  String get issueOrderUnavailable => 'ትዕዛዙ አይገኝም';

  @override
  String get issueOther => 'ሌላ ነገር';

  @override
  String get issueChooseType => 'የተፈጠረውን ይምረጡ።';

  @override
  String get issueNoteLabel => 'ዝርዝር (አማራጭ)';

  @override
  String get issueNoteLabelRequired => 'ዝርዝር';

  @override
  String get issueNoteRequired => 'ችግሩን ይግለጹ።';

  @override
  String get issueAddPhoto => 'ፎቶ ያክሉ (አማራጭ)';

  @override
  String get issueTakePhoto => 'ፎቶ ያንሱ';

  @override
  String get issueChoosePhoto => 'ከጋለሪ ይምረጡ';

  @override
  String get issueRemovePhoto => 'ፎቶውን አስወግድ';

  @override
  String get issuePhotoUploading => 'ፎቶ በመጫን ላይ…';

  @override
  String get issuePhotoFailed => 'ፎቶው ሊጫን አልቻለም።';

  @override
  String get issuePhotoTooLarge => 'ይህ ፎቶ በጣም ትልቅ ነው። ሌላ ይሞክሩ።';

  @override
  String get issuePhotoUnreadable => 'ይህ ፎቶ ሊነበብ አልቻለም። ሌላ ይሞክሩ።';

  @override
  String get issueSend => 'ሪፖርቱን ላክ';

  @override
  String get issueSent => 'ሪፖርቱ ተልኳል። ድጋፍ ሰጪ በቅርቡ ይመለከተዋል።';

  @override
  String get earningsTitle => 'ገቢ';

  @override
  String get earningsToday => 'ዛሬ';

  @override
  String get earningsWeek => 'በዚህ ሳምንት';

  @override
  String get earningsMonth => 'በዚህ ወር';

  @override
  String earningsDeliveryCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count ማድረሶች',
      one: '1 ማድረስ',
      zero: 'ምንም ማድረስ የለም',
    );
    return '$_temp0';
  }

  @override
  String earningsPending(String amount) {
    return 'ገና ያልተከፈለ፦ $amount';
  }

  @override
  String get earningsTabDeliveries => 'ማድረሶች';

  @override
  String get earningsTabPayouts => 'ክፍያዎች';

  @override
  String get deliveriesEmpty => 'እስካሁን ምንም ማድረስ የለም';

  @override
  String get payoutsEmpty => 'እስካሁን ምንም ክፍያ የለም';

  @override
  String get loadMoreFailed => 'ተጨማሪ መጫን አልተቻለም።';

  @override
  String payoutPeriod(String start, String end) {
    return '$start – $end';
  }

  @override
  String get payoutRequested => 'ተጠይቋል';

  @override
  String get payoutPaid => 'ተከፍሏል';

  @override
  String get payoutCancelled => 'ተሰርዟል';

  @override
  String payoutViaBank(String reference) {
    return 'የባንክ ዝውውር · $reference';
  }

  @override
  String payoutViaTelebirr(String reference) {
    return 'ቴሌብር · $reference';
  }

  @override
  String homeActiveDelivery(String code) {
    return 'ማድረስ $code በሂደት ላይ ነው';
  }

  @override
  String get homeOpenDelivery => 'ክፈት';

  @override
  String get homeSeeEarnings => 'ገቢን ይመልከቱ';

  @override
  String get payoutAccountTitle => 'የክፍያ መቀበያ ሂሳብ';

  @override
  String get payoutAccountIntro =>
      'ገቢዎን ወደዚህ እንልካለን። ስሙ ከባንክ ሂሳቡ ወይም ከቴሌብር ቦርሳው ጋር መመሳሰል አለበት።';

  @override
  String get payoutMethodBank => 'የባንክ ሂሳብ';

  @override
  String get payoutMethodTelebirr => 'ቴሌብር';

  @override
  String get payoutHolderName => 'የሂሳቡ ባለቤት ስም';

  @override
  String get payoutHolderNameInvalid => 'በሂሳቡ ላይ ያለውን ስም ያስገቡ።';

  @override
  String get payoutBankName => 'ባንክ';

  @override
  String get payoutBankNameHint => 'ለምሳሌ የኢትዮጵያ ንግድ ባንክ';

  @override
  String get payoutBankNameInvalid => 'የባንኩን ስም ያስገቡ።';

  @override
  String get payoutAccountNumber => 'የሂሳብ ቁጥር';

  @override
  String get payoutAccountNumberInvalid => 'ከ6 እስከ 30 አሃዞች ይጠቀሙ።';

  @override
  String get payoutTelebirrPhone => 'የቴሌብር ስልክ ቁጥር';

  @override
  String get payoutTelebirrPhoneInvalid =>
      'የኢትዮጵያ ሞባይል ቁጥር ያስገቡ፤ ለምሳሌ 0911234567።';

  @override
  String get payoutAccountSaved => 'የክፍያ መቀበያ ሂሳቡ ተቀምጧል።';

  @override
  String get payoutAccountMissing => 'ገና አልተጨመረም። ለማስገባት ያስፈልጋል።';

  @override
  String get payoutAccountAdd => 'ጨምር';

  @override
  String get payoutAccountChange => 'ቀይር';

  @override
  String get parcelLabel => 'ጥቅል';

  @override
  String parcelTitle(String code) {
    return 'ጥቅል $code';
  }

  @override
  String get parcelNone => 'ንቁ ጥቅል የለም';

  @override
  String get parcelCodeLabel => 'ኮድ';

  @override
  String get parcelAreaUnknown => 'ስም ከሌለው አካባቢ ውጭ';

  @override
  String get parcelOfferAddressesLater =>
      'ሙሉ አድራሻዎችንና ስልክ ቁጥሮችን ከተቀበሉ በኋላ ያያሉ።';

  @override
  String homeActiveParcel(String code) {
    return 'ጥቅል $code እያደረሱ ነው።';
  }

  @override
  String get parcelBackToSender => 'ወደ ላኪው ይመለሱ';

  @override
  String parcelSenderLine(String name) {
    return 'ላኪ፦ $name';
  }

  @override
  String parcelRecipientLine(String name) {
    return 'ተቀባይ፦ $name';
  }

  @override
  String parcelContactLine(String name, String phone) {
    return 'ለ $name ያስረክቡ፣ $phone';
  }

  @override
  String get parcelStepGoToPickup => 'ወደ መቀበያው ይሂዱ';

  @override
  String get parcelStepCheckItem => 'ዕቃውን ያረጋግጡ';

  @override
  String get parcelStepPickupCode => 'የመቀበያ ኮድ';

  @override
  String get parcelStepGoToDropoff => 'ወደ ማድረሻው ይሂዱ';

  @override
  String get parcelStepDeliveryCode => 'የማድረሻ ኮድ';

  @override
  String get parcelArrivedAtPickup => 'መቀበያው ደርሻለሁ';

  @override
  String get parcelArrivedAtDropoff => 'ማድረሻው ደርሻለሁ';

  @override
  String parcelWaiting(String time) {
    return 'በመጠበቅ ላይ $time';
  }

  @override
  String parcelWaitFreeLeft(String time) {
    return 'የቀረው ነፃ መጠበቂያ፦ $time';
  }

  @override
  String parcelWaitOver(int minutes) {
    return 'ከነፃ መጠበቂያው $minutes ደቂቃ አልፏል። ድጋፍ ሰጪዎች ያዩታል።';
  }

  @override
  String get parcelWaitNoFree => 'ምን ያህል እንደጠበቁ ድጋፍ ሰጪዎች ያያሉ።';

  @override
  String get parcelCheckTitle => 'ዕቃውን ያረጋግጡ';

  @override
  String get parcelCheckHint => 'ጥቅሉን ከመውሰድዎ በፊት ላኪው ከገለጸው ጋር ያወዳድሩ።';

  @override
  String get parcelDescriptionLabel => 'ውስጡ ያለው';

  @override
  String get parcelDeclaredValueLabel => 'የተገለጸ ዋጋ';

  @override
  String get parcelSenderPhotosLabel => 'የላኪው ፎቶዎች';

  @override
  String get parcelCheckPhotoPrompt => 'የጥቅሉን ፎቶ ያንሱ';

  @override
  String get parcelCheckPhotoRequired => 'ከመውሰድዎ በፊት ፎቶ ያስፈልጋል።';

  @override
  String get parcelCheckOk => 'ዕቃው ይዛመዳል፣ ይቀጥሉ';

  @override
  String get parcelRefuse => 'እምቢ ይበሉ';

  @override
  String get parcelRefuseTitle => 'ይህን ጥቅል ለምን እምቢ ይላሉ?';

  @override
  String get parcelRefuseBody =>
      'ለላኪው የስረዛ ክፍያው ተቀንሶ ይመለስለታል፤ ክፍያውን እርስዎ ያገኛሉ።';

  @override
  String get parcelPickupCodeLabel => 'የላኪው የመቀበያ ኮድ';

  @override
  String get parcelPickupCodeHint => 'ባለ 4 አሃዝ ኮዱን ላኪውን ይጠይቁ።';

  @override
  String get parcelPickupConfirm => 'መቀበሉን ያረጋግጡ';

  @override
  String get parcelRetakePhoto => 'ዕቃውን እንደገና ያረጋግጡ';

  @override
  String get parcelDeliveryCodeLabel => 'የተቀባዩ የማድረሻ ኮድ';

  @override
  String get parcelDeliveryCodeHint => 'ተቀባዩ ባለ 4 አሃዝ ኮዱን በኤስኤምኤስ አግኝቷል።';

  @override
  String get parcelCodeLocked =>
      'በጣም ብዙ የተሳሳቱ ኮዶች። በዚህ ጥቅል ለመቀጠል ድጋፍ ሰጪዎችን ያግኙ።';

  @override
  String get parcelReturnTitle => 'ጥቅሉን ይመልሱ';

  @override
  String get parcelReturnBody =>
      'ድጋፍ ሰጪዎች ይህን ጥቅል ለላኪው እንዲመልሱ ጠይቀዋል። ላኪው አዲስ ኮድ አለው።';

  @override
  String get parcelReturnStart => 'ወደ ላኪው ይመለሱ';

  @override
  String get parcelReturningBanner => 'ወደ ላኪው በመመለስ ላይ';

  @override
  String get parcelArrivedAtSender => 'ላኪው ጋር ደርሻለሁ';

  @override
  String get parcelStepBackToSender => 'ላኪው ጋር ተመልሻለሁ';

  @override
  String get parcelStepReturnCode => 'የመመለሻ ኮድ';

  @override
  String get parcelReturnCodeLabel => 'የላኪው የመመለሻ ኮድ';

  @override
  String get parcelReturnCodeHint => 'ላኪው ባለ 4 አሃዝ ኮዱን በኤስኤምኤስ አግኝቷል።';

  @override
  String get parcelReturnConfirm => 'መመለሱን ያረጋግጡ';

  @override
  String get parcelReturnedTitle => 'ተመልሷል';

  @override
  String parcelReturnedBody(String amount) {
    return 'ጥቅሉ ለላኪው ተመልሷል። $amount አግኝተዋል።';
  }

  @override
  String get parcelRefusedTitle => 'ጥቅሉ ተቀባይነት አላገኘም';

  @override
  String get parcelRefusedBody => 'ድጋፍ ሰጪዎች ተነግሯቸዋል። የስረዛ ክፍያውን ያገኛሉ።';

  @override
  String get parcelEnded => 'ይህ ጥቅል ከእንግዲህ ለእርስዎ አልተመደበም።';

  @override
  String get parcelIssueSenderUnreachable => 'ላኪውን ማግኘት አልተቻለም';

  @override
  String get parcelIssueRecipientUnreachable => 'ተቀባዩን ማግኘት አልተቻለም';

  @override
  String get parcelIssueWrongLocation => 'የተሳሳተ ቦታ';

  @override
  String get parcelIssueDamaged => 'ጥቅሉ ተጎድቷል';

  @override
  String get earningsTabParcels => 'ጥቅሎች';

  @override
  String get parcelEarningsEmpty => 'እስካሁን የጥቅል ገቢ የለም';

  @override
  String earningsParcelCount(int count) {
    return '$count ጥቅሎች';
  }

  @override
  String earningsMonthSplit(String parcels, String fees) {
    return 'በዚህ ወር፦ ጥቅሎች $parcels · የስረዛ ክፍያዎች $fees';
  }

  @override
  String get parcelCancellationFee => 'የስረዛ ክፍያ';

  @override
  String get parcelOutcomeDelivered => 'ደርሷል';

  @override
  String get parcelOutcomeReturned => 'ለላኪው ተመልሷል';

  @override
  String get parcelOutcomeFailed => 'በድጋፍ ሰጪዎች ተዘግቷል';

  @override
  String get parcelOutcomeRefused => 'በመቀበያው ተቀባይነት አላገኘም';

  @override
  String get parcelOutcomeCancelled => 'በላኪው ተሰርዟል';
}
