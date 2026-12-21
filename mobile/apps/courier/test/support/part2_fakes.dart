import 'dart:async';
import 'dart:collection';

import 'package:core/core.dart';
import 'package:courier/src/delivery/delivery_models.dart';
import 'package:courier/src/delivery/navigation.dart';
import 'package:courier/src/delivery/part2_common.dart';
import 'package:courier/src/offers/offer_screen.dart';
import 'package:courier/src/parcels/parcel_api.dart';
import 'package:courier/src/part2_api.dart';
import 'package:courier/src/part2_routes.dart';
import 'package:courier/src/providers.dart';
import 'package:courier/src/push/offer_alert.dart';
import 'package:courier/src/shift/shift_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'parcel_fakes.dart';

const part2User = AuthUser(
  id: 'u1',
  phone: '+251911000012',
  phoneVerified: true,
  role: UserRole.courier,
  status: UserStatus.active,
  fullName: 'Abebe Kebede',
);

/// A session fixed at [initial].
class FixedSession extends SessionController {
  FixedSession(this.initial);

  final SessionState initial;

  @override
  SessionState build() => initial;
}

CourierProfile approvedProfile({bool isOnline = true}) => CourierProfile(
  id: 'c1',
  fullName: 'Abebe Kebede',
  nationalIdNumber: null,
  vehicleType: VehicleType.motorbike,
  plateNumber: 'AA 3 12345',
  status: CourierStatus.approved,
  rejectionReason: null,
  isOnline: isOnline,
  ratingAvg: null,
  ratingCount: 0,
  requiredDocuments: const [],
  documents: const [],
  createdAt: DateTime.utc(2026, 12),
  updatedAt: DateTime.utc(2026, 12),
);

/// The profile, fixed; [setOnlineValue] changes it like a server answer.
class FixedProfile extends CourierProfileController {
  FixedProfile(this.profile);

  CourierProfile profile;

  @override
  Future<CourierProfile?> build() async => profile;

  void setOnlineValue(bool online) {
    profile = profile.copyWith(isOnline: online);
    state = AsyncData(profile);
  }

  @override
  Future<void> refresh() async {}
}

/// Part 1's shift controller without tracking; counts [refresh] calls.
class CountingShift extends ShiftController {
  int refreshes = 0;

  @override
  ShiftState build() => const ShiftState();

  @override
  Future<void> refresh() async => refreshes++;
}

class FakeAlert implements OfferAlert {
  final List<String> rings = [];
  int stops = 0;

  /// Device-clock end of the last ring.
  DateTime? until;

  @override
  Future<void> ring({
    required String shortCode,
    required DateTime until,
    required CourierLocalizations strings,
  }) async {
    rings.add(shortCode);
    this.until = until;
  }

  @override
  Future<void> stop() async => stops++;
}

class FakeLauncher implements MapLauncher {
  final List<({double latitude, double longitude, String label})> opened = [];
  bool result = true;

  @override
  Future<bool> directionsTo({
    required double latitude,
    required double longitude,
    required String label,
  }) async {
    opened.add((latitude: latitude, longitude: longitude, label: label));
    return result;
  }
}

/// An answer: a value, or a failure to throw. A [Completer] holds the call
/// open (to see the in-flight state).
typedef Answer<T> = FutureOr<T> Function();

ServerFailure serverFailure(
  String code, {
  int status = 409,
  Map<String, Object?> details = const {},
}) => ServerFailure(statusCode: status, code: code, details: details);

/// [DeliveryApi] with queued or fixed answers; records every call.
class FakeDeliveryApi implements DeliveryApi {
  final List<String> calls = [];

  /// Answers of `currentOffer`, in order; the last one repeats.
  final Queue<Answer<Offer?>> offers = Queue();
  Answer<Offer?> offer = () => null;

  /// Answers of `currentDelivery`; the last one repeats.
  Answer<Delivery?> current = () => null;

  /// The answer of the next step call (any step), then [stepAfter].
  final Queue<Answer<Delivery>> steps = Queue();
  Answer<Delivery> accept = () => throw UnimplementedError();
  Answer<void> decline = () {};
  Answer<void> issue = () {};
  Map<String, Object?>? lastIssue;

  EarningsRange earningsRange = const EarningsRange(
    days: [],
    pendingPayoutSantim: 0,
  );
  ({DateTime from, DateTime to})? earningsAsked;
  List<PastDelivery> past = const [];
  List<Payout> payoutList = const [];

