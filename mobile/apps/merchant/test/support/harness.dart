import 'dart:async';
import 'dart:convert';

import 'package:core/core.dart';
import 'package:core/testing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:merchant/src/alarm/order_alarm.dart';
import 'package:merchant/src/home/home_screen.dart';
import 'package:merchant/src/providers.dart';
import 'package:merchant/src/push/push_service.dart';
import 'package:merchant/src/routes.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// 2026-12-15 09:00 UTC (12:00 in Addis Ababa).
final storeNow = DateTime.utc(2026, 12, 15, 9);

const testConfig = AppConfig(
  flavor: Flavor.dev,
  appName: 'AdamaGo Merchant Test',
  roleHint: RoleHint.merchantOwner,
  apiBaseUrl: 'http://localhost/api/v1',
  wsUrl: 'ws://localhost/ws',
  webPortalUrl: 'https://portal.test',
);

MerchantMe store({
  String id = 'm1',
  String name = 'Abebe Burgers',
  bool owner = true,
  MerchantStatus? status = MerchantStatus.approved,
  String? rejectionReason,
  bool isOpen = true,
}) => MerchantMe(
  view: owner ? 'owner' : 'staff',
  id: id,
  name: name,
  status: owner ? status : null,
  rejectionReason: rejectionReason,
  isOpen: isOpen,
  prepTimeDefaultMin: 20,
);

MerchantOrderSummary summary(
  String id, {
  OrderStatus status = OrderStatus.paymentConfirmed,
  DateTime? createdAt,
  DateTime? acceptedAt,
  Duration? deadlineIn = const Duration(minutes: 4),
  int subtotal = 24000,
  int items = 2,
}) => MerchantOrderSummary(
  id: id,
  shortCode: 'AD-$id',
  status: status,
  itemCount: items,
  subtotalSantim: subtotal,
  totalSantim: subtotal + 3000,
  prepMinutes: 20,
  createdAt: createdAt ?? storeNow.subtract(const Duration(minutes: 1)),
  acceptedAt: acceptedAt,
  acceptDeadlineAt: status == OrderStatus.paymentConfirmed && deadlineIn != null
      ? storeNow.add(deadlineIn)
      : null,
  updatedAt: storeNow,
);

MerchantOrderDetail detail(
  String id, {
  OrderStatus status = OrderStatus.paymentConfirmed,
  String? cancelReason,
}) => MerchantOrderDetail(
  id: id,
  shortCode: 'AD-$id',
  merchantId: 'm1',
  status: status,
  cancelReason: cancelReason,
  customerPhoneMasked: '+2519******12',
  deliveryAddress: status == OrderStatus.paymentConfirmed
      ? null
      : const MerchantDeliveryAddress(addressText: 'Kebele 04, house 12'),
  prepMinutes: 20,
  subtotalSantim: 24000,
  commissionSantim: 2400,
  totalSantim: 27000,
  items: const [
    OrderItem(
      id: 'i1',
      productId: 'p1',
      productName: 'Special burger',
      options: [
        OrderItemOption(
          optionId: 'o1',
          groupName: 'Size',
          name: 'Large',
          priceDeltaSantim: 2000,
        ),
      ],
      unitPriceSantim: 12000,
      quantity: 2,
      lineTotalSantim: 24000,
      note: 'No onions please',
    ),
  ],
  createdAt: storeNow.subtract(const Duration(minutes: 1)),
  acceptedAt: status == OrderStatus.paymentConfirmed ? null : storeNow,
  acceptDeadlineAt: status == OrderStatus.paymentConfirmed
      ? storeNow.add(const Duration(minutes: 4))
      : null,
  updatedAt: storeNow,
);

CatalogProduct product(String id, String name, {bool available = true}) =>
    CatalogProduct(
      id: id,
      sectionId: 's1',
      name: name,
      priceSantim: 15000,
      isAvailable: available,
      isActive: true,
    );

/// One recorded call.
typedef Call = (String, Map<String, Object?>);

/// Matches a [Call] by name and arguments (records compare maps by
/// identity).
Matcher isCall(String name, Map<String, Object?> args) => isA<Call>()
    .having((c) => c.$1, 'name', name)
    .having((c) => c.$2, 'args', equals(args));

