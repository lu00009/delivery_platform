import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:customer/src/merchant/merchant_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

// The picture tiles, the menu-section bar and the category row, which change
// shape with the number of items and the phone's text size.

MerchantDetail _store(List<MenuSection> sections) =>
    merchant(isOpenNow: true).copyWith(sections: sections);

MenuSection _section(String id, String name, List<Product> products) =>
    MenuSection(
      id: id,
      name: name,
      productCount: products.length,
      products: products,
      nextCursor: null,
    );

Product _product(String name) => burger().copyWith(id: name, name: name);

Future<void> _pumpStore(
  WidgetTester tester,
  List<MenuSection> sections, {
  double textScale = 1,
}) => pumpCustomer(
  tester,
  home: const MerchantScreen(idOrSlug: 'abebe-burgers'),
  browse: FakeBrowseApi(_store(sections)),
  textScale: textScale,
);

void main() {
  testWidgets('products are tiles, two in a row', (tester) async {
    await _pumpStore(tester, [
      _section('mains', 'Mains', [
        for (final n in ['Tibs', 'Shiro', 'Kitfo']) _product(n),
      ]),
    ]);
    expect(find.byType(AgProductTile), findsNWidgets(3));
    Offset at(String name) =>
        tester.getTopLeft(find.widgetWithText(AgProductTile, name));
    expect(at('Shiro').dy, at('Tibs').dy);
    expect(at('Shiro').dx, greaterThan(at('Tibs').dx));
    expect(at('Kitfo').dy, greaterThan(at('Tibs').dy));
    expect(at('Kitfo').dx, at('Tibs').dx);
  });

  testWidgets('with large text products are rows', (tester) async {
    await _pumpStore(tester, [
      _section('mains', 'Mains', [_product('Tibs')]),
    ], textScale: 2);
    await tester.scrollUntilVisible(
      find.byType(AgProductRow),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.byType(AgProductTile), findsNothing);
  });

  testWidgets('the section bar switches sections', (tester) async {
    await _pumpStore(tester, [
      _section('mains', 'Mains', [_product('Tibs')]),
      _section('drinks', 'Drinks', [_product('Water')]),
    ]);
    expect(find.text('Tibs'), findsOneWidget);
    expect(find.text('Water'), findsNothing);
    await tester.tap(find.widgetWithText(Tab, 'Drinks'));
    await tester.pumpAndSettle();
    expect(find.text('Water'), findsOneWidget);
    expect(find.text('Tibs'), findsNothing);
  });

  testWidgets('one section shows its name and no bar', (tester) async {
    await _pumpStore(tester, [
      _section('mains', 'Mains', [_product('Tibs')]),
    ]);
    expect(find.text('Mains'), findsOneWidget);
    expect(find.byType(TabBar), findsNothing);
  });

  testWidgets('the "+" on a tile has a 48 dp tap area', (tester) async {
    await _pumpStore(tester, [
      _section('mains', 'Mains', [_product('Tibs')]),
    ]);
    expect(
      tester.getSize(find.widgetWithIcon(IconButton, AgIcons.plus)),
      const Size.square(48),
    );
  });

  testWidgets('two store types share the width of the row', (tester) async {
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      browse: FakeBrowseApi(
        merchant(isOpenNow: true),
        cards: [card('a')],
        categories: const [MerchantCategory.food, MerchantCategory.groceryShop],
      ),
      withLocation: true,
    );
    final tiles = find.byType(AgCategoryButton);
    // 360 wide, 16 on each side, 8 between.
    expect(tester.getSize(tiles.first).width, 160);
    expect(tester.getSize(tiles.last).width, 160);
  });
}
