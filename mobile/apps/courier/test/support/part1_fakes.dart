import 'dart:async';
import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:courier/src/location/location_tracker.dart';
import 'package:courier/src/location/permissions.dart';
import 'package:courier/src/onboarding/image_pipeline.dart';
import 'package:courier/src/parcels/parcel_api.dart';
import 'package:courier/src/part2_api.dart';
import 'package:courier/src/part2_routes.dart';
import 'package:courier/src/providers.dart';
import 'package:courier/src/routes.dart';
import 'package:courier/src/shift/shift_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'parcel_fakes.dart' show FakeCourierParcelApi;
import 'part2_fakes.dart' show FakeDeliveryApi;

const courierUser = AuthUser(
  id: 'u1',
  phone: '+251911000012',
  phoneVerified: true,
  role: UserRole.courier,
  status: UserStatus.active,
  fullName: 'Abebe Kebede',
);

/// A session fixed at [initial]; no storage, no network.
class FakeSession extends SessionController {
  FakeSession(this.initial);

  final SessionState initial;
  int signOuts = 0;

  @override
  SessionState build() => initial;

  @override
  Future<void> signOut() async {
    signOuts++;
    state = const SignedOut();
  }
}

CourierProfile courierProfile({
  CourierStatus status = CourierStatus.approved,
  bool isOnline = false,
  VehicleType vehicle = VehicleType.motorbike,
  String? rejectionReason,
  List<CourierDocumentType> uploaded = const [],
}) => CourierProfile(
  id: 'c1',
  fullName: 'Abebe Kebede',
  nationalIdNumber: 'AA123456',
  vehicleType: vehicle,
  plateNumber: vehicle.isMotor ? 'AA 3 12345' : null,
  status: status,
  rejectionReason: rejectionReason,
  isOnline: isOnline,
  ratingAvg: null,
  ratingCount: 0,
  requiredDocuments: [
    CourierDocumentType.idCard,
    CourierDocumentType.photo,
    if (vehicle.isMotor) CourierDocumentType.drivingLicense,
  ],
  documents: [
    for (final t in uploaded)
      CourierDocument(
        id: 'd-${t.name}',
        type: t,
        status: CourierDocumentStatus.pending,
        createdAt: DateTime.utc(2026, 12, 15),
      ),
  ],
  createdAt: DateTime.utc(2026, 12, 1),
  updatedAt: DateTime.utc(2026, 12, 1),
);

CourierShift shiftOf(CourierProfile p, {String? activeOrderId}) => CourierShift(
  status: p.status,
  isOnline: p.isOnline,
  lastLocationAt: null,
  dispatchable: false,
  activeOrderId: activeOrderId,
);

/// [CourierApi] backed by [profile]; records calls. Set [failNext] to make
/// the next call throw.
class FakeCourierApi implements CourierApi {
  FakeCourierApi([this.profile]);

  CourierProfile? profile;
  AppFailure? failNext;
  final List<String> calls = [];
  final List<({double lat, double lng, DateTime at})> locations = [];
  String? activeOrderId;
  CourierEarnings earnings = const CourierEarnings(
    totals: EarningsTotals(
      orderCount: 3,
      grossSantim: 45000,
      commissionSantim: 0,
      refundsSantim: 0,
      adjustmentsSantim: 0,
      netSantim: 45000,
      payoutsSantim: 0,
    ),
    pendingPayoutSantim: 120000,
  );

  void _maybeFail() {
    final f = failNext;
    if (f != null) {
      failNext = null;
      throw f;
    }
  }

  @override
  Future<CourierProfile?> me() async {
    calls.add('me');
    _maybeFail();
    return profile;
  }

  @override
  Future<CourierProfile> create({
    required String fullName,
    required VehicleType vehicleType,
    String? nationalIdNumber,
    String? plateNumber,
    String? insurancePolicyNumber,
    DateTime? insuranceExpiresOn,
  }) async {
    calls.add(
      'create:$fullName:${vehicleType.name}:$plateNumber'
      ':$insurancePolicyNumber:${CourierApi.dateValue(insuranceExpiresOn)}',
    );
    _maybeFail();
    return profile =
        courierProfile(
          status: CourierStatus.draft,
          vehicle: vehicleType,
        ).copyWith(
          fullName: fullName,
          plateNumber: plateNumber,
          insurancePolicyNumber: insurancePolicyNumber,
          insuranceExpiresOn: insuranceExpiresOn,
        );
  }

