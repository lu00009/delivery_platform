import 'dart:io';

import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:customer/src/merchant/merchant_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/golden.dart';
import 'support/harness.dart';
import 'support/order_harness.dart';
import 'support/parcel_harness.dart';

// The main screens in light and dark. After an intended change to the
// look: `flutter test --update-goldens test/golden_test.dart`, then check the
// images in test/goldens/.

FakeCartApi _cart() => FakeCartApi(
  cartOf({
    'Abebe Burgers': [cartItem('i1', quantity: 2)],
  }),
);

MerchantCard _shop(
  String name,
  MerchantCategory category, {
  bool open = true,
}) => card(name, isOpenNow: open).copyWith(name: name, category: category);

Future<void> _home(WidgetTester tester) => pumpCustomer(
  tester,
  home: const HomeScreen(),
  withLocation: true,
  cart: _cart(),
  parcels: FakeParcelApi(config: enabledConfig),
  browse: FakeBrowseApi(
    merchant(isOpenNow: true),
    cards: [
      _shop('Abebe Burgers', MerchantCategory.food),
      _shop('Kebede Pharmacy', MerchantCategory.pharmacy, open: false),
    ],
  ),
);

final Map<String, Future<void> Function(WidgetTester)> _screens = {
  'home': _home,
  'home_selected': (tester) async {
    await _home(tester);
    await tester.tap(find.text('Food'));
    await tester.pumpAndSettle();
  },
  'store': (tester) => pumpCustomer(
    tester,
    home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
    cart: _cart(),
    browse: FakeBrowseApi(
      merchant(
        isOpenNow: true,
        products: [
          burger().copyWith(iconKey: 'burger'),
          burger().copyWith(id: 'water', name: 'Water', iconKey: 'water'),
        ],
      ),
    ),
  ),
  'checkout': (tester) => pumpRoutes(
    tester,
    CheckoutFakes(
      checkout: FakeCheckoutApi(
        quotes: [
          quoteOf('q1', [quoteGroup('Abebe Burgers')]),
        ],
      ),
    ),
    location: '/checkout',
  ),
  'cart': (tester) =>
      pumpRoutes(tester, CheckoutFakes(cart: _cart()), location: '/cart'),
  'tracking': (tester) => pumpOrderApp(
    tester,
    OrderFakes(
      orders: FakeOrderApi(
        orders: {
          'o1': orderDetail(
            status: OrderStatus.onTheWay,
            dispatch: DispatchStatus.assigned,
            courier: courierChaltu.copyWith(
              latitude: 8.5488,
              longitude: 39.2688,
              locationAt: orderNow,
            ),
            otp: '4821',
            history: [
              for (final (i, status) in [
                OrderStatus.paymentConfirmed,
                OrderStatus.preparing,
                OrderStatus.pickedUp,
                OrderStatus.onTheWay,
              ].indexed)
                change(status, orderNow.add(Duration(minutes: 5 * i))),
            ],
          ),
        },
      ),
    ),
    location: '/orders/o1',
  ),
};

void main() {
  setUpAll(() async {
    useTolerantGoldens('test/golden_test.dart');
    await loadAppFonts();
    WidgetsApp.debugAllowBannerOverride = false;
    // Decoding pictures takes real time, in which the session is restored too.
    FlutterSecureStorage.setMockInitialValues({});
    // The map keeps its tiles in the cache folder, which only a device has.
    final cache = Directory.systemTemp.createTempSync('adamago_goldens');
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger
        .setMockMethodCallHandler(
          const MethodChannel('plugins.flutter.io/path_provider'),
          (_) async => cache.path,
        );
    addTearDown(() => cache.deleteSync(recursive: true));
  });

  for (final brightness in Brightness.values) {
    for (final MapEntry(key: name, value: pump) in _screens.entries) {
      testWidgets('$name in ${brightness.name}', (tester) async {
        tester.platformDispatcher.platformBrightnessTestValue = brightness;
        addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
        // Tests draw shadows as solid black by default.
        debugDisableShadows = false;
        try {
          await pump(tester);
          tester.view
            ..devicePixelRatio = 2
            ..physicalSize = const Size(720, 2000);
          await tester.pump();
          await tester.pump(const Duration(seconds: 1));
          await loadItemIcons(tester);
          await expectLater(
            find.byType(MaterialApp),
            matchesGoldenFile('goldens/${name}_${brightness.name}.png'),
          );
        } finally {
          debugDisableShadows = true;
        }
      });
    }
  }
}