/// [MerchantApi] backed by lists the test sets, recording every write.
class FakeMerchantApi implements MerchantApi {
  /// `GET /merchants/me` by merchant id (null: no id sent).
  Map<String?, MerchantMe> stores = {null: store()};

  /// Thrown by `me` when no id is sent (e.g. MERCHANT_ID_REQUIRED).
  AppFailure? meFailure;

  List<MerchantOrderSummary> orderList = [];
  Map<String, MerchantOrderDetail> details = {};
  List<CatalogProduct> productList = [];
  MerchantEarnings? earningsResult;

  /// Thrown by the next writes when set.
  AppFailure? writeFailure;

  /// Writes, in order.
  final List<Call> calls = [];

  /// Earnings reads (`from`, `to`).
  final List<Map<String, Object?>> earningsCalls = [];
  int listCalls = 0;

  @override
  Future<MerchantMe> me({String? merchantId}) async {
    final f = meFailure;
    if (merchantId == null && f != null) {
      throw f;
    }
    final s = stores[merchantId];
    if (s == null) {
      throw const ServerFailure(statusCode: 404, code: 'MERCHANT_NOT_FOUND');
    }
    return s;
  }

  Future<void> _write(String name, Map<String, Object?> args) async {
    calls.add((name, args));
    final f = writeFailure;
    if (f != null) {
      throw f;
    }
  }

  @override
  Future<StoreStatus> setStoreOpen({
    required bool open,
    String? merchantId,
  }) async {
    await _write('store', {'open': open, 'merchant_id': merchantId});
    return StoreStatus(
      merchantId: merchantId ?? 'm1',
      isOpen: open,
      updatedAt: storeNow,
    );
  }

  @override
  Future<Paged<MerchantOrderSummary>> orders({
    String? merchantId,
    OrderStatus? status,
    DateTime? day,
    int page = 1,
    int pageSize = MerchantApi.maxPageSize,
  }) async {
    listCalls++;
    return Paged(
      items: [
        for (final o in orderList)
          if (status == null || o.status == status) o,
      ],
      page: page,
      pageSize: pageSize,
      hasNext: false,
    );
  }

  @override
  Future<MerchantOrderDetail> order(String orderId) async {
    final d = details[orderId];
    if (d == null) {
      throw const ServerFailure(statusCode: 404, code: 'ORDER_NOT_FOUND');
    }
    return d;
  }

  Future<MerchantOrderDetail> _move(
    String id,
    String name,
    OrderStatus to,
    Map<String, Object?> args,
  ) async {
    await _write(name, {'id': id, ...args});
    orderList = [
      for (final o in orderList)
        if (o.id == id) o.copyWith(status: to, acceptDeadlineAt: null) else o,
    ];
    final reason = args['reason'];
    return details[id] = detail(
      id,
      status: to,
      cancelReason: reason is RejectReason
          ? MerchantApi.rejectReasonValue(reason)
          : null,
    );
  }

  @override
  Future<MerchantOrderDetail> accept(
    String orderId, {
    required int prepMinutes,
  }) => _move(orderId, 'accept', OrderStatus.accepted, {'prep': prepMinutes});

  @override
  Future<MerchantOrderDetail> reject(
    String orderId, {
    required RejectReason reason,
    String? note,
  }) => _move(orderId, 'reject', OrderStatus.rejected, {
    'reason': reason,
    'note': note,
  });

  @override
  Future<MerchantOrderDetail> markPreparing(String orderId) =>
      _move(orderId, 'preparing', OrderStatus.preparing, {});

  @override
  Future<MerchantOrderDetail> markReady(String orderId) =>
      _move(orderId, 'ready', OrderStatus.readyForPickup, {});

  @override
  Future<Paged<CatalogProduct>> products(
    String merchantId, {
    int page = 1,
    int pageSize = MerchantApi.maxPageSize,
  }) async =>
      Paged(items: productList, page: page, pageSize: pageSize, hasNext: false);