  @override
  Future<CourierProfile> update({
    required String fullName,
    required VehicleType vehicleType,
    required String? nationalIdNumber,
    required String? plateNumber,
    String? insurancePolicyNumber,
    DateTime? insuranceExpiresOn,
  }) async {
    calls.add('update:$fullName');
    _maybeFail();
    return profile = profile!.copyWith(
      fullName: fullName,
      vehicleType: vehicleType,
    );
  }

  @override
  Future<CourierDocument> addDocument({
    required CourierDocumentType type,
    required String objectKey,
  }) async {
    calls.add('addDocument:${type.name}:$objectKey');
    _maybeFail();
    final doc = CourierDocument(
      id: 'd-$objectKey',
      type: type,
      status: CourierDocumentStatus.pending,
      createdAt: DateTime.utc(2026, 12, 15),
    );
    final p = profile;
    if (p != null) {
      profile = p.copyWith(documents: [...p.documents, doc]);
    }
    return doc;
  }

  @override
  Future<CourierProfile> submit() async {
    calls.add('submit');
    _maybeFail();
    return profile = profile!.copyWith(status: CourierStatus.submitted);
  }

  @override
  Future<CourierShift> goOnline() async {
    calls.add('online');
    _maybeFail();
    profile = profile!.copyWith(isOnline: true);
    return shiftOf(profile!, activeOrderId: activeOrderId);
  }

  @override
  Future<CourierShift> goOffline() async {
    calls.add('offline');
    _maybeFail();
    profile = profile!.copyWith(isOnline: false);
    return shiftOf(profile!);
  }

  @override
  Future<LocationReceipt> sendLocation({
    required double latitude,
    required double longitude,
    required double accuracyM,
    required DateTime recordedAt,
  }) async {
    calls.add('location');
    _maybeFail();
    locations.add((lat: latitude, lng: longitude, at: recordedAt));
    return LocationReceipt(
      accepted: true,
      ignoredReason: null,
      lastLocationAt: recordedAt,
    );
  }

  @override
  Future<String?> currentDeliveryOrderId() async => activeOrderId;

  @override
  Future<CourierEarnings> earningsForDay(DateTime day) async {
    calls.add('earnings:${day.toIso8601String().substring(0, 10)}');
    return earnings;
  }
}

/// [UploadApi] that records each step. [failPutTimes] PUTs fail with no
/// connection before one succeeds.
class FakeUploadApi implements UploadApi {
  int presigns = 0;
  int failPutTimes = 0;
  final List<int> putSizes = [];
  final List<String> confirmed = [];

  @override
  Future<PresignedUpload> presign({
    required UploadPurpose purpose,
    required String contentType,
    required int size,
  }) async {
    presigns++;
    return PresignedUpload(
      uploadUrl: 'https://storage.test/put/$presigns',
      objectKey: 'courier_doc/key$presigns.jpg',
      headers: {'Content-Type': contentType},
      expiresIn: 300,
    );
  }

  @override
  Future<void> put(
    PresignedUpload target,
    List<int> bytes, {
    void Function(double progress)? onProgress,
    CancelToken? cancelToken,
  }) async {
    putSizes.add(bytes.length);
    onProgress?.call(0.5);
    if (failPutTimes > 0) {
      failPutTimes--;
      throw const NoConnectionFailure();
    }
    onProgress?.call(1);
  }

  @override
  Future<void> confirm(String objectKey) async => confirmed.add(objectKey);
}

/// Every permission already granted, unless set in [answers].
class FakePermissionGateway implements PermissionGateway {
  FakePermissionGateway([Map<PermissionStep, PermissionAnswer>? answers])
    : answers = {...?answers};

  final Map<PermissionStep, PermissionAnswer> answers;

  /// What [request] turns each step into.
  final Map<PermissionStep, PermissionAnswer> onRequest = {};
  final List<PermissionStep> requested = [];

  @override
  Future<PermissionAnswer> check(PermissionStep step) async =>
      answers[step] ?? PermissionAnswer.granted;

  @override
  Future<PermissionAnswer> request(PermissionStep step) async {
    requested.add(step);
    return answers[step] = onRequest[step] ?? PermissionAnswer.granted;
  }

  @override
  Future<void> openSettings(PermissionAnswer answer) async {}
}

