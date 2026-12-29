import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:merchant/src/products/products_screen.dart';

import 'support/harness.dart';

Future<void> openProducts(WidgetTester tester) async {
  await tester.tap(find.text('Products'));
  await pumpABit(tester);
  await pumpABit(tester);
}

void main() {
  late StoreFakes fakes;

  setUp(() {
    fakes = StoreFakes()
      ..api.productList = [
        product('p1', 'Special burger'),
        product('p2', 'Cheese burger'),
        product('p3', 'Mango juice', available: false),
      ];
  });

  testWidgets('a switch turns one product off with the bulk endpoint', (
    tester,
  ) async {
    await pumpStore(tester, fakes);
    await openProducts(tester);

    expect(find.byType(SwitchListTile), findsNWidgets(3));
    await tester.tap(find.widgetWithText(SwitchListTile, 'Special burger'));
    await pumpABit(tester);

    expect(
      fakes.api.calls.single,
      isCall('availability', {
        'ids': ['p1'],
        'available': false,
      }),
    );
    expect(
      tester
          .widget<SwitchListTile>(
            find.widgetWithText(SwitchListTile, 'Special burger'),
          )
          .value,
      isFalse,
    );
    await unmount(tester);
  });

  testWidgets('each product shows its photo, or its picture without one', (
    tester,
  ) async {
    fakes.api.productList = [
      product('p1', 'Burger').copyWith(
        iconKey: 'burger',
        thumbnailUrl: 'https://img.test/small.webp',
      ),
      product('p2', 'Mango juice').copyWith(iconKey: 'juice'),
    ];
    await pumpStore(tester, fakes);
    await openProducts(tester);

    AgItemImage imageOf(String name) => tester.widget(
      find.descendant(
        of: find.widgetWithText(SwitchListTile, name),
        matching: find.byType(AgItemImage),
      ),
    );
    expect(imageOf('Burger').url, 'https://img.test/small.webp');
    expect(imageOf('Mango juice').url, isNull);
    expect(imageOf('Mango juice').icon, ItemIconKey.fromWire('juice'));
    await unmount(tester);
  });

  testWidgets('search narrows the list; "all shown" sends only those', (
    tester,
  ) async {
    await pumpStore(tester, fakes);
    await openProducts(tester);

    await tester.enterText(find.byType(TextField), 'BURGER');
    await tester.pump();
    expect(find.byType(SwitchListTile), findsNWidgets(2));
    expect(find.text('Mango juice'), findsNothing);

    // Marking sold out asks first; Cancel changes nothing.
    await tester.tap(find.text('Mark all shown sold out'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.textContaining('Products: 2.'), findsOneWidget);
    await tester.tap(find.text('Cancel'));
    await tester.pump(const Duration(milliseconds: 300));
    expect(fakes.api.calls, isEmpty);

    await tester.tap(find.text('Mark all shown sold out'));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Mark sold out'));
    await tester.pump(const Duration(milliseconds: 300));
    await pumpABit(tester);
    expect(
      fakes.api.calls.single,
      isCall('availability', {
        'ids': ['p1', 'p2'],
        'available': false,
      }),
    );

    await tester.enterText(find.byType(TextField), 'pizza');
    await tester.pump();
    expect(find.text('No products match "pizza".'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('a failed save puts the switch back and says so', (tester) async {
    fakes.api.writeFailure = const NoConnectionFailure();
    await pumpStore(tester, fakes);
    await openProducts(tester);

    await tester.tap(find.widgetWithText(SwitchListTile, 'Mango juice'));
    await pumpABit(tester);
    await pumpABit(tester);

    expect(find.text("Couldn't save. Try again."), findsOneWidget);
    expect(
      tester
          .widget<SwitchListTile>(
            find.widgetWithText(SwitchListTile, 'Mango juice'),
          )
          .value,
      isFalse,
    );
    await unmount(tester);
  });

  testWidgets('no products yet links to the web portal', (tester) async {
    fakes.api.productList = [];
    await pumpStore(tester, fakes);
    await openProducts(tester);

    expect(find.textContaining('No products yet'), findsOneWidget);
    await tester.tap(find.text('Open the web portal'));
    await pumpABit(tester);
    expect(fakes.opened, [Uri.parse('https://portal.test')]);
    await unmount(tester);
  });

  test('filterProducts ignores case and spaces', () {
    final all = [product('a', 'Tibs'), product('b', 'Shiro')];
    expect(filterProducts(all, '  tib ').map((p) => p.id), ['a']);
    expect(filterProducts(all, ''), all);
  });
}