  @override
  Future<void> setAvailability(
    String merchantId, {
    required List<String> productIds,
    required bool available,
  }) async {
    await _write('availability', {'ids': productIds, 'available': available});
    final ids = productIds.toSet();
    productList = [
      for (final p in productList)
        ids.contains(p.id) ? p.copyWith(isAvailable: available) : p,
    ];
  }

  @override
  Future<MerchantEarnings> earnings({
    required DateTime from,
    required DateTime to,
    String? merchantId,
  }) async {
    earningsCalls.add({'from': from, 'to': to});
    final e = earningsResult;
    if (e == null) {
      throw const ServerFailure(statusCode: 403, code: 'FORBIDDEN');
    }
    return e;
  }
}

/// [OrderAlarmPlayer] that records what it was asked to do.
class FakeAlarm implements OrderAlarmPlayer {
  final List<String> log = [];
  bool notifications = true;

  @override
  Future<void> ring({
    required int count,
    String? shortCode,
    DateTime? until,
  }) async => log.add('ring $count ${shortCode ?? '-'}');

  @override
  Future<void> stop() async => log.add('stop');

  @override
  Future<bool> notificationsEnabled() async => notifications;

  @override
  Future<bool> requestNotifications() async {
    log.add('ask notifications');
    return notifications = true;
  }

  @override
  Future<bool> requestFullScreen() async {
    log.add('ask full screen');
    return true;
  }
}

/// [AuthApi] for the session restore; `me` answers with [role].
class FakeAuthApi implements AuthApi {
  FakeAuthApi(this.role);

  final UserRole role;

  @override
  Future<UserProfile> me() async => UserProfile(
    id: 'u1',
    phone: '+251911223344',
    phoneVerified: true,
    role: role,
    status: UserStatus.active,
    fullName: 'Abebe',
    email: null,
    preferredLanguage: AppLanguage.en,
    createdAt: storeNow,
    updatedAt: storeNow,
  );

  @override
  Future<void> logout(String refreshToken) async {}

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _NoGoogle implements GoogleAuth {
  @override
  bool get isAvailable => false;

  @override
  Future<String?> signIn() async => null;

  @override
  Future<void> signOut() async {}
}

/// [DeviceApi] that records registrations.
class FakeDeviceApi implements DeviceApi {
  final List<String> log = [];

  @override
  Future<void> register({
    required String fcmToken,
    required DevicePlatform platform,
    required DeviceApp app,
  }) async => log.add('register $fcmToken ${app.name}');

  @override
  Future<void> unregister(String fcmToken) async =>
      log.add('unregister $fcmToken');
}

/// [StoreMessaging] driven by the test.
class FakeMessaging implements StoreMessaging {
  final foreground = StreamController<StorePush>.broadcast();
  final opened = StreamController<StorePush>.broadcast();
  final refresh = StreamController<String>.broadcast();

  @override
  Future<bool> requestPermission() async => true;

  @override
  Future<String?> getToken() async => 'fcm-1';

  @override
  Stream<String> get onTokenRefresh => refresh.stream;

  @override
  Future<void> deleteToken() async {}

  @override
  Stream<StorePush> get onForegroundMessage => foreground.stream;

  @override
  Stream<StorePush> get onOpenedApp => opened.stream;

  @override
  Future<StorePush?> initialMessage() async => null;

  Future<void> close() async {
    await foreground.close();
    await opened.close();
    await refresh.close();
  }
}

/// Everything a test drives.
class StoreFakes {
  StoreFakes({this.role = UserRole.merchantOwner});

  final UserRole role;
  final api = FakeMerchantApi();
  final payouts = FakePayoutApi(merchantId: 'm1');
  final alarm = FakeAlarm();
  final devices = FakeDeviceApi();
  final opened = <Uri>[];
  final wake = <bool>[];
  final events = StreamController<RealtimeEvent>.broadcast();
  StoreMessaging? messaging;
  DateTime now = storeNow;

  Future<void> dispose() => events.close();
}

Future<void> pumpABit(WidgetTester tester) async {
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 50));
}

