import 'dart:async';
import 'dart:convert';

import 'package:core/core.dart';
import 'package:customer/src/parcels/device_services.dart';
import 'package:customer/src/payment/pending_payment.dart';
import 'package:customer/src/providers.dart';
import 'package:customer/src/push/push_service.dart';
import 'package:customer/src/routes.dart';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'checkout_harness.dart'
    show FakePaymentApi, FakePaymentLauncher, FakeZoneApi, pumpABit, testConfig;
import 'harness.dart';
import 'parcel_harness.dart';

/// "Now" in the order tests: Tuesday 15 December 2026, 09:00 UTC.
final DateTime orderNow = DateTime.utc(2026, 12, 15, 9);

typedef ReviewCall = ({
  String orderId,
  ReviewTarget target,
  int rating,
  String? comment,
});

/// [OrderApi] serving [orders] by id (`GET` answers the current value, so a
/// test changes it to simulate the server) and [history] in pages.
class FakeOrderApi implements OrderApi {
  FakeOrderApi({Map<String, OrderDetail>? orders, this.history = const []})
    : orders = orders ?? {};

  final Map<String, OrderDetail> orders;
  List<OrderSummary> history;
  int historyPageSize = 20;

  final List<String> gets = [];
  final List<({String orderId, String reason})> cancels = [];
  final List<ReviewCall> reviews = [];

  /// Thrown by the next [get] calls when set.
  AppFailure? getFailure;
  AppFailure? cancelFailure;
  AppFailure? reviewFailure;

  @override
  Future<OrderDetail> get(String orderId) async {
    gets.add(orderId);
    final failure = getFailure;
    if (failure != null) {
      throw failure;
    }
    final order = orders[orderId];
    if (order == null) {
      throw const ServerFailure(statusCode: 404, code: 'ORDER_NOT_FOUND');
    }
    return order;
  }

  @override
  Future<OrderHistoryPage> list({int page = 1, int pageSize = 20}) async {
    final size = historyPageSize;
    final start = (page - 1) * size;
    final items = history.skip(start).take(size).toList();
    return Paged(
      items: items,
      page: page,
      pageSize: size,
      hasNext: start + size < history.length,
    );
  }

  @override
  Future<OrderDetail> cancel(String orderId, {required String reason}) async {
    cancels.add((orderId: orderId, reason: reason));
    final failure = cancelFailure;
    if (failure != null) {
      throw failure;
    }
    final cancelled = orders[orderId]!.copyWith(
      status: OrderStatus.cancelled,
      canCancel: false,
      cancelReason: reason,
    );
    orders[orderId] = cancelled;
    return cancelled;
  }

  @override
  Future<void> review(
    String orderId, {
    required ReviewTarget target,
    required int rating,
    String? comment,
  }) async {
    reviews.add((
      orderId: orderId,
      target: target,
      rating: rating,
      comment: comment,
    ));
    final failure = reviewFailure;
    if (failure != null) {
      throw failure;
    }
    final order = orders[orderId]!;
    orders[orderId] = order.copyWith(
      reviewedTargets: [...order.reviewedTargets, target],
    );
  }
}

typedef ComplaintCall = ({
  ComplaintCategory category,
  String description,
  String? orderId,
});

class FakeComplaintApi implements ComplaintApi {
  final List<ComplaintCall> calls = [];

  @override
  Future<String> create({
    required ComplaintCategory category,
    required String description,
    String? orderId,
  }) async {
    calls.add((category: category, description: description, orderId: orderId));
    return 'c${calls.length}';
  }
}

/// Records `POST /devices` and `DELETE /devices`, in order, in [log].
class FakeDeviceApi implements DeviceApi {
  FakeDeviceApi(this.log);

  final List<String> log;

  @override
  Future<void> register({
    required String fcmToken,
    required DevicePlatform platform,
    required DeviceApp app,
  }) async => log.add('register $fcmToken ${platform.name} ${app.name}');

  @override
  Future<void> unregister(String fcmToken) async =>
      log.add('unregister $fcmToken');
}

