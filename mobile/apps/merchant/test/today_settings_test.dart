import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:merchant/src/today/today_screen.dart';

import 'support/harness.dart';

void main() {
  testWidgets("the owner sees today's sales and earnings", (tester) async {
    final fakes = StoreFakes()
      ..api.orderList = [
        summary('1', status: OrderStatus.delivered, subtotal: 30000),
        summary('2', status: OrderStatus.preparing, subtotal: 20000),
        summary('3', status: OrderStatus.rejected, subtotal: 99900),
      ]
      ..api.earningsResult = const MerchantEarnings(
        totals: EarningsTotals(
          orderCount: 1,
          grossSantim: 30000,
          commissionSantim: 3000,
          refundsSantim: 0,
          adjustmentsSantim: 0,
          netSantim: 27000,
          payoutsSantim: 0,
        ),
        pendingPayoutSantim: 81000,
      );
    await pumpStore(
      tester,
      fakes,
      prefs: {'store.acknowledged_orders': <String>[]},
    );
    await tester.tap(find.text('Today').last);
    await pumpABit(tester);
    await pumpABit(tester);

    expect(find.text('ETB 500.00'), findsOneWidget); // sales, rejected left out
    expect(find.text('ETB 270.00'), findsOneWidget); // net
    expect(find.text('ETB 810.00'), findsOneWidget); // pending payout
    final args = fakes.api.earningsCalls.first;
    // 12:00 in Addis Ababa on 15 December.
    expect(args['from'], DateTime.utc(2026, 12, 15));
    await unmount(tester);
  });

  testWidgets('staff see sales but not earnings', (tester) async {
    final fakes = StoreFakes(role: UserRole.merchantStaff)
      ..api.stores = {null: store(owner: false)};
    await pumpStore(tester, fakes);
    await tester.tap(find.text('Today').last);
    await pumpABit(tester);

    expect(find.text('Only the store owner can see earnings.'), findsOneWidget);
    expect(fakes.api.earningsCalls, isEmpty);
    await unmount(tester);
  });

  testWidgets('the counts of the day are boxes of one size', (tester) async {
    await pumpStore(tester, StoreFakes());
    await tester.tap(find.text('Today').last);
    await pumpABit(tester);
    await pumpABit(tester);

    Size box(String label) => tester.getSize(
      find.ancestor(of: find.text(label), matching: find.byType(AgCard)).first,
    );
    expect(box('In progress'), box('Rejected or cancelled'));
    await unmount(tester);
  });

  testWidgets('the appearance is chosen from a list and saved', (tester) async {
    final (_, container) = await pumpStore(tester, StoreFakes());
    await tester.tap(find.text('Settings'));
    await pumpABit(tester);
    await tester.drag(find.text('Language'), const Offset(0, -600));
    await pumpABit(tester);
    await tester.tap(find.text('Dark'));
    await pumpABit(tester);

    expect(container.read(themeModeProvider), ThemeMode.dark);
    await unmount(tester);
  });

  testWidgets('keep the screen on is saved and applied', (tester) async {
    final fakes = StoreFakes();
    final (_, container) = await pumpStore(tester, fakes);
    expect(fakes.wake, [false]);

    await tester.tap(find.text('Settings'));
    await pumpABit(tester);
    await tester.tap(find.text('Keep the screen on'));
    await pumpABit(tester);

    expect(fakes.wake, [false, true]);
    expect(
      container.read(sharedPreferencesProvider).getBool('store.keep_awake'),
      isTrue,
    );
    await unmount(tester);
  });

  testWidgets('closing the store asks first; opening does not', (tester) async {
    final fakes = StoreFakes();
    await pumpStore(tester, fakes);
    expect(find.text('Open'), findsOneWidget);

    await tester.tap(find.byType(Switch));
    await tester.pump(const Duration(milliseconds: 300));
    expect(find.text('Stop taking new orders?'), findsOneWidget);
    await tester.tap(find.text('Close store'));
    await tester.pump(const Duration(milliseconds: 300));
    await pumpABit(tester);

    expect(
      fakes.api.calls.single,
      isCall('store', {'open': false, 'merchant_id': 'm1'}),
    );
    expect(find.text('Closed'), findsOneWidget);

    await tester.tap(find.byType(Switch));
    await pumpABit(tester);
    expect(
      fakes.api.calls.last,
      isCall('store', {'open': true, 'merchant_id': 'm1'}),
    );
    await unmount(tester);
  });

  testWidgets('a refused store switch stays put and says why', (tester) async {
    final fakes = StoreFakes()..api.stores = {null: store(isOpen: false)};
    await pumpStore(tester, fakes);
    fakes.api.writeFailure = const NoConnectionFailure();

    await tester.tap(find.byType(Switch));
    await pumpABit(tester);

    expect(find.text('Closed'), findsOneWidget);
    expect(
      find.text("Couldn't change the store's status. Try again."),
      findsOneWidget,
    );
    await unmount(tester);
  });

  test('TodaySales leaves rejected, cancelled and failed out', () {
    final sales = TodaySales.of([
      summary('1', status: OrderStatus.delivered, subtotal: 100),
      summary('2', status: OrderStatus.accepted, subtotal: 200),
      summary('3', status: OrderStatus.cancelled, subtotal: 400),
      summary('4', status: OrderStatus.failed, subtotal: 800),
    ]);
    expect(sales.orderCount, 2);
    expect(sales.sales, const Money(300));
    expect(sales.inProgress, 1);
    expect(sales.dropped, 2);
  });
}
