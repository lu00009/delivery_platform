import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:customer/src/location/location_screen.dart';
import 'package:customer/src/merchant/merchant_screen.dart';
import 'package:customer/src/search/search_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

// The new screens lay out at the Design Brief's 360 dp width in every
// language, at normal and 200 % text size (a layout overflow fails the test).

Address address(String id, AddressLabel label, {String? landmark}) => Address(
  id: id,
  label: label,
  latitude: 8.54,
  longitude: 39.27,
  addressText: 'Kebele 04, next to the big roundabout on the Addis road',
  landmark: landmark,
  instructions: null,
  isDefault: id == 'a1',
  createdAt: DateTime.utc(2026),
  updatedAt: DateTime.utc(2026),
);

/// The screen's vertical list (not the horizontal chips or tabs).
final Finder verticalList = find.byWidgetPredicate(
  (w) => w is Scrollable && w.axisDirection == AxisDirection.down,
);

/// Scrolls until [finder] is built and on screen (lists are lazy).
Future<void> reveal(WidgetTester tester, Finder finder) =>
    tester.scrollUntilVisible(finder, 200, scrollable: verticalList.first);

Future<void> scrollDown(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    await tester.dragFrom(const Offset(180, 600), const Offset(0, -300));
    await tester.pump(const Duration(milliseconds: 50));
  }
}

void main() {
  final browse = FakeBrowseApi(
    merchant(isOpenNow: false),
    cards: [card('a'), card('b', isOpenNow: false), card('c')],
    searchResult: SearchResult(
      merchants: [card('a'), card('b', isOpenNow: false)],
      products: [
        const ProductHit(
          id: 'p1',
          name: 'Special burger with extra cheese and avocado',
          description: null,
          priceSantim: 125000,
          imageUrls: [],
          requiresPrescription: false,
          merchant: MerchantRef(
            id: 'a',
            slug: 'a',
            name: 'Abebe Burgers and Juice House',
            distanceM: 900,
            isOpenNow: true,
          ),
        ),
      ],
    ),
  );

  for (final language in ['en', 'am', 'om']) {
    for (final scale in [1.0, 2.0]) {
      final name = '$language at ${(scale * 100).round()} %';

      testWidgets('home lays out ($name)', (tester) async {
        await pumpCustomer(
          tester,
          home: const HomeScreen(),
          browse: browse,
          language: language,
          textScale: scale,
          withLocation: true,
        );
        await reveal(tester, find.byType(AgMerchantCard));
        await scrollDown(tester);
      });

      testWidgets('search lays out ($name)', (tester) async {
        await pumpCustomer(
          tester,
          home: const SearchScreen(),
          browse: browse,
          language: language,
          textScale: scale,
          withLocation: true,
        );
        await tester.enterText(find.byType(TextField), 'burger');
        await tester.pump(SearchScreen.debounce);
        await tester.pumpAndSettle();
        await reveal(
          tester,
          find.text('Special burger with extra cheese and avocado'),
        );
        await scrollDown(tester);
      });

      testWidgets('location step lays out ($name)', (tester) async {
        await pumpCustomer(
          tester,
          home: const LocationScreen(),
          addresses: FakeAddressApi([
            address('a1', AddressLabel.home, landmark: 'Near the mosque'),
            address('a2', AddressLabel.work),
          ]),
          language: language,
          textScale: scale,
        );
        await scrollDown(tester);
      });

      testWidgets('closed merchant and product sheet lay out ($name)', (
        tester,
      ) async {
        await pumpCustomer(
          tester,
          home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
          browse: browse,
          language: language,
          textScale: scale,
          now: mondayNightAddis,
        );
        await reveal(tester, find.text('Burger'));
        // To the middle, clear of the pinned bar and the screen's edge.
        await Scrollable.ensureVisible(
          tester.element(find.text('Burger')),
          alignment: 0.5,
        );
        await tester.pumpAndSettle();
        await tester.tap(find.text('Burger'));
        await tester.pumpAndSettle();
        expect(find.text('Size'), findsOneWidget);
        await scrollDown(tester);
      });
    }
  }
}