/// Pumps the merchant app at [location], signed in as [StoreFakes.role]
/// (or signed out), on a phone or a [tablet].
Future<(GoRouter, ProviderContainer)> pumpStore(
  WidgetTester tester,
  StoreFakes fakes, {
  String location = '/',
  bool signedIn = true,
  bool tablet = false,
  Map<String, Object> prefs = const {},
}) async {
  SharedPreferences.setMockInitialValues({
    'settings.language': 'en',
    // The one-time full-screen question would cover the screen.
    'store.full_screen_asked': true,
    ...prefs,
  });
  FlutterSecureStorage.setMockInitialValues({
    if (signedIn)
      'auth.user': jsonEncode({
        'id': 'u1',
        'phone': '+251911223344',
        'phone_verified': true,
        'role': switch (fakes.role) {
          UserRole.merchantOwner => 'merchant_owner',
          UserRole.merchantStaff => 'merchant_staff',
          _ => 'customer',
        },
        'status': 'active',
        'full_name': 'Abebe',
      }),
  });
  final sharedPrefs = await SharedPreferences.getInstance();
  tester.view
    ..physicalSize = tablet ? const Size(1024, 768) : const Size(400, 860)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  addTearDown(fakes.dispose);
  late final ProviderContainer container;
  final router = GoRouter(
    initialLocation: location,
    // As in the app (AdamaGoApp's default guard).
    redirect: (_, state) =>
        sessionRedirect(container.read(sessionProvider), state.matchedLocation),
    routes: [
      GoRoute(
        path: '/splash',
        builder: (_, _) => const Scaffold(body: Text('SPLASH')),
      ),
      GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
      GoRoute(
        path: '/sign-in',
        builder: (_, _) => const Scaffold(body: Text('SIGN IN')),
      ),
      ...storeRoutes,
    ],
  );
  addTearDown(router.dispose);
  final overrides = <Override>[
    sharedPreferencesProvider.overrideWithValue(sharedPrefs),
    appConfigProvider.overrideWithValue(testConfig),
    connectivityProvider.overrideWith((ref) => Stream.value(true)),
    tokenStoreProvider.overrideWithValue(
      InMemoryTokenStore(
        signedIn ? const AuthTokens(accessToken: 'a', refreshToken: 'r') : null,
      ),
    ),
    authApiProvider.overrideWithValue(FakeAuthApi(fakes.role)),
    googleAuthProvider.overrideWithValue(_NoGoogle()),
    realtimeClientProvider.overrideWithValue(null),
    realtimeEventsProvider.overrideWith((ref) => fakes.events.stream),
    realtimeStatusProvider.overrideWith(
      (ref) => Stream.value(RealtimeStatus.connected),
    ),
    merchantApiProvider.overrideWithValue(fakes.api),
    payoutApiProvider.overrideWith((ref, _) => fakes.payouts),
    deviceApiProvider.overrideWithValue(fakes.devices),
    orderAlarmPlayerProvider.overrideWithValue(fakes.alarm),
    storeMessagingProvider.overrideWithValue(fakes.messaging),
    devicePlatformProvider.overrideWithValue(DevicePlatform.android),
    clockProvider.overrideWithValue(() => fakes.now),
    urlOpenerProvider.overrideWithValue((url) async {
      fakes.opened.add(url);
      return true;
    }),
    screenWakeProvider.overrideWithValue(({required on}) async {
      fakes.wake.add(on);
    }),
  ];
  container = ProviderContainer(overrides: overrides);
  addTearDown(container.dispose);
  container.listen(sessionProvider, (_, _) => router.refresh());
  await tester.pumpWidget(
    UncontrolledProviderScope(
      container: container,
      child: _Services(
        services: [
          storePushServiceProvider,
          newOrderAlarmProvider,
          keepAwakeProvider,
        ],
        child: MaterialApp.router(
          theme: adamaGoThemes(AppLanguage.en).light,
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
  await pumpABit(tester);
  return (router, container);
}

/// Unmounts the app, so timers (countdowns, polls) stop before the test ends.
Future<void> unmount(WidgetTester tester) async {
  await tester.pumpWidget(const SizedBox());
  await tester.pump();
}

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