/// [AuthApi] with no network: `GET /me` answers [profile]; logout and name
/// changes are recorded in [log].
class FakeAuthApi extends AuthApi {
  FakeAuthApi(this.log) : super(Dio());

  final List<String> log;
  String? fullName = 'Hana Tesfaye';

  UserProfile get profile => UserProfile.fromJson({
    'id': 'u1',
    'phone': '+251911223344',
    'phone_verified': true,
    'role': 'customer',
    'status': 'active',
    'full_name': fullName,
    'email': null,
    'preferred_language': 'en',
    'created_at': '2026-01-01T00:00:00Z',
    'updated_at': '2026-01-01T00:00:00Z',
  });

  @override
  Future<UserProfile> me() async => profile;

  @override
  Future<UserProfile> setFullName(String fullName) async {
    log.add('name $fullName');
    this.fullName = fullName;
    return profile;
  }

  @override
  Future<UserProfile> setPreferredLanguage(AppLanguage language) async =>
      profile;

  @override
  Future<void> logout(String refreshToken) async => log.add('logout');
}

class _NoGoogle implements GoogleAuth {
  @override
  bool get isAvailable => false;

  @override
  Future<String?> signIn() async => null;

  @override
  Future<void> signOut() async {}
}

/// [PushMessaging] driven by the test.
class FakePushMessaging implements PushMessaging {
  FakePushMessaging(this.log, {this.token = 'tok-1', this.initial});

  final List<String> log;
  String token;
  PushNotification? initial;
  final refresh = StreamController<String>.broadcast();
  final foreground = StreamController<PushNotification>.broadcast();
  final opened = StreamController<PushNotification>.broadcast();

  @override
  Future<bool> requestPermission() async {
    log.add('permission');
    return true;
  }

  @override
  Future<String?> getToken() async => token;

  @override
  Stream<String> get onTokenRefresh => refresh.stream;

  @override
  Future<void> deleteToken() async => log.add('delete token');

  @override
  Stream<PushNotification> get onForegroundMessage => foreground.stream;

  @override
  Stream<PushNotification> get onOpenedApp => opened.stream;

  @override
  Future<PushNotification?> initialMessage() async => initial;

  Future<void> close() async {
    await refresh.close();
    await foreground.close();
    await opened.close();
  }
}

/// Everything an order test can drive.
class OrderFakes {
  OrderFakes({FakeOrderApi? orders, FakeAddressApi? addresses})
    : orders = orders ?? FakeOrderApi(),
      addresses = addresses ?? FakeAddressApi([address('a1')]);

  final FakeOrderApi orders;
  final FakeAddressApi addresses;
  final complaints = FakeComplaintApi();

  // AdamaGo Send.
  FakeParcelApi parcels = FakeParcelApi();
  FakePaymentApi payments = FakePaymentApi();
  final launcher = FakePaymentLauncher();
  final uploads = FakeUploadApi();
  final contacts = FakeContactPicker();
  final photos = FakePhotoPicker();
  final sharer = FakeSharer();
  final log = <String>[];
  late final devices = FakeDeviceApi(log);
  late final auth = FakeAuthApi(log);
  final dialed = <String>[];
  bool dialSucceeds = true;

  final events = StreamController<RealtimeEvent>.broadcast();
  final status = StreamController<RealtimeStatus>.broadcast();
  RealtimeStatus initialStatus = RealtimeStatus.connected;

  void emit(String type, Map<String, Object?> data) => events.add(
    RealtimeEvent(type: type, data: data, eventId: null, timestamp: null),
  );

  Future<void> dispose() async {
    await events.close();
    await status.close();
  }

  final geo = FakeGeoApi();
  final zones = FakeZoneApi();
}