  /// The payout account; set by [putPayoutAccount]. Entered by default, so
  /// the application can be submitted.
  PayoutAccount? account = payoutAccountOf();

  @override
  Future<Offer?> currentOffer() async {
    calls.add('offers/current');
    final next = offers.length > 1 ? offers.removeFirst() : null;
    return (next ?? (offers.isEmpty ? offer : offers.first))();
  }

  @override
  Future<Delivery> acceptOffer(String offerId) async {
    calls.add('accept $offerId');
    return accept();
  }

  @override
  Future<void> declineOffer(String offerId, String reason) async {
    calls.add('decline $offerId $reason');
    return decline();
  }

  @override
  Future<Delivery?> currentDelivery() async {
    calls.add('deliveries/current');
    return current();
  }

  Future<Delivery> _step(String name) async {
    calls.add(name);
    if (steps.isEmpty) {
      throw StateError('no answer queued for $name');
    }
    return steps.removeFirst()();
  }

  @override
  Future<Delivery> arrivedAtMerchant(String orderId) =>
      _step('arrived-at-merchant');

  @override
  Future<Delivery> pickedUp(String orderId) => _step('picked-up');

  @override
  Future<Delivery> arrivedAtCustomer(String orderId) =>
      _step('arrived-at-customer');

  @override
  Future<Delivery> deliver(String orderId, String code) =>
      _step('deliver $code');

  @override
  Future<void> reportIssue(
    String orderId, {
    required IssueType type,
    String? note,
    String? photoKey,
  }) async {
    calls.add('issue');
    lastIssue = {'type': type.apiValue, 'note': note, 'photo_key': photoKey};
    return issue();
  }

  @override
  Future<EarningsRange> earnings(DateTime from, DateTime to) async {
    earningsAsked = (from: from, to: to);
    return earningsRange;
  }

  @override
  Future<ListPage<PastDelivery>> deliveries({int page = 1}) async =>
      ListPage(items: page == 1 ? past : const [], page: page, hasNext: false);

  @override
  Future<ListPage<Payout>> payouts({int page = 1}) async => ListPage(
    items: page == 1 ? payoutList : const [],
    page: page,
    hasNext: false,
  );

  @override
  Future<PayoutAccount?> payoutAccount() async {
    calls.add('payout-account');
    return account;
  }

  @override
  Future<PayoutAccount> putPayoutAccount({
    required PayoutMethod method,
    required String accountHolderName,
    String? bankName,
    String? accountNumber,
    String? telebirrPhone,
  }) async {
    calls.add(
      'put payout-account:${method.name}:$accountHolderName'
      ':$bankName:$accountNumber:$telebirrPhone',
    );
    return account = PayoutAccount(
      method: method,
      accountHolderName: accountHolderName,
      bankName: bankName,
      accountNumber: accountNumber,
      telebirrPhone: telebirrPhone,
      updatedAt: DateTime.utc(2026, 12, 15),
    );
  }
}

PayoutAccount payoutAccountOf() => PayoutAccount(
  method: PayoutMethod.telebirr,
  accountHolderName: 'Abebe Kebede',
  bankName: null,
  accountNumber: null,
  telebirrPhone: '+251911223344',
  updatedAt: DateTime.utc(2026, 12, 15),
);

Offer offerOf({
  String id = 'o1',
  String code = 'AD-7K3Q9',
  int secondsLeft = 30,
  DateTime? expiresAt,
}) => Offer(
  id: id,
  orderId: 'order-$id',
  shortCode: code,
  status: 'offered',
  expiresAt: expiresAt ?? DateTime.utc(2026, 12, 15, 9, 0, 30),
  secondsLeft: secondsLeft,
  merchant: const OfferMerchant(
    id: 'm1',
    name: 'Adama Burger House',
    addressText: 'Posta Bet road',
    latitude: 8.54,
    longitude: 39.27,
  ),
  dropOff: const MapPoint(latitude: 8.55, longitude: 39.28),
  distanceToMerchantM: 1200,
  deliveryDistanceM: 3430,
  courierEarningSantim: 4500,
  itemCount: 3,
);

