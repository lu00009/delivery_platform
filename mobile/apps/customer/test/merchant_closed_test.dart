import 'package:core/core.dart';
import 'package:customer/src/merchant/merchant_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

bool addEnabled(WidgetTester tester) =>
    tester
        .widget<IconButton>(find.widgetWithIcon(IconButton, AgIcons.plus))
        .onPressed !=
    null;

void main() {
  testWidgets(
    'a closed merchant shows when it opens next and disables adding',
    (tester) async {
      final cart = FakeCartApi();
      await pumpCustomer(
        tester,
        home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
        browse: FakeBrowseApi(merchant(isOpenNow: false)),
        cart: cart,
        now: mondayNightAddis,
      );

      expect(find.text('Abebe Burgers'), findsOneWidget);
      expect(find.text('Closed'), findsOneWidget);
      expect(
        find.text(
          'Closed now. Opens tomorrow at 8:00 AM. You can look at the menu, '
          'but adding to the cart is off until then.',
        ),
        findsOneWidget,
      );
      // The menu is still there, with a disabled Add button.
      expect(find.text('Burger'), findsOneWidget);
      expect(addEnabled(tester), isFalse);

      // The product sheet opens for browsing, says why, and cannot add.
      await tester.tap(find.text('Burger'));
      await tester.pumpAndSettle();
      expect(find.text('Size'), findsOneWidget);
      expect(
        find.textContaining('Opens tomorrow at 8:00 AM'),
        findsNWidgets(2),
      );
      await tester.ensureVisible(find.text('Small'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Small'));
      await tester.pumpAndSettle();
      expect(filledEnabled(tester, 'Add to cart · ETB 120.00'), isFalse);
      await tester.tap(find.textContaining('Add to cart'));
      await tester.pumpAndSettle();
      expect(cart.calls, isEmpty);
    },
  );

  testWidgets('closed with no opening hours set: no time is promised', (
    tester,
  ) async {
    await pumpCustomer(
      tester,
      home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
      browse: FakeBrowseApi(merchant(isOpenNow: false).copyWith(hours: [])),
      now: mondayNightAddis,
    );
    expect(
      find.text(
        'Closed now. You can look at the menu, but adding to the cart is off '
        'until it opens.',
      ),
      findsOneWidget,
    );
    expect(addEnabled(tester), isFalse);
  });

  testWidgets('an open merchant has no closed banner and can add', (
    tester,
  ) async {
    final cart = FakeCartApi();
    await pumpCustomer(
      tester,
      home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
      browse: FakeBrowseApi(merchant(isOpenNow: true)),
      cart: cart,
      now: mondayNightAddis,
    );
    expect(find.text('Open'), findsOneWidget);
    expect(find.textContaining('Closed now'), findsNothing);
    expect(addEnabled(tester), isTrue);

    await tester.tap(find.byTooltip('Add'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text('Small'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Small'));
    await tester.pumpAndSettle();
    await tester.tap(find.textContaining('Add to cart'));
    await tester.pumpAndSettle();
    expect(cart.calls, hasLength(1));
    expect(find.text('Added to cart'), findsOneWidget);
  });
}