/// A [FixSource] whose stream the test drives with [emit].
class FakeFixSource implements FixSource {
  final _controller = StreamController<Fix>.broadcast();
  final List<TrackingMode> watched = [];
  Fix? nextCurrent;
  int currentCalls = 0;

  void emit(Fix fix) => _controller.add(fix);

  @override
  Stream<Fix> watch(TrackingMode mode, TrackingNotice notice) {
    watched.add(mode);
    return _controller.stream;
  }

  @override
  Future<Fix?> current(TrackingMode mode) async {
    currentCalls++;
    return nextCurrent;
  }
}

/// Encodes to [sizes] bytes, one size per call (the last repeats).
class FakeEncoder implements ImageEncoder {
  FakeEncoder(this.sizes);

  final List<int> sizes;
  final List<({int shortSide, int quality})> calls = [];

  @override
  Future<Uint8List> jpeg(
    Uint8List input, {
    required int shortSide,
    required int quality,
  }) async {
    calls.add((shortSide: shortSide, quality: quality));
    final size =
        sizes[calls.length - 1 < sizes.length
            ? calls.length - 1
            : sizes.length - 1];
    return Uint8List(size);
  }
}

class FakePhotoPicker implements PhotoPicker {
  PickedPhoto? photo = PickedPhoto(Uint8List(4 * 1000 * 1000));
  final List<PhotoSource> picked = [];

  @override
  Future<PickedPhoto?> pick(PhotoSource source) async {
    picked.add(source);
    return photo;
  }

  @override
  Future<PickedPhoto?> retrieveLost() async => null;
}

/// Overrides every courier dependency with a fake.
Future<List<Override>> courierOverrides({
  required FakeCourierApi api,
  FakeUploadApi? uploads,
  FakePermissionGateway? permissions,
  FakeFixSource? fixes,
  FakePhotoPicker? picker,
  FakeEncoder? encoder,
  FakeDeliveryApi? deliveries,
  SessionState session = const SignedIn(courierUser),
  DateTime? now,
  DateTime Function()? clock,
}) async {
  SharedPreferences.setMockInitialValues({'settings.language': 'en'});
  final prefs = await SharedPreferences.getInstance();
  return [
    sharedPreferencesProvider.overrideWithValue(prefs),
    sessionProvider.overrideWith(() => FakeSession(session)),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    realtimeEventsProvider.overrideWith((ref) => const Stream.empty()),
    realtimeStatusProvider.overrideWith(
      (ref) => Stream.value(RealtimeStatus.connected),
    ),
    courierApiProvider.overrideWithValue(api),
    deliveryApiProvider.overrideWithValue(deliveries ?? FakeDeliveryApi()),
    courierParcelApiProvider.overrideWithValue(FakeCourierParcelApi()),
    uploadApiProvider.overrideWithValue(uploads ?? FakeUploadApi()),
    permissionGatewayProvider.overrideWithValue(
      permissions ?? FakePermissionGateway(),
    ),
    fixSourceProvider.overrideWithValue(fixes ?? FakeFixSource()),
    photoPickerProvider.overrideWithValue(picker ?? FakePhotoPicker()),
    imageEncoderProvider.overrideWithValue(encoder ?? FakeEncoder([900000])),
    if (clock != null)
      clockProvider.overrideWithValue(clock)
    else if (now != null)
      clockProvider.overrideWithValue(() => now),
  ];
}

/// Pumps [home] at `/` (360 × 800) in the AdamaGo theme with [overrides],
/// under a GoRouter with the courier routes, as in the app.
Future<void> pumpCourier(
  WidgetTester tester,
  Widget home,
  List<Override> overrides,
) async {
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final router = GoRouter(
    routes: [
      GoRoute(path: '/', builder: (_, _) => home),
      GoRoute(path: '/add-phone', builder: (_, _) => const Text('add phone')),
      ...courierRoutes,
      ...part2Routes,
    ],
  );
  addTearDown(router.dispose);
  await tester.pumpWidget(
    ProviderScope(
      overrides: overrides,
      child: MaterialApp.router(
        theme: adamaGoThemes(AppLanguage.en).light,
        locale: const Locale('en'),
        supportedLocales: supportedLocales,
        localizationsDelegates: localizationsDelegates,
        routerConfig: router,
      ),
    ),
  );
  await tester.pumpAndSettle();
}