Delivery deliveryOf({
  String orderId = 'order-o1',
  OrderStatus status = OrderStatus.preparing,
  DateTime? arrivedAtMerchant,
  DateTime? arrivedAtCustomer,
  int attemptsLeft = 5,
  DeliveryStep? step,
}) => Delivery(
  orderId: orderId,
  shortCode: 'AD-7K3Q9',
  status: status,
  merchant: const DeliveryMerchant(
    id: 'm1',
    name: 'Adama Burger House',
    phone: '+251221110000',
    addressText: 'Posta Bet road',
    latitude: 8.54,
    longitude: 39.27,
  ),
  dropOff: const DropOff(
    latitude: 8.55,
    longitude: 39.28,
    addressText: 'Kebele 04, house 12',
    landmark: 'Near the blue mosque',
    instructions: null,
  ),
  customerPhone:
      status == OrderStatus.pickedUp || status == OrderStatus.onTheWay
      ? '+251911223344'
      : null,
  items: const [
    DeliveryItem(
      productName: 'Shiro',
      quantity: 2,
      options: ['Extra injera'],
      note: null,
    ),
  ],
  deliveryDistanceM: 3430,
  courierEarningSantim: 4500,
  prepMinutes: 20,
  arrivedAtMerchantAt: arrivedAtMerchant,
  arrivedAtCustomerAt: arrivedAtCustomer,
  otpAttemptsLeft: attemptsLeft,
  currentStep: step,
);

final t0 = DateTime.utc(2026, 12, 15, 9);

const part2Config = AppConfig(
  flavor: Flavor.dev,
  appName: 'AdamaGo Courier Test',
  roleHint: RoleHint.courier,
  apiBaseUrl: 'http://localhost/api/v1',
  wsUrl: 'ws://localhost/ws',
);

/// Containers made by a [part2Test], disposed when its body ends (before
/// the test checks for pending timers, such as the 10 s offer poll).
final _containers = <ProviderContainer>[];

ProviderContainer part2Container(List<Override> overrides) {
  final c = ProviderContainer(overrides: overrides);
  _containers.add(c);
  return c;
}

/// [testWidgets] that disposes its [part2Container]s at the end.
void part2Test(String description, WidgetTesterCallback body) {
  testWidgets(description, (tester) async {
    try {
      await body(tester);
    } finally {
      for (final c in _containers) {
        c.dispose();
      }
      _containers.clear();
      await tester.pump();
    }
  });
}

/// Everything part 2 depends on, faked.
Future<List<Override>> part2Overrides({
  required FakeDeliveryApi api,
  FakeCourierParcelApi? parcels,
  FakeAlert? alert,
  FakeLauncher? launcher,
  CountingShift? shift,
  FixedProfile? profile,
  Stream<RealtimeEvent>? events,
  DateTime Function()? clock,
  SessionState session = const SignedIn(part2User),
  List<Override> extra = const [],
}) async {
  SharedPreferences.setMockInitialValues({'settings.language': 'en'});
  final prefs = await SharedPreferences.getInstance();
  return [
    sharedPreferencesProvider.overrideWithValue(prefs),
    appConfigProvider.overrideWithValue(part2Config),
    sessionProvider.overrideWith(() => FixedSession(session)),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    realtimeEventsProvider.overrideWith(
      (ref) => events ?? const Stream.empty(),
    ),
    realtimeStatusProvider.overrideWith(
      (ref) => Stream.value(RealtimeStatus.connected),
    ),
    deliveryApiProvider.overrideWithValue(api),
    courierParcelApiProvider.overrideWithValue(
      parcels ?? FakeCourierParcelApi(),
    ),
    offerAlertProvider.overrideWithValue(alert ?? FakeAlert()),
    mapLauncherProvider.overrideWithValue(launcher ?? FakeLauncher()),
    shiftProvider.overrideWith(() => shift ?? CountingShift()),
    courierProfileProvider.overrideWith(
      () => profile ?? FixedProfile(approvedProfile()),
    ),
    wakeLockProvider.overrideWithValue(({required bool on}) {}),
    clockProvider.overrideWithValue(clock ?? () => t0),
    ...extra,
  ];
}

/// Pumps the part 2 routes at [location] (360 × 800), with a home at `/`.
Future<GoRouter> pumpPart2(
  WidgetTester tester,
  String location,
  List<Override> overrides,
) async {
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final router = GoRouter(
    initialLocation: location,
    routes: [
      GoRoute(path: '/', builder: (_, _) => const Text('home')),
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
  await tester.pump();
  await tester.pump();
  return router;
}

/// Whether the [AgButton] with [key] can be pressed.
bool enabled(WidgetTester tester, Key key) {
  final button = tester.widget<AgButton>(find.byKey(key));
  return button.onPressed != null && !button.loading;
}
