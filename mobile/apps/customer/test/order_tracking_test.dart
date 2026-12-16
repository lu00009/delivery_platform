import 'package:core/core.dart';
import 'package:customer/src/orders/order_providers.dart';
import 'package:customer/src/orders/tracking_map.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/order_harness.dart';

Future<void> _scrollTo(WidgetTester tester, Finder finder) => tester
    .scrollUntilVisible(finder, 200, scrollable: find.byType(Scrollable).first);

Finder _dialogButton(String label) => find.descendant(
  of: find.byType(AlertDialog),
  matching: find.widgetWithText(FilledButton, label),
);

OrderFakes _fakes(OrderDetail order) =>
    OrderFakes(orders: FakeOrderApi(orders: {order.id: order}));

void main() {
  testWidgets('shows the status, prep estimate and timeline in Addis Ababa '
      'time', (tester) async {
    final fakes = _fakes(
      orderDetail(prepReadyAt: DateTime.utc(2026, 12, 15, 9, 20)),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    expect(find.text('Order #AD-7K3Q9'), findsOneWidget);
    expect(find.text('Preparing'), findsWidgets);
    // 09:20 UTC is 12:20 in Addis Ababa.
    expect(find.textContaining('Ready around 12:20 PM'), findsOneWidget);
    expect(find.textContaining('Looking for a courier'), findsOneWidget);
    // Timeline: placed 08:30 UTC = 11:30 in Addis Ababa.
    await _scrollTo(tester, find.text('Awaiting payment'));
    expect(find.text('11:30 AM'), findsOneWidget);
    expect(find.text('11:34 AM'), findsOneWidget);
  });

  testWidgets('courier card with vehicle and rating; Call dials the number '
      'the API gives', (tester) async {
    final fakes = _fakes(
      orderDetail(
        status: OrderStatus.courierAssigned,
        dispatch: DispatchStatus.assigned,
        courier: courierChaltu,
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    expect(find.text('Chaltu Tadesse'), findsOneWidget);
    expect(find.text('Motorbike'), findsOneWidget);
    expect(find.text('4.8 (31)'), findsOneWidget);
    await tester.tap(find.byTooltip('Call courier'));
    await pumpABit(tester);
    expect(fakes.dialed, ['+251922334455']);
  });

  testWidgets('no call button without a phone; a failed call says so', (
    tester,
  ) async {
    final fakes = _fakes(
      orderDetail(
        status: OrderStatus.delivered,
        courier: courierChaltu.copyWith(phone: null),
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(find.byTooltip('Call courier'), findsNothing);

    fakes.orders.orders['o1'] = orderDetail(
      status: OrderStatus.onTheWay,
      courier: courierChaltu,
    );
    fakes.dialSucceeds = false;
    fakes.emit('order.updated', {'order_id': 'o1'});
    await pumpABit(tester);
    await _scrollTo(tester, find.byTooltip('Call courier'));
    await tester.tap(find.byTooltip('Call courier'));
    await pumpABit(tester);
    expect(find.text("Couldn't start the call."), findsOneWidget);
  });

  testWidgets('delivery code: large digits, not selectable, read as one '
      'label', (tester) async {
    final semantics = tester.ensureSemantics();
    final fakes = _fakes(
      orderDetail(
        status: OrderStatus.onTheWay,
        courier: courierChaltu,
        otp: '4821',
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    final code = find.byKey(const ValueKey('delivery-code'));
    expect(code, findsOneWidget);
    for (final digit in ['4', '8', '2', '1']) {
      expect(
        find.descendant(of: code, matching: find.text(digit)),
        findsOneWidget,
      );
    }
    expect(
      find.descendant(of: code, matching: find.byType(SelectableText)),
      findsNothing,
    );
    // Read out as one label, digit by digit.
    expect(tester.getSemantics(code).label, contains('Delivery code 4 8 2 1'));
    semantics.dispose();
  });

  testWidgets('the map shows only while the courier carries the order, and '
      'courier.location events move the marker', (tester) async {
    final fakes = _fakes(
      orderDetail(status: OrderStatus.courierAssigned, courier: courierChaltu),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(find.byType(TrackingMap), findsNothing);

    fakes.orders.orders['o1'] = orderDetail(
      status: OrderStatus.pickedUp,
      courier: courierChaltu.copyWith(
        latitude: 8.54,
        longitude: 39.26,
        locationAt: orderNow,
      ),
    );
    fakes.emit('order.updated', {'order_id': 'o1'});
    await pumpABit(tester);
    TrackingMap map() => tester.widget(find.byType(TrackingMap));
    expect(map().courier, const GeoPoint(8.54, 39.26));

    final gets = fakes.orders.gets.length;
    fakes.emit('courier.location', {
      'order_id': 'o1',
      'lat': 8.545,
      'lng': 39.265,
      'recorded_at': orderNow
          .add(const Duration(seconds: 10))
          .toIso8601String(),
    });
    await pumpABit(tester);
    expect(map().courier, const GeoPoint(8.545, 39.265));
    // Moving the marker needs no reload.
    expect(fakes.orders.gets, hasLength(gets));

    // An older point (events can arrive out of order) is ignored.
    fakes.emit('courier.location', {
      'order_id': 'o1',
      'lat': 8.5,
      'lng': 39.2,
      'recorded_at': orderNow.toIso8601String(),
    });
    await pumpABit(tester);
    expect(map().courier, const GeoPoint(8.545, 39.265));
  });

  testWidgets('order.updated for this order reloads it; events for other '
      'orders do not', (tester) async {
    final fakes = _fakes(orderDetail());
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(fakes.orders.gets, ['o1']);

    fakes.emit('order.updated', {'order_id': 'o2'});
    await pumpABit(tester);
    expect(fakes.orders.gets, ['o1']);

    fakes.orders.orders['o1'] = orderDetail(status: OrderStatus.readyForPickup);
    fakes.emit('order.updated', {'order_id': 'o1'});
    await pumpABit(tester);
    expect(fakes.orders.gets, ['o1', 'o1']);
    expect(find.text('Ready for pickup'), findsWidgets);
  });

  testWidgets('while the realtime connection is up there is no polling', (
    tester,
  ) async {
    final fakes = _fakes(orderDetail());
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    await tester.pump(OrderTracker.pollEvery * 3);
    expect(fakes.orders.gets, ['o1']);
    expect(find.textContaining('Live updates are paused'), findsNothing);
  });

  testWidgets('disconnected: polls every 15 s and says so; stops when the '
      'connection is back', (tester) async {
    final fakes = _fakes(orderDetail())
      ..initialStatus = RealtimeStatus.disconnected;
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(find.textContaining('Live updates are paused'), findsOneWidget);

    await tester.pump(const Duration(seconds: 14));
    expect(fakes.orders.gets, hasLength(1));
    await tester.pump(const Duration(seconds: 1));
    expect(fakes.orders.gets, hasLength(2));
    await tester.pump(OrderTracker.pollEvery);
    expect(fakes.orders.gets, hasLength(3));

    fakes.status.add(RealtimeStatus.connected);
    await pumpABit(tester);
    await tester.pump(OrderTracker.pollEvery * 2);
    expect(fakes.orders.gets, hasLength(3));
    expect(find.textContaining('Live updates are paused'), findsNothing);
  });

  testWidgets('polling pauses in the background and reloads on return', (
    tester,
  ) async {
    final fakes = _fakes(orderDetail())
      ..initialStatus = RealtimeStatus.disconnected;
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
    await tester.pump(OrderTracker.pollEvery * 4);
    expect(fakes.orders.gets, hasLength(1));

    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.hidden);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.inactive);
    tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
    await pumpABit(tester);
    expect(fakes.orders.gets, hasLength(2));
    await tester.pump(OrderTracker.pollEvery);
    expect(fakes.orders.gets, hasLength(3));
  });

  testWidgets('no polling once the order is final', (tester) async {
    final fakes = _fakes(orderDetail(status: OrderStatus.delivered))
      ..initialStatus = RealtimeStatus.disconnected;
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    await tester.pump(OrderTracker.pollEvery * 3);
    expect(fakes.orders.gets, hasLength(1));
    expect(find.textContaining('Live updates are paused'), findsNothing);
  });

  testWidgets('a failed reload keeps the order shown', (tester) async {
    final fakes = _fakes(orderDetail());
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    fakes.orders.getFailure = const NoConnectionFailure();
    fakes.emit('order.updated', {'order_id': 'o1'});
    await pumpABit(tester);
    expect(find.text('Order #AD-7K3Q9'), findsOneWidget);
    expect(find.text("You're offline"), findsNothing);
  });

  testWidgets('loading fails: error state with Retry', (tester) async {
    final fakes = _fakes(orderDetail());
    fakes.orders.getFailure = const ServerFailure(
      statusCode: 404,
      code: 'ORDER_NOT_FOUND',
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(find.text("We couldn't find this order."), findsOneWidget);

    fakes.orders.getFailure = null;
    await tester.tap(find.text('Try again'));
    await pumpABit(tester);
    expect(find.text('Order #AD-7K3Q9'), findsOneWidget);
  });

  testWidgets('offline first load: offline state', (tester) async {
    final fakes = _fakes(orderDetail());
    fakes.orders.getFailure = const NoConnectionFailure();
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    expect(find.text("You're offline"), findsOneWidget);
  });

  testWidgets('items and receipt with the payment reference', (tester) async {
    final fakes = _fakes(orderDetail(status: OrderStatus.delivered));
    await pumpOrderApp(tester, fakes, location: '/orders/o1');

    await _scrollTo(tester, find.text('Special burger'));
    expect(find.text('Large'), findsOneWidget);
    expect(find.text('No onions'), findsOneWidget);
    await _scrollTo(tester, find.text('TB-778812'));
    expect(find.text('Payment reference'), findsOneWidget);
    expect(find.text('telebirr'), findsOneWidget);
    expect(find.text('ETB 305.00'), findsOneWidget);
    // One payment for this order alone: no "shared payment" note.
    expect(find.textContaining('One payment of'), findsNothing);
  });

  testWidgets('a checkout paid once for several orders says so', (
    tester,
  ) async {
    final fakes = _fakes(
      orderDetail(
        status: OrderStatus.delivered,
        payment: const OrderPayment(
          method: PaymentMethod.chapa,
          reference: 'DP-1',
          amountSantim: 60000,
        ),
      ),
    );
    await pumpOrderApp(tester, fakes, location: '/orders/o1');
    await _scrollTo(tester, find.textContaining('One payment of'));
    expect(
      find.text(
        'One payment of ETB 600.00 covered all the orders of this checkout.',
      ),
      findsOneWidget,
    );
  });

  group('cancel', () {
    testWidgets('hidden unless the API says the order can be cancelled', (
      tester,
    ) async {
      final fakes = _fakes(orderDetail());
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      await _scrollTo(tester, find.text('Report a problem'));
      expect(find.text('Cancel order'), findsNothing);
    });

    testWidgets('asks for a reason, cancels and shows the result', (
      tester,
    ) async {
      final fakes = _fakes(
        orderDetail(
          status: OrderStatus.paymentConfirmed,
          dispatch: DispatchStatus.notStarted,
          canCancel: true,
        ),
      );
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      await _scrollTo(tester, find.text('Cancel order'));
      await tester.tap(find.text('Cancel order'));
      await pumpABit(tester);

      // The reason is required.
      await tester.tap(_dialogButton('Cancel order'));
      await pumpABit(tester);
      expect(find.text('Please give a reason.'), findsOneWidget);
      expect(fakes.orders.cancels, isEmpty);

      await tester.enterText(find.byType(TextField), '  Ordered twice ');
      await tester.tap(_dialogButton('Cancel order'));
      await pumpABit(tester);
      await pumpABit(tester);

      expect(fakes.orders.cancels, [(orderId: 'o1', reason: 'Ordered twice')]);
      expect(find.text('Your order was cancelled.'), findsOneWidget);
      await tester.drag(find.byType(Scrollable).first, const Offset(0, 3000));
      await pumpABit(tester);
      expect(find.text('Cancelled'), findsWidgets);
      expect(find.text('Reason: Ordered twice'), findsOneWidget);
    });

    testWidgets('too late: the error is shown in the dialog', (tester) async {
      final fakes = _fakes(orderDetail(canCancel: true));
      fakes.orders.cancelFailure = const ServerFailure(
        statusCode: 409,
        code: 'INVALID_TRANSITION',
      );
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      await _scrollTo(tester, find.text('Cancel order'));
      await tester.tap(find.text('Cancel order'));
      await pumpABit(tester);
      await tester.enterText(find.byType(TextField), 'Too slow');
      await tester.tap(_dialogButton('Cancel order'));
      await pumpABit(tester);

      expect(
        find.text("This order has moved on and can't be changed now."),
        findsOneWidget,
      );
    });
  });

  group('rating', () {
    OrderDetail delivered({
      List<ReviewTarget> reviewed = const [],
      Duration ago = const Duration(hours: 1),
      OrderCourier? courier = courierChaltu,
    }) {
      final at = orderNow.subtract(ago);
      return orderDetail(
        status: OrderStatus.delivered,
        courier: courier,
        reviewed: reviewed,
        history: [
          change(
            OrderStatus.pendingPayment,
            at.subtract(const Duration(hours: 1)),
          ),
          change(OrderStatus.delivered, at, from: OrderStatus.onTheWay),
        ],
      );
    }

    testWidgets('rates the merchant with stars and a comment', (tester) async {
      final fakes = _fakes(delivered());
      await pumpOrderApp(tester, fakes, location: '/orders/o1');

      expect(find.text('Rate Abebe Burgers'), findsOneWidget);
      expect(find.text('Rate your courier'), findsOneWidget);
      await tester.tap(find.text('Rate Abebe Burgers'));
      await tester.pumpAndSettle();

      // Stars are required.
      await tester.tap(find.text('Send rating'));
      await pumpABit(tester);
      expect(find.text('Choose 1 to 5 stars.'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('star-4')));
      await tester.enterText(find.byType(TextField), ' Tasty and hot ');
      await tester.tap(find.text('Send rating'));
      await tester.pumpAndSettle();

      expect(fakes.orders.reviews, [
        (
          orderId: 'o1',
          target: ReviewTarget.merchant,
          rating: 4,
          comment: 'Tasty and hot',
        ),
      ]);
      expect(find.text('Thanks for your rating!'), findsOneWidget);
      // Reloaded: the merchant is marked as rated, the courier still open.
      expect(find.text('Rated, thank you'), findsOneWidget);
      expect(find.text('Rate your courier'), findsOneWidget);
    });

    testWidgets('no courier row when no courier delivered it', (tester) async {
      final fakes = _fakes(delivered(courier: null));
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      expect(find.text('Rate Abebe Burgers'), findsOneWidget);
      expect(find.text('Rate your courier'), findsNothing);
    });

    testWidgets('hidden 7 days after delivery when nothing was rated', (
      tester,
    ) async {
      final fakes = _fakes(delivered(ago: const Duration(days: 8)));
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      expect(find.text('Rate Abebe Burgers'), findsNothing);
    });

    testWidgets('not offered before delivery', (tester) async {
      final fakes = _fakes(orderDetail(courier: courierChaltu));
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      expect(find.text('Rate Abebe Burgers'), findsNothing);
    });

    testWidgets('window closed on the server: the reason is shown', (
      tester,
    ) async {
      final fakes = _fakes(delivered());
      fakes.orders.reviewFailure = const ServerFailure(
        statusCode: 409,
        code: 'REVIEW_WINDOW_CLOSED',
      );
      await pumpOrderApp(tester, fakes, location: '/orders/o1');
      await tester.tap(find.text('Rate your courier'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('star-5')));
      await tester.tap(find.text('Send rating'));
      await pumpABit(tester);
      expect(
        find.text('Ratings are closed for this order (7 days after delivery).'),
        findsOneWidget,
      );
    });
  });
}
