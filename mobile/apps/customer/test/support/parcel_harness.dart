import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:customer/src/parcels/device_services.dart';

/// One `POST /parcels` call.
typedef CreateCall = ({
  String quoteId,
  ParcelPickupIn pickup,
  ParcelDropoffIn dropoff,
  String description,
  int declaredValueSantim,
  List<String> photoKeys,
  bool prohibitedConfirmed,
  String key,
});

/// [ParcelApi] with a fixed [configValue], queued quote/create answers (a
/// value or an [AppFailure]; the last repeats), [parcels] by id and
/// [history].
class FakeParcelApi implements ParcelApi {
  FakeParcelApi({
    Object? config,
    List<Object>? quotes,
    List<Object>? creates,
    Map<String, ParcelDetail>? parcels,
    this.history = const [],
  }) : configValue = config ?? const ParcelConfig(enabled: false),
       quotes = quotes ?? [parcelQuote()],
       creates = creates ?? [parcelDetail()],
       parcels = parcels ?? {};

  /// A [ParcelConfig] or an [AppFailure].
  Object configValue;
  final List<Object> quotes;
  final List<Object> creates;
  final Map<String, ParcelDetail> parcels;
  List<ParcelSummary> history;

  final List<({ParcelSize size})> quoteCalls = [];
  final List<CreateCall> createCalls = [];
  final List<({String id, String? reason})> cancels = [];
  int gets = 0;

  /// Thrown by [cancel] when set.
  AppFailure? cancelFailure;

  static T _next<T>(List<Object> answers, int i) {
    final a = answers[i < answers.length ? i : answers.length - 1];
    if (a is AppFailure) {
      throw a;
    }
    return a as T;
  }

  @override
  Future<ParcelConfig> config() async {
    final c = configValue;
    if (c is AppFailure) {
      throw c;
    }
    return c as ParcelConfig;
  }

  @override
  Future<ParcelQuote> quote({
    required ({double latitude, double longitude}) pickup,
    required ({double latitude, double longitude}) dropoff,
    required ParcelSize size,
  }) async {
    quoteCalls.add((size: size));
    return _next(quotes, quoteCalls.length - 1);
  }

  @override
  Future<ParcelDetail> create({
    required String quoteId,
    required ParcelPickupIn pickup,
    required ParcelDropoffIn dropoff,
    required String description,
    required int declaredValueSantim,
    required List<String> photoKeys,
    required bool prohibitedItemsConfirmed,
    required String idempotencyKey,
  }) async {
    createCalls.add((
      quoteId: quoteId,
      pickup: pickup,
      dropoff: dropoff,
      description: description,
      declaredValueSantim: declaredValueSantim,
      photoKeys: photoKeys,
      prohibitedConfirmed: prohibitedItemsConfirmed,
      key: idempotencyKey,
    ));
    return _next(creates, createCalls.length - 1);
  }

  @override
  Future<Paged<ParcelSummary>> list({int page = 1, int pageSize = 20}) async =>
      Paged(
        items: page == 1 ? history : const [],
        page: page,
        pageSize: pageSize,
        hasNext: false,
      );

  @override
  Future<ParcelDetail> get(String parcelId) async {
    gets++;
    final p = parcels[parcelId];
    if (p == null) {
      throw const ServerFailure(statusCode: 404, code: 'PARCEL_NOT_FOUND');
    }
    return p;
  }

  @override
  Future<ParcelDetail> cancel(String parcelId, {String? reason}) async {
    cancels.add((id: parcelId, reason: reason));
    final failure = cancelFailure;
    if (failure != null) {
      throw failure;
    }
    final cancelled = parcels[parcelId]!.copyWith(
      status: ParcelStatus.cancelled,
      cancellable: false,
    );
    parcels[parcelId] = cancelled;
    return cancelled;
  }
}

/// [UploadApi] that hands out `parcel/1.jpg`, `parcel/2.jpg`… and records
/// what was sent.
class FakeUploadApi implements UploadApi {
  final List<UploadPurpose> presigned = [];
  final List<String> confirmed = [];

  /// Throw here to fail the next PUTs.
  Future<void> Function() onPut = () async {};

  @override
  Future<PresignedUpload> presign({
    required UploadPurpose purpose,
    required String contentType,
    required int size,
  }) async {
    presigned.add(purpose);
    return PresignedUpload(
      uploadUrl: 'https://storage.test/${presigned.length}',
      objectKey: 'parcel/${presigned.length}.jpg',
      headers: const {'Content-Type': 'image/jpeg'},
      expiresIn: 600,
    );
  }

  @override
  Future<void> put(
    PresignedUpload target,
    List<int> bytes, {
    void Function(double progress)? onProgress,
    CancelToken? cancelToken,
  }) => onPut();

  @override
  Future<void> confirm(String objectKey) async => confirmed.add(objectKey);
}

class FakeContactPicker implements ContactPicker {
  ContactPick next = const ContactPickCancelled();
  int settingsOpened = 0;

  @override
  Future<ContactPick> pick() async => next;

  @override
  Future<void> openSettings() async => settingsOpened++;
}

class FakePhotoPicker implements PhotoPicker {
  Uint8List? next = Uint8List.fromList(List.filled(32, 7));

  @override
  Future<Uint8List?> pick(PhotoSource source) async => next;
}

/// Returns the input unchanged (a tiny valid PNG keeps `Image.memory` happy).
class FakeImageEncoder implements ImageEncoder {
  @override
  Future<Uint8List> jpeg(
    Uint8List input, {
    required int shortSide,
    required int quality,
  }) async => tinyPng;
}

