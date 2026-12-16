import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/order_harness.dart';

void main() {
  testWidgets('active orders first, then past ones; a tap opens the order', (
    tester,
  ) async {
    final fakes = OrderFakes(
      orders: FakeOrderApi(
        orders: {'o2': orderDetail(id: 'o2')},
        history: [
          summary('o1', merchant: 'Kebede Pharmacy'),
          summary('o2', status: OrderStatus.onTheWay),
          summary('o3', status: OrderStatus.cancelled, merchant: 'Shop 3'),
        ],
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders');

    expect(find.text('Active'), findsOneWidget);
    expect(find.text('Past orders'), findsOneWidget);
    final active = tester.getTopLeft(find.text('Abebe Burgers')).dy;
    final past = tester.getTopLeft(find.text('Kebede Pharmacy')).dy;
    expect(tester.getTopLeft(find.text('Active')).dy, lessThan(active));
    expect(active, lessThan(tester.getTopLeft(find.text('Past orders')).dy));
    expect(tester.getTopLeft(find.text('Past orders')).dy, lessThan(past));

    await tester.tap(find.text('Abebe Burgers'));
    await pumpABit(tester);
    await pumpABit(tester);
    expect(find.text('Order #AD-7K3Q9'), findsOneWidget);
  });

  testWidgets('no orders: empty state', (tester) async {
    await pumpOrderApp(tester, OrderFakes(), location: '/orders');
    expect(find.text('No orders yet'), findsOneWidget);
    expect(find.text('Find something to order'), findsOneWidget);
  });

  testWidgets('loads more pages on scroll', (tester) async {
    final fakes = OrderFakes(
      orders: FakeOrderApi(
        history: [for (var i = 0; i < 25; i++) summary('p$i')],
      ),
    )..orders.historyPageSize = 10;
    await pumpOrderApp(tester, fakes, location: '/orders');

    await tester.scrollUntilVisible(
      find.text('#AD-p24'),
      400,
      scrollable: find.byType(Scrollable).first,
    );
    expect(find.text('#AD-p24'), findsOneWidget);
  });

  testWidgets('an order.updated event reloads the list', (tester) async {
    final fakes = OrderFakes(
      orders: FakeOrderApi(
        history: [summary('o1', status: OrderStatus.preparing)],
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders');
    expect(find.text('Preparing'), findsOneWidget);

    fakes.orders.history = [summary('o1', status: OrderStatus.onTheWay)];
    fakes.emit('order.updated', {'order_id': 'o1'});
    await pumpABit(tester);
    await pumpABit(tester);
    expect(find.text('On the way'), findsOneWidget);
  });
}