/// Pumps the customer routes at [location] with [fakes]. With [signedIn]
/// the stored session is restored as a signed-in customer.
Future<(GoRouter, ProviderContainer)> pumpOrderApp(
  WidgetTester tester,
  OrderFakes fakes, {
  required String location,
  bool signedIn = false,
  PushMessaging? push,
  List<ProviderListenable<Object?>> services = const [],
}) async {
  SharedPreferences.setMockInitialValues({
    'settings.language': 'en',
    'customer.delivery_location': storedLocation,
  });
  FlutterSecureStorage.setMockInitialValues({
    if (signedIn)
      'auth.user': jsonEncode({
        'id': 'u1',
        'phone': '+251911223344',
        'phone_verified': true,
        'role': 'customer',
        'status': 'active',
        'full_name': 'Hana Tesfaye',
      }),
  });
  final prefs = await SharedPreferences.getInstance();
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  addTearDown(fakes.dispose);
  final router = GoRouter(
    initialLocation: location,
    routes: [
      GoRoute(
        path: '/',
        builder: (_, _) => const Scaffold(body: Text('HOME')),
      ),
      GoRoute(
        path: '/sign-in',
        builder: (_, _) => const Scaffold(body: Text('SIGN IN')),
      ),
      ...customerRoutes,
    ],
  );
  addTearDown(router.dispose);
  final overrides = <Override>[
    sharedPreferencesProvider.overrideWithValue(prefs),
    appConfigProvider.overrideWithValue(testConfig),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    tokenStoreProvider.overrideWithValue(
      InMemoryTokenStore(
        signedIn ? const AuthTokens(accessToken: 'a', refreshToken: 'r') : null,
      ),
    ),
    authApiProvider.overrideWithValue(fakes.auth),
    googleAuthProvider.overrideWithValue(_NoGoogle()),
    realtimeClientProvider.overrideWithValue(null),
    realtimeEventsProvider.overrideWith((ref) => fakes.events.stream),
    realtimeStatusProvider.overrideWith((ref) async* {
      yield fakes.initialStatus;
      yield* fakes.status.stream;
    }),
    orderApiProvider.overrideWithValue(fakes.orders),
    complaintApiProvider.overrideWithValue(fakes.complaints),
    deviceApiProvider.overrideWithValue(fakes.devices),
    addressApiProvider.overrideWithValue(fakes.addresses),
    browseApiProvider.overrideWithValue(
      FakeBrowseApi(merchant(isOpenNow: true)),
    ),
    cartApiProvider.overrideWithValue(FakeCartApi()),
    parcelApiProvider.overrideWithValue(fakes.parcels),
    paymentApiProvider.overrideWithValue(fakes.payments),
    geoApiProvider.overrideWithValue(fakes.geo),
    zoneApiProvider.overrideWithValue(fakes.zones),
    paymentLauncherProvider.overrideWithValue(fakes.launcher),
    uploadApiProvider.overrideWithValue(fakes.uploads),
    contactPickerProvider.overrideWithValue(fakes.contacts),
    photoPickerProvider.overrideWithValue(fakes.photos),
    imageEncoderProvider.overrideWithValue(FakeImageEncoder()),
    sharerProvider.overrideWithValue(fakes.sharer),
    clockProvider.overrideWithValue(() => orderNow),
    phoneDialerProvider.overrideWithValue((number) async {
      fakes.dialed.add(number);
      return fakes.dialSucceeds;
    }),
    pushMessagingProvider.overrideWithValue(push),
    devicePlatformProvider.overrideWithValue(DevicePlatform.android),
  ];
  // The scope owns the container: unmounting the tree at the end of a test
  // disposes it (and cancels poll timers) before flutter_test checks for
  // pending timers.
  await tester.pumpWidget(
    ProviderScope(
      overrides: overrides,
      child: _Services(
        services: services,
        child: MaterialApp.router(
          theme: adamaGoThemes(AppLanguage.en).light,
          darkTheme: adamaGoThemes(AppLanguage.en).dark,
          locale: localeOf(AppLanguage.en),
          supportedLocales: supportedLocales,
          localizationsDelegates: localizationsDelegates,
          routerConfig: router,
          scaffoldMessengerKey: rootScaffoldMessengerKey,
        ),
      ),
    ),
  );
  await pumpABit(tester);
  await pumpABit(tester);
  final container = ProviderScope.containerOf(
    tester.element(find.byType(MaterialApp)),
  );
  return (router, container);
}

/// Keeps [services] alive, like `AdamaGoApp` does.
class _Services extends ConsumerWidget {
  const _Services({required this.services, required this.child});