class FakeSharer implements Sharer {
  final List<String> shared = [];
  bool succeeds = true;

  @override
  Future<bool> share(String text) async {
    shared.add(text);
    return succeeds;
  }
}

/// A 1 × 1 transparent PNG.
final Uint8List tinyPng = Uint8List.fromList(const [
  0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00, 0x00, 0x00, 0x0D, //
  0x49, 0x48, 0x44, 0x52, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00, 0x01,
  0x08, 0x06, 0x00, 0x00, 0x00, 0x1F, 0x15, 0xC4, 0x89, 0x00, 0x00, 0x00,
  0x0D, 0x49, 0x44, 0x41, 0x54, 0x78, 0x9C, 0x63, 0x00, 0x01, 0x00, 0x00,
  0x05, 0x00, 0x01, 0x0D, 0x0A, 0x2D, 0xB4, 0x00, 0x00, 0x00, 0x00, 0x49,
  0x45, 0x4E, 0x44, 0xAE, 0x42, 0x60, 0x82,
]);

const enabledConfig = ParcelConfig(
  enabled: true,
  cancellationFeeSantim: 3000,
  maxDeclaredValueSantim: 1000000,
  freeWaitMin: 10,
  sizes: {
    'envelope': ParcelSizeConfig(baseFeeSantim: 6000),
    'small': ParcelSizeConfig(baseFeeSantim: 8000),
    'medium': ParcelSizeConfig(baseFeeSantim: 12000),
    'large': ParcelSizeConfig(baseFeeSantim: 20000),
  },
);

ParcelQuote parcelQuote({String id = 'pq1', int total = 12000}) => ParcelQuote(
  quoteId: id,
  expiresAt: DateTime.utc(2027),
  size: ParcelSize.small,
  distanceM: 3200,
  baseFeeSantim: 8000,
  distanceFeeSantim: total - 8000,
  totalSantim: total,
  settingsVersion: 1,
  eligibleVehicleTypes: const [VehicleType.motorbike, VehicleType.bicycle],
);

ParcelStatusChange parcelChange(ParcelStatus to, DateTime at) =>
    ParcelStatusChange(
      toStatus: to,
      actorRole: ActorRole.system,
      createdAt: at,
    );

ParcelDetail parcelDetail({
  String id = 'p1',
  ParcelStatus status = ParcelStatus.pendingPayment,
  List<ParcelStatusChange>? history,
  int total = 12000,
  String? pickupCode,
  String? returnCode,
  String? testDeliveryCode,
  int? cancellationFee,
  RefusalReason? refusalReason,
  OrderCourier? courier,
  String? trackingUrl,
  DateTime? waitingSince,
  String? pickupPhotoUrl,
  bool? cancellable,
  int? cancelFee,
  int? refund,
}) => ParcelDetail(
  id: id,
  shortCode: 'AS-4F7KQ',
  status: status,
  size: ParcelSize.small,
  pickup: const ParcelLocation(
    latitude: 8.54,
    longitude: 39.27,
    addressText: 'Kebele 04',
    landmark: 'Near Adama University main gate',
    contactName: 'Hana Tesfaye',
    contactPhone: '+251911223344',
  ),
  dropoff: const ParcelLocation(
    latitude: 8.55,
    longitude: 39.28,
    addressText: 'Kebele 10',
    landmark: 'Opposite the Total station',
    contactName: 'Abebe Kebede',
    contactPhone: '+251922334455',
    recipientName: 'Abebe Kebede',
    recipientPhone: '+251922334455',
  ),
  description: 'Two books',
  declaredValueSantim: 50000,
  distanceM: 3200,
  baseFeeSantim: 8000,
  distanceFeeSantim: total - 8000,
  totalSantim: total,
  createdAt: DateTime.utc(2026, 12, 15, 8),
  updatedAt: DateTime.utc(2026, 12, 15, 8),
  history:
      history ??
      [
        ParcelStatusChange(
          toStatus: ParcelStatus.pendingPayment,
          actorRole: ActorRole.customer,
          createdAt: DateTime.utc(2026, 12, 15, 8),
        ),
      ],
  pickupCode: pickupCode,
  returnCode: returnCode,
  testDeliveryCode: testDeliveryCode,
  cancellationFeeSantim: cancellationFee,
  refusalReason: refusalReason,
  courier: courier,
  trackingUrl: trackingUrl,
  waitingSince: waitingSince,
  pickupPhotoUrl: pickupPhotoUrl,
  cancellable: cancellable,
  cancelFeeSantim: cancelFee,
  refundSantim: refund,
);

ParcelSummary parcelSummary({
  String id = 'p1',
  ParcelStatus status = ParcelStatus.onTheWay,
  DateTime? createdAt,
}) => ParcelSummary(
  id: id,
  shortCode: 'AS-4F7KQ',
  status: status,
  size: ParcelSize.small,
  pickupAddressText: 'Kebele 04',
  dropoffAddressText: 'Kebele 10',
  recipientName: 'Abebe Kebede',
  totalSantim: 12000,
  createdAt: createdAt ?? DateTime.utc(2026, 12, 15, 8),
);

const courierAbel = OrderCourier(
  fullName: 'Abel Girma',
  vehicleType: VehicleType.motorbike,
  ratingAvg: 4.8,
  ratingCount: 31,
  phone: '+251933445566',
  latitude: 8.545,
  longitude: 39.272,
);
