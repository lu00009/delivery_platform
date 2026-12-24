import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:customer/src/merchant/merchant_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';
import 'support/order_harness.dart';

void main() {
  final bar = find.byKey(const ValueKey('cart-bar'));
  Finder icon(ItemIconKey key) =>
      find.byWidgetPredicate((w) => w is ItemIcon && w.iconKey == key);

  testWidgets('home shows no cart bar while the cart is empty', (tester) async {
    await pumpCustomer(tester, home: const HomeScreen(), withLocation: true);
    expect(bar, findsNothing);
  });

  testWidgets('home shows the cart: items and total', (tester) async {
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [cartItem('i1', quantity: 3)],
        }),
      ),
      withLocation: true,
    );
    expect(bar, findsOneWidget);
    expect(find.text('Items: 3 · ETB 360.00'), findsOneWidget);
    expect(find.text('View cart'), findsOneWidget);
  });

  testWidgets('a product without a photo shows its icon in the menu, on the '
      'cover and in its sheet', (tester) async {
    await pumpCustomer(
      tester,
      home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
      browse: FakeBrowseApi(
        merchant(
          isOpenNow: true,
          products: [burger().copyWith(iconKey: 'burger')],
        ),
      ),
    );
    // Cover, logo and menu row.
    expect(icon(ItemIconKey.burger), findsNWidgets(3));
    await tester.tap(find.text('Burger'));
    await tester.pumpAndSettle();
    expect(icon(ItemIconKey.burger), findsNWidgets(4));
  });

  test('an unknown or missing icon key falls back to the default', () {
    expect(burger().icon, ItemIconKey.itemDefault);
    expect(
      burger().copyWith(iconKey: 'from-a-newer-api').icon,
      ItemIconKey.itemDefault,
    );
  });

  testWidgets('the bottom bar moves between tabs, and Back returns home', (
    tester,
  ) async {
    final (router, _) = await pumpOrderApp(
      tester,
      OrderFakes(),
      location: '/orders',
    );
    String path() =>
        router.routerDelegate.currentConfiguration.last.matchedLocation;
    // Opened directly (as after paying): home goes underneath.
    await tester.tap(find.text('Search').last);
    await pumpABit(tester);
    expect(path(), '/search');
    expect(router.canPop(), isTrue);
    await tester.tap(find.text('Orders').last);
    await pumpABit(tester);
    expect(path(), '/orders');
    router.pop();
    await pumpABit(tester);
    expect(path(), '/');
  });
}