  final List<ProviderListenable<Object?>> services;
  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    for (final s in services) {
      ref.watch(s);
    }
    return child;
  }
}

// ---------------------------------------------------------------------------
// Builders

StatusChange change(
  OrderStatus to,
  DateTime at, {
  OrderStatus? from,
  ActorRole by = ActorRole.system,
}) => StatusChange(
  fromStatus: from,
  toStatus: to,
  actorRole: by,
  reason: null,
  createdAt: at,
);

const courierChaltu = OrderCourier(
  fullName: 'Chaltu Tadesse',
  vehicleType: VehicleType.motorbike,
  ratingAvg: 4.8,
  ratingCount: 31,
  phone: '+251922334455',
);

/// An order of "Abebe Burgers": 2 × Special burger, ETB 305.00 in all.
OrderDetail orderDetail({
  String id = 'o1',
  OrderStatus status = OrderStatus.preparing,
  DispatchStatus dispatch = DispatchStatus.searching,
  List<StatusChange>? history,
  bool canCancel = false,
  DateTime? prepReadyAt,
  OrderCourier? courier,
  OrderPayment? payment,
  String? otp,
  String? cancelReason,
  List<ReviewTarget> reviewed = const [],
}) {
  final placed = orderNow.subtract(const Duration(minutes: 30));
  return OrderDetail(
    id: id,
    shortCode: 'AD-7K3Q9',
    merchantId: 'm1',
    merchantName: 'Abebe Burgers',
    status: status,
    deliveryAddress: const DeliveryAddress(
      latitude: 8.55,
      longitude: 39.27,
      addressText: 'Bole road, house 12',
      landmark: 'Next to the blue kiosk',
      instructions: null,
      contactPhone: '+251911223344',
    ),
    distanceM: 1430,
    subtotalSantim: 25000,
    deliveryFeeSantim: 5000,
    serviceFeeSantim: 500,
    discountSantim: 0,
    totalSantim: 30500,
    items: const [
      OrderItem(
        id: 'i1',
        productId: 'p1',
        productName: 'Special burger',
        options: [
          OrderItemOption(
            optionId: 'large',
            groupName: 'Size',
            name: 'Large',
            priceDeltaSantim: 0,
          ),
        ],
        unitPriceSantim: 12500,
        quantity: 2,
        lineTotalSantim: 25000,
        note: 'No onions',
      ),
    ],
    createdAt: placed,
    dispatchStatus: dispatch,
    deliveryOtp: otp,
    cancelReason: cancelReason,
    updatedAt: orderNow,
    history:
        history ??
        [
          change(OrderStatus.pendingPayment, placed, by: ActorRole.customer),
          change(
            OrderStatus.paymentConfirmed,
            placed.add(const Duration(minutes: 1)),
            from: OrderStatus.pendingPayment,
          ),
          change(
            OrderStatus.accepted,
            placed.add(const Duration(minutes: 3)),
            from: OrderStatus.paymentConfirmed,
            by: ActorRole.merchant,
          ),
          change(
            OrderStatus.preparing,
            placed.add(const Duration(minutes: 4)),
            from: OrderStatus.accepted,
            by: ActorRole.merchant,
          ),
        ],
    canCancel: canCancel,
    prepReadyAt: prepReadyAt,
    courier: courier,
    payment:
        payment ??
        OrderPayment(
          method: PaymentMethod.telebirr,
          provider: PaymentProviderName.telebirr,
          status: PaymentStatus.succeeded,
          reference: 'TB-778812',
          amountSantim: 30500,
          paidAt: placed.add(const Duration(minutes: 1)),
        ),
    reviewedTargets: reviewed,
  );
}

OrderSummary summary(
  String id, {
  OrderStatus status = OrderStatus.delivered,
  String merchant = 'Abebe Burgers',
}) => OrderSummary(
  id: id,
  shortCode: 'AD-$id',
  merchantId: 'm1',
  merchantName: merchant,
  status: status,
  itemCount: 2,
  totalSantim: 30500,
  createdAt: orderNow,
  updatedAt: orderNow,
);
