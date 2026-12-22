// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'courier_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Oromo (`om`).
class CourierLocalizationsOm extends CourierLocalizations {
  CourierLocalizationsOm([String locale = 'om']) : super(locale);

  @override
  String get offerTitle => 'Gaaffii geejjibaa haaraa';

  @override
  String offerSecondsLeft(int seconds) {
    return '$seconds s';
  }

  @override
  String offerSecondsLeftLabel(int seconds) {
    return 'Deebisuuf sekondii $seconds hafe';
  }

  @override
  String get offerYouEarn => 'Argattu';

  @override
  String get offerToPickup => 'Hanga fuudhaatti';

  @override
  String get offerDeliveryDistance => 'Geejjiba';

  @override
  String offerItems(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Meeshaalee $count',
      one: 'Meeshaa 1',
    );
    return '$_temp0';
  }

  @override
  String get offerAccept => 'Fudhadhu';

  @override
  String get offerDecline => 'Didi';

  @override
  String get offerExpired => 'Gaaffiin kun yeroon isaa darbeera.';

  @override
  String get offerTaken => 'Geejjibaan biraa ajaja kana fudhateera.';

  @override
  String get offerBusy => 'Kan biraa fudhachuu dura geejjiba ammaa xumuri.';

  @override
  String get offerNotAvailable => 'Gaaffilee fudhachuuf toora irra jiraadhu.';

  @override
  String get offerDeclineTitle => 'Maaliif didde?';

  @override
  String get declineReasonTooFar => 'Baay\'ee fagoo dha';

  @override
  String get declineReasonLowEarning => 'Kaffaltiin xiqqaa dha';

  @override
  String get declineReasonBreak => 'Boqonnaa irran jira';

  @override
  String get declineReasonOther => 'Sababa biraa';

  @override
  String offerNotificationBody(String code) {
    return 'Ajaja $code: yeroon isaa osoo hin darbin deebisuuf appii bani.';
  }

  @override
  String get offerChannelName => 'Gaaffilee geejjibaa';

  @override
  String get offerChannelDescription =>
      'Geejjibni yeroo siif dhiyaatu ni bilbila.';

  @override
  String distanceKm(String km) {
    return 'km $km';
  }

  @override
  String get pickupLabel => 'Iddoo fuudhaa';

  @override
  String get dropOffLabel => 'Iddoo geessaa';

  @override
  String deliveryTitle(String code) {
    return 'Geejjiba $code';
  }

  @override
  String get deliveryNone => 'Geejjibni hojii irra jiru hin jiru';

  @override
  String get deliveryNoneBody => 'Gaaffileen ati fudhatte asitti mul\'atu.';

  @override
  String get stepArrivedAtMerchant => 'Daldalaa biran ga\'eera';

  @override
  String get stepPickedUp => 'Fudhadheera';

  @override
  String get stepArrivedAtCustomer => 'Maamila biran ga\'eera';

  @override
  String get stepEnterCode => 'Koodii geessaa galchi';

  @override
  String get stepDone => 'Xumurameera';

  @override
  String get prepAccepted =>
      'Daldalaan ajaja fudhateera; dhiyootti qopheessuu jalqaba.';

  @override
  String prepPreparing(int minutes) {
    return 'Qophaa\'aa jira: yeroo baay\'ee daqiiqaa $minutes naannoo.';
  }

  @override
  String get prepReady => 'Fudhachuuf qophaa\'eera.';

  @override
  String get pickupLockedHint =>
      'Daldalaan ajaja qophaa\'eera jedhee yeroo mallatteessu fudhachuu kee mirkaneessuu dandeessa.';

  @override
  String get orderNotReady => 'Ajajni ammallee hin qophoofne.';

  @override
  String get navigate => 'Kallattii';

  @override
  String get navigateFailed => 'Appiin kaartaa iddoo kana banu hin argamne.';

  @override
  String landmarkLine(String text) {
    return 'Mallattoo: $text';
  }

  @override
  String instructionsLine(String text) {
    return 'Qajeelfama: $text';
  }

  @override
  String phoneLine(String phone) {
    return 'Bilbila: $phone';
  }

  @override
  String get itemsTitle => 'Meeshaalee';

  @override
  String itemLine(int quantity, String name) {
    return '$quantity × $name';
  }

  @override
  String get earningLabel => 'Galii';

  @override
  String get codeLabel => 'Koodii maamilaa dijiitii 4';

  @override
  String get codeHint => 'Maamilli appii isaanii keessatti arga.';

  @override
  String get codeConfirm => 'Geessuu mirkaneessi';

  @override
  String codeWrong(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Yaaliin $count hafe.',
      one: 'Yaaliin 1 hafe.',
    );
    return 'Koodiin dogoggora. $_temp0';
  }

  @override
  String get codeLocked =>
      'Koodiiwwan dogoggoraa baay\'een galaniiru. Geejjiba kana xumuruuf deeggarsa qunnami.';

  @override
  String get deliveredTitle => 'Ga\'eera';

  @override
  String deliveredBody(String amount) {
    return 'Baay\'ee gaarii. $amount argatteetta.';
  }

  @override
  String get deliveryEnded => 'Geejjibni kun siif hin ramadamne kana booda.';

  @override
  String get backToHome => 'Gara manaatti deebi\'i';

  @override
  String get issueOpen => 'Rakkoo gabaasi';

  @override
  String get issueTitle => 'Maaltu dogoggore?';

  @override
  String get issueCustomerUnreachable => 'Maamilli hin argamu';

  @override
  String get issueWrongLocation => 'Iddoon geessaa dogoggora';

  @override
  String get issueMerchantNotReady => 'Daldalaan hin qophoofne';

  @override
  String get issueOrderUnavailable => 'Ajajni hin jiru';

  @override
  String get issueOther => 'Waan biraa';

  @override
  String get issueChooseType => 'Waan ta\'e filadhu.';

  @override
  String get issueNoteLabel => 'Ibsa (dirqama miti)';

  @override
  String get issueNoteLabelRequired => 'Ibsa';

  @override
  String get issueNoteRequired => 'Rakkoo ibsi.';

  @override
  String get issueAddPhoto => 'Suuraa dabali (dirqama miti)';

  @override
  String get issueTakePhoto => 'Suuraa kaasi';

  @override
  String get issueChoosePhoto => 'Gaalarii irraa filadhu';

  @override
  String get issueRemovePhoto => 'Suuraa haqi';

  @override
  String get issuePhotoUploading => 'Suuraan olkaa\'amaa jira…';

  @override
  String get issuePhotoFailed => 'Suuraan olkaa\'amuu hin dandeenye.';

  @override
  String get issuePhotoTooLarge =>
      'Suuraan kun baay\'ee guddaa dha. Kan biraa yaali.';

  @override
  String get issuePhotoUnreadable =>
      'Suuraan kun dubbifamuu hin danda\'u. Kan biraa yaali.';

  @override
  String get issueSend => 'Gabaasa ergi';

  @override
  String get issueSent => 'Gabaasni ergameera. Deeggarsi dhiyootti ilaala.';

  @override
  String get earningsTitle => 'Galii';

  @override
  String get earningsToday => 'Har\'a';

  @override
  String get earningsWeek => 'Torban kana';

  @override
  String get earningsMonth => 'Ji\'a kana';

  @override
  String earningsDeliveryCount(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: 'Geejjiba $count',
      one: 'Geejjiba 1',
      zero: 'Geejjibni hin jiru',
    );
    return '$_temp0';
  }

  @override
  String earningsPending(String amount) {
    return 'Ammallee hin kaffalamne: $amount';
  }

  @override
  String get earningsTabDeliveries => 'Geejjiboota';

  @override
  String get earningsTabPayouts => 'Kaffaltiiwwan';

  @override
  String get deliveriesEmpty => 'Ammaaf geejjibni hin jiru';

  @override
  String get payoutsEmpty => 'Ammaaf kaffaltiin hin jiru';

  @override
  String get loadMoreFailed => 'Dabalataan fe\'uun hin danda\'amne.';

  @override
  String payoutPeriod(String start, String end) {
    return '$start – $end';
  }

  @override
  String get payoutRequested => 'Gaafatameera';

  @override
  String get payoutPaid => 'Kaffalameera';

  @override
  String get payoutCancelled => 'Haqameera';

  @override
  String payoutViaBank(String reference) {
    return 'Dabarsa baankii · $reference';
  }

  @override
  String payoutViaTelebirr(String reference) {
    return 'Telebirr · $reference';
  }

  @override
  String homeActiveDelivery(String code) {
    return 'Geejjibni $code hojii irra jira';
  }

  @override
  String get homeOpenDelivery => 'Bani';

  @override
  String get homeSeeEarnings => 'Galii ilaali';

  @override
  String get payoutAccountTitle => 'Herrega kaffaltii';

  @override
  String get payoutAccountIntro =>
      'Galii keessan asitti ergina. Maqaan herrega baankii ykn waalleetii Telebirr waliin wal simuu qaba.';

  @override
  String get payoutMethodBank => 'Herrega baankii';

  @override
  String get payoutMethodTelebirr => 'Telebirr';

  @override
  String get payoutHolderName => 'Maqaa abbaa herregaa';

  @override
  String get payoutHolderNameInvalid => 'Maqaa herrega irra jiru galchi.';

  @override
  String get payoutBankName => 'Baankii';

  @override
  String get payoutBankNameHint => 'Fkn. Baankii Daldalaa Itoophiyaa';

  @override
  String get payoutBankNameInvalid => 'Maqaa baankii galchi.';

  @override
  String get payoutAccountNumber => 'Lakkoofsa herregaa';

  @override
  String get payoutAccountNumberInvalid => 'Lakkoofsa 6 hanga 30 fayyadami.';

  @override
  String get payoutTelebirrPhone => 'Lakkoofsa bilbilaa Telebirr';

  @override
  String get payoutTelebirrPhoneInvalid =>
      'Lakkoofsa moobaayilii Itoophiyaa galchi, fkn. 0911234567.';

  @override
  String get payoutAccountSaved => 'Herregni kaffaltii olkaa\'ameera.';

  @override
  String get payoutAccountMissing =>
      'Ammallee hin dabalamne. Galchuuf ni barbaachisa.';

  @override
  String get payoutAccountAdd => 'Dabali';

  @override
  String get payoutAccountChange => 'Jijjiiri';

  @override
  String get parcelLabel => 'Paakeejii';

  @override
  String parcelTitle(String code) {
    return 'Paakeejii $code';
  }

  @override
  String get parcelNone => 'Paakeejiin hojii irra jiru hin jiru';

  @override
  String get parcelCodeLabel => 'Koodii';

  @override
  String get parcelAreaUnknown => 'Naannoo maqaa hin qabne';

  @override
  String get parcelOfferAddressesLater =>
      'Teessoo guutuu fi lakkoofsa bilbilaa erga fudhattee booda argita.';

  @override
  String homeActiveParcel(String code) {
    return 'Paakeejii $code geessaa jirta.';
  }

  @override
  String get parcelBackToSender => 'Gara erguutti deebi\'i';

  @override
  String parcelSenderLine(String name) {
    return 'Ergaa: $name';
  }

  @override
  String parcelRecipientLine(String name) {
    return 'Fudhataa: $name';
  }

  @override
  String parcelContactLine(String name, String phone) {
    return 'Kanaaf kenni: $name, $phone';
  }

  @override
  String get parcelStepGoToPickup => 'Gara iddoo fudhannaa deemi';

  @override
  String get parcelStepCheckItem => 'Meeshaa mirkaneessi';

  @override
  String get parcelStepPickupCode => 'Koodii fudhannaa';

  @override
  String get parcelStepGoToDropoff => 'Gara iddoo geessaa deemi';

  @override
  String get parcelStepDeliveryCode => 'Koodii geessaa';

  @override
  String get parcelArrivedAtPickup => 'Iddoo fudhannaa ga\'eera';

  @override
  String get parcelArrivedAtDropoff => 'Iddoo geessaa ga\'eera';

  @override
  String parcelWaiting(String time) {
    return 'Eeggachaa $time';
  }

  @override
  String parcelWaitFreeLeft(String time) {
    return 'Eeggannoo bilisaa hafe: $time';
  }

  @override
  String parcelWaitOver(int minutes) {
    return 'Eeggannoo bilisaa irra daqiiqaa $minutes darbeera. Deeggarsi ni arga.';
  }

  @override
  String get parcelWaitNoFree => 'Hammam akka eegde deeggarsi ni arga.';

  @override
  String get parcelCheckTitle => 'Meeshaa mirkaneessi';

  @override
  String get parcelCheckHint =>
      'Paakeejii osoo hin fudhatin dura waan ergaan ibse waliin wal bira qabi.';

  @override
  String get parcelDescriptionLabel => 'Keessa isaa';

  @override
  String get parcelDeclaredValueLabel => 'Gatii ibsame';

  @override
  String get parcelSenderPhotosLabel => 'Suuraalee ergaa';

  @override
  String get parcelCheckPhotoPrompt => 'Suuraa paakeejii kaasi';

  @override
  String get parcelCheckPhotoRequired =>
      'Osoo hin fudhatin dura suuraan barbaachisa.';

  @override
  String get parcelCheckOk => 'Meeshaan wal simata, itti fufi';

  @override
  String get parcelRefuse => 'Didi';

  @override
  String get parcelRefuseTitle => 'Paakeejii kana maaliif didda?';

  @override
  String get parcelRefuseBody =>
      'Ergaaf kaffaltiin haquu hir\'atee deebi\'a; kaffaltii sana ati argatta.';

  @override
  String get parcelPickupCodeLabel => 'Koodii fudhannaa ergaa';

  @override
  String get parcelPickupCodeHint => 'Koodii lakkoofsa 4 ergaa gaafadhu.';

  @override
  String get parcelPickupConfirm => 'Fudhannaa mirkaneessi';

  @override
  String get parcelRetakePhoto => 'Meeshaa irra deebi\'ii mirkaneessi';

  @override
  String get parcelDeliveryCodeLabel => 'Koodii geessaa fudhataa';

  @override
  String get parcelDeliveryCodeHint =>
      'Fudhataan koodii lakkoofsa 4 SMS\'n argateera.';

  @override
  String get parcelCodeLocked =>
      'Koodiiwwan dogoggoraa baay\'ee. Paakeejii kanaan itti fufuuf deeggarsa qunnamaa.';

  @override
  String get parcelReturnTitle => 'Paakeejii deebisi';

  @override
  String get parcelReturnBody =>
      'Deeggarsi paakeejii kana ergaatti akka deebiftu si gaafateera. Ergaan koodii haaraa qaba.';

  @override
  String get parcelReturnStart => 'Gara ergaatti deebi\'i';

  @override
  String get parcelReturningBanner => 'Gara ergaatti deebi\'aa jira';

  @override
  String get parcelArrivedAtSender => 'Ergaa bira ga\'eera';

  @override
  String get parcelStepBackToSender => 'Ergaa bira deebi\'eera';

  @override
  String get parcelStepReturnCode => 'Koodii deebisaa';

  @override
  String get parcelReturnCodeLabel => 'Koodii deebisaa ergaa';

  @override
  String get parcelReturnCodeHint =>
      'Ergaan koodii lakkoofsa 4 SMS\'n argateera.';

  @override
  String get parcelReturnConfirm => 'Deebisuu mirkaneessi';

  @override
  String get parcelReturnedTitle => 'Deebi\'eera';

  @override
  String parcelReturnedBody(String amount) {
    return 'Paakeejiin ergaatti deebi\'eera. $amount argatteetta.';
  }

  @override
  String get parcelRefusedTitle => 'Paakeejiin didame';

  @override
  String get parcelRefusedBody =>
      'Deeggarsaaf himameera. Kaffaltii haquu ni argatta.';

  @override
  String get parcelEnded => 'Paakeejiin kun siif hin ramadamne.';

  @override
  String get parcelIssueSenderUnreachable => 'Ergaa argachuun hin danda\'amne';

  @override
  String get parcelIssueRecipientUnreachable =>
      'Fudhataa argachuun hin danda\'amne';

  @override
  String get parcelIssueWrongLocation => 'Bakka dogoggoraa';

  @override
  String get parcelIssueDamaged => 'Paakeejiin miidhameera';

  @override
  String get earningsTabParcels => 'Paakeejiiwwan';

  @override
  String get parcelEarningsEmpty => 'Ammaaf galiin paakeejii hin jiru';

  @override
  String earningsParcelCount(int count) {
    return 'Paakeejii $count';
  }

  @override
  String earningsMonthSplit(String parcels, String fees) {
    return 'Ji\'a kana: paakeejiiwwan $parcels · kaffaltii haquu $fees';
  }

  @override
  String get parcelCancellationFee => 'Kaffaltii haquu';

  @override
  String get parcelOutcomeDelivered => 'Geessameera';

  @override
  String get parcelOutcomeReturned => 'Ergaatti deebi\'eera';

  @override
  String get parcelOutcomeFailed => 'Deeggarsaan cufameera';

  @override
  String get parcelOutcomeRefused => 'Iddoo fudhannaatti didame';

  @override
  String get parcelOutcomeCancelled => 'Ergaan haqeera';
}
