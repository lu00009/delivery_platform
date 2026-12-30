import 'package:core/core.dart';
import 'package:customer/src/payment/pending_payment.dart';
import 'package:customer/src/providers.dart';
import 'package:customer/src/routes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'harness.dart';
import 'parcel_harness.dart';

/// One `POST /checkout/place` call.
typedef PlaceCall = ({String quoteId, PaymentMethod method, String key});

/// [CheckoutApi] that answers from queues: each quote/place call takes the
/// next answer (the last one repeats). An answer is a value or an
/// [AppFailure] to throw.
class FakeCheckoutApi implements CheckoutApi {
  FakeCheckoutApi({required this.quotes, List<Object>? places})
    : places = places ?? [placed()];

  final List<Object> quotes;
  final List<Object> places;
  final List<({String addressId, String? promo})> quoteCalls = [];
  final List<PlaceCall> placeCalls = [];

  /// Completes place calls; replace to hold one in flight.
  Future<void> Function() placeGate = () async {};

  static T _next<T>(List<Object> answers, int call) {
    final a = answers[call < answers.length ? call : answers.length - 1];
    if (a is AppFailure) {
      throw a;
    }
    return a as T;
  }

  @override
  Future<Quote> quote({required String addressId, String? promoCode}) async {
    quoteCalls.add((addressId: addressId, promo: promoCode));
    return _next<Quote>(quotes, quoteCalls.length - 1);
  }

  @override
  Future<PlacedCheckout> place({
    required String quoteId,
    required PaymentMethod method,
    required String idempotencyKey,
  }) async {
    placeCalls.add((quoteId: quoteId, method: method, key: idempotencyKey));
    final call = placeCalls.length - 1;
    await placeGate();
    return _next<PlacedCheckout>(places, call);
  }
}

/// [PaymentApi]: [initiate] answers from [sessions]; each status poll
/// takes the next of [statuses] (the last repeats).
class FakePaymentApi implements PaymentApi {
  FakePaymentApi({List<Object>? sessions, List<Object>? statuses})
    : sessions = sessions ?? [paymentSession()],
      statuses = statuses ?? [paymentState(PaymentStatus.pending)];

  final List<Object> sessions;
  final List<Object> statuses;
  final List<({String group, String key})> initiateCalls = [];
  int polls = 0;

  @override
  Future<PaymentSession> initiate({
    required String checkoutGroupId,
    required String idempotencyKey,
  }) async {
    initiateCalls.add((group: checkoutGroupId, key: idempotencyKey));
    return FakeCheckoutApi._next(sessions, initiateCalls.length - 1);
  }

  /// Parcel payments, recorded apart from [initiateCalls].
  final List<({String parcel, String key})> parcelInitiateCalls = [];

  @override
  Future<PaymentSession> initiateParcel({
    required String parcelId,
    required String idempotencyKey,
  }) async {
    parcelInitiateCalls.add((parcel: parcelId, key: idempotencyKey));
    return FakeCheckoutApi._next(sessions, parcelInitiateCalls.length - 1);
  }

  @override
  Future<PaymentState> status(String paymentId) async {
    polls++;
    return FakeCheckoutApi._next(statuses, polls - 1);
  }
}

/// [ZoneApi]: inside unless [outside] says otherwise.
class FakeZoneApi implements ZoneApi {
  FakeZoneApi({this.outside});

  bool Function(double latitude, double longitude)? outside;
  final List<GeoPoint> checks = [];

  @override
  Future<bool> isServed({
    required double latitude,
    required double longitude,
  }) async {
    checks.add(GeoPoint(latitude, longitude));
    return !(outside?.call(latitude, longitude) ?? false);
  }
}

class FakePaymentLauncher implements PaymentLauncher {
  final List<({Uri url, bool external})> opened = [];

  @override
  Future<bool> open(Uri url, {required bool external}) async {
    opened.add((url: url, external: external));
    return true;
  }
}

QuoteGroup quoteGroup(
  String merchant, {
  int subtotal = 24000,
  int delivery = 3000,
  int service = 500,
  int discount = 0,
}) => QuoteGroup(
  merchantId: 'm-$merchant',
  merchantName: merchant,
  distanceM: 1800,
  subtotalSantim: subtotal,
  deliveryFeeSantim: delivery,
  serviceFeeSantim: service,
  discountSantim: discount,
  totalSantim: subtotal + delivery + service - discount,
);

/// A quote over [groups], expiring 10 minutes after [now].
Quote quoteOf(
  String id,
  List<QuoteGroup> groups, {
  String? promo,
  DateTime? now,
}) {
  int sum(int Function(QuoteGroup) f) => groups.fold(0, (s, g) => s + f(g));
  return Quote(
    quoteId: id,
    expiresAt: (now ?? testNow).add(const Duration(minutes: 10)),
    addressId: 'a1',
    promoCode: promo,
    groups: groups,
    subtotalSantim: sum((g) => g.subtotalSantim),
    deliveryFeeSantim: sum((g) => g.deliveryFeeSantim),
    serviceFeeSantim: sum((g) => g.serviceFeeSantim),
    discountSantim: sum((g) => g.discountSantim),
    totalSantim: sum((g) => g.totalSantim),
  );
}

