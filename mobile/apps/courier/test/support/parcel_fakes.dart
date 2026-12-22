import 'dart:collection';
import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:courier/src/delivery/delivery_models.dart';
import 'package:courier/src/onboarding/image_pipeline.dart';
import 'package:courier/src/parcels/parcel_api.dart';
import 'package:courier/src/parcels/parcel_models.dart';

import 'part2_fakes.dart';

/// [CourierParcelApi] with queued or fixed answers; records every call.
class FakeCourierParcelApi implements CourierParcelApi {
  final List<String> calls = [];

  Answer<ParcelOffer?> offer = () => null;

  /// The answer of `parcels/current`.
  Answer<CourierParcel?> active = () => null;
  Answer<CourierParcel> accept = () => throw UnimplementedError();
  Answer<void> decline = () {};

  /// The answer of the next step call (any step).
  final Queue<Answer<CourierParcel>> steps = Queue();

  /// The body of the last `refuse`.
  ({RefusalReason reason, String? photoKey})? lastRefusal;

  /// The photo key of the last `picked-up`.
  String? lastPickupPhoto;

  List<ParcelEarning> earningList = const [];

  @override
  Future<ParcelOffer?> currentOffer() async {
    calls.add('parcel-offers/current');
    return offer();
  }

  @override
  Future<CourierParcel> acceptOffer(String offerId) async {
    calls.add('accept $offerId');
    return accept();
  }

  @override
  Future<void> declineOffer(String offerId, String reason) async {
    calls.add('decline $offerId $reason');
    return decline();
  }

  @override
  Future<CourierParcel?> current() async {
    calls.add('parcels/current');
    return active();
  }

  Future<CourierParcel> _step(String name) async {
    calls.add(name);
    if (steps.isEmpty) {
      throw StateError('no answer queued for $name');
    }
    return steps.removeFirst()();
  }

  @override
  Future<CourierParcel> arrivedAtPickup(String id) =>
      _step('arrived-at-pickup');

  @override
  Future<CourierParcel> pickedUp(
    String id, {
    required String code,
    required String photoKey,
  }) {
    lastPickupPhoto = photoKey;
    return _step('picked-up $code');
  }

  @override
  Future<CourierParcel> refuse(
    String id, {
    required RefusalReason reason,
    String? photoKey,
  }) {
    lastRefusal = (reason: reason, photoKey: photoKey);
    return _step('refuse ${refusalApiValue(reason)}');
  }

  @override
  Future<CourierParcel> arrivedAtDropoff(String id) =>
      _step('arrived-at-dropoff');

  @override
  Future<CourierParcel> deliver(String id, String code) =>
      _step('deliver $code');

  @override
  Future<void> reportIssue(
    String id, {
    required ParcelIssueType type,
    String? note,
    String? photoKey,
  }) async => calls.add('issue ${type.apiValue}');

  @override
  Future<ListPage<ParcelEarning>> earnings({int page = 1}) async => ListPage(
    items: page == 1 ? earningList : const [],
    page: page,
    hasNext: false,
  );
}

const _place = ParcelPlace(
  latitude: 8.54,
  longitude: 39.27,
  addressText: 'Posta Bet road, shop 3',
  landmark: 'Next to the pharmacy',
  instructions: null,
  contactName: 'Hana Tesfaye',
  contactPhone: '+251911000001',
);

const _dropoff = ParcelPlace(
  latitude: 8.55,
  longitude: 39.28,
  addressText: 'Kebele 04, house 12',
  landmark: null,
  instructions: 'Call at the gate',
  contactName: 'Dawit Alemu',
  contactPhone: '+251911000002',
  recipientName: 'Dawit Alemu',
  recipientPhone: '+251911000002',
);

CourierParcel parcelOf({
  String id = 'p1',
  ParcelStatus status = ParcelStatus.courierAssigned,
  ParcelStep step = ParcelStep.goToPickup,
  ParcelSize size = ParcelSize.small,
  String description = 'Two books and a phone charger',
  DateTime? waitStartedAt,
  int freeWaitMin = 10,
}) => CourierParcel(
  id: id,
  shortCode: 'AS-4F7KQ',
  status: status,
  currentStep: step,
  size: size,
  description: description,
  pickup: _place,
  dropoff: _dropoff,
  distanceM: 3200,
  courierEarningSantim: 6400,
  pickupCodeAttemptsLeft: 5,
  deliveryCodeAttemptsLeft: 5,
  waitStartedAt: waitStartedAt,
  freeWaitMin: freeWaitMin,
);

ParcelOffer parcelOfferOf({String id = 'po1', int secondsLeft = 30}) =>
    ParcelOffer(
      id: id,
      parcelId: 'p1',
      shortCode: 'AS-4F7KQ',
      status: 'offered',
      expiresAt: DateTime.utc(2026, 12, 15, 9, 0, 30),
      secondsLeft: secondsLeft,
      size: ParcelSize.medium,
      pickup: const ParcelOfferArea(
        areaName: 'Central Adama',
        latitude: 8.54,
        longitude: 39.27,
      ),
      dropoff: const ParcelOfferArea(
        areaName: 'Bole',
        latitude: 8.56,
        longitude: 39.29,
      ),
      distanceToPickupM: 900,
      distanceM: 4100,
      courierEarningSantim: 7200,
    );

/// A 1 × 1 transparent PNG: small enough for the upload limit, and a real
/// image for `Image.memory`.
final tinyPng = Uint8List.fromList(const [
  0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, //
  0x49, 0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01, //
  0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89, 0x00, 0x00, 0x00, //
  0x0B, 0x49, 0x44, 0x41, 0x54, 0x78, 0xDA, 0x63, 0x60, 0x00, 0x02, 0x00, //
  0x00, 0x05, 0x00, 0x01, 0xE9, 0xFA, 0xDC, 0xD8, 0x00, 0x00, 0x00, 0x00, //
  0x49, 0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
]);

/// Encodes every photo to [tinyPng].
class TinyEncoder implements ImageEncoder {
  @override
  Future<Uint8List> jpeg(
    Uint8List input, {
    required int shortSide,
    required int quality,
  }) async => tinyPng;
}

/// Picks [tinyPng] from either source.
class TinyPicker implements PhotoPicker {
  final List<PhotoSource> picked = [];

  @override
  Future<PickedPhoto?> pick(PhotoSource source) async {
    picked.add(source);
    return PickedPhoto(tinyPng);
  }

  @override
  Future<PickedPhoto?> retrieveLost() async => null;
}