PlacedCheckout placed({String group = 'g1', int total = 27500}) =>
    PlacedCheckout(
      checkoutGroupId: group,
      paymentMethod: PaymentMethod.chapa,
      totalSantim: total,
      createdAt: testNow,
    );

PaymentSession paymentSession({
  String id = 'pay1',
  String group = 'g1',
  PaymentProviderName provider = PaymentProviderName.chapa,
}) => PaymentSession(
  paymentId: id,
  checkoutGroupId: group,
  provider: provider,
  status: PaymentStatus.initiated,
  amountSantim: 27500,
  checkoutUrl: 'https://checkout.example/$id',
);

PaymentState paymentState(
  PaymentStatus status, {
  String id = 'pay1',
  String group = 'g1',
}) => PaymentState(
  paymentId: id,
  checkoutGroupId: group,
  status: status,
  isFinal: status != PaymentStatus.initiated && status != PaymentStatus.pending,
  amountSantim: 27500,
  paidAt: status == PaymentStatus.succeeded ? testNow : null,
);

final DateTime testNow = DateTime.utc(2026, 12, 14, 9);

const testConfig = AppConfig(
  flavor: Flavor.dev,
  appName: 'AdamaGo Test',
  roleHint: RoleHint.customer,
  apiBaseUrl: 'http://localhost/api/v1',
  wsUrl: 'ws://localhost/ws',
);

/// The fakes of one router test, reachable after pumping.
class CheckoutFakes {
  CheckoutFakes({
    FakeCartApi? cart,
    FakeAddressApi? addresses,
    FakeCheckoutApi? checkout,
    FakePaymentApi? payments,
    FakeZoneApi? zones,
  }) : cart = cart ?? FakeCartApi(),
       addresses = addresses ?? FakeAddressApi([address('a1')]),
       checkout = checkout ?? FakeCheckoutApi(quotes: [quoteOf('q1', [])]),
       payments = payments ?? FakePaymentApi(),
       zones = zones ?? FakeZoneApi();

  final FakeCartApi cart;
  final FakeAddressApi addresses;
  final FakeCheckoutApi checkout;
  final FakePaymentApi payments;
  final FakeZoneApi zones;
  final launcher = FakePaymentLauncher();
  FakeParcelApi parcels = FakeParcelApi();
  final geo = FakeGeoApi();
}

/// Pumps the customer routes (plus a stand-in home at `/`) at [location],
/// signed in, with [fakes]. [prefs] are extra saved values.
Future<GoRouter> pumpRoutes(
  WidgetTester tester,
  CheckoutFakes fakes, {
  required String location,
  Object? extra,
  Map<String, Object> prefs = const {},
  bool settle = true,
  String language = 'en',
  double textScale = 1,
}) async {
  SharedPreferences.setMockInitialValues({
    'settings.language': language,
    'customer.delivery_location': storedLocation,
    ...prefs,
  });
  final sharedPrefs = await SharedPreferences.getInstance();
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  final router = GoRouter(
    initialLocation: location,
    initialExtra: extra,
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => const Scaffold(body: Text('HOME')),
      ),
      ...customerRoutes,
    ],
  );
  addTearDown(router.dispose);
  final overrides = <Override>[
    sharedPreferencesProvider.overrideWithValue(sharedPrefs),
    appConfigProvider.overrideWithValue(testConfig),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    browseApiProvider.overrideWithValue(
      FakeBrowseApi(merchant(isOpenNow: true)),
    ),
    cartApiProvider.overrideWithValue(fakes.cart),
    addressApiProvider.overrideWithValue(fakes.addresses),
    checkoutApiProvider.overrideWithValue(fakes.checkout),
    paymentApiProvider.overrideWithValue(fakes.payments),
    zoneApiProvider.overrideWithValue(fakes.zones),
    geoApiProvider.overrideWithValue(fakes.geo),
    paymentLauncherProvider.overrideWithValue(fakes.launcher),
    parcelApiProvider.overrideWithValue(fakes.parcels),
    clockProvider.overrideWithValue(() => testNow),
  ];
  await tester.pumpWidget(
    ProviderScope(
      overrides: overrides,
      child: MaterialApp.router(
        theme: adamaGoThemes(AppLanguage.values.byName(language)).light,
        darkTheme: adamaGoThemes(AppLanguage.values.byName(language)).dark,
        locale: localeOf(AppLanguage.values.byName(language)),
        supportedLocales: supportedLocales,
        localizationsDelegates: localizationsDelegates,
        routerConfig: router,
        builder: (context, child) => MediaQuery(
          data: MediaQuery.of(context)
              .copyWith(textScaler: TextScaler.linear(textScale)),
          child: child!,
        ),
      ),
    ),
  );
  if (settle) {
    await tester.pumpAndSettle();
  }
  return router;
}

/// Lets futures and a frame run without waiting for animations to end
/// (spinners never settle).
Future<void> pumpABit(WidgetTester tester) async {
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));
}
