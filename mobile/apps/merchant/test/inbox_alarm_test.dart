import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:merchant/src/alarm/order_alarm.dart';
import 'package:merchant/src/orders/order_providers.dart';
import 'package:merchant/src/push/push_service.dart';

import 'support/harness.dart';

void main() {
  testWidgets('tabs count orders by stage; New shows time to auto-reject', (
    tester,
  ) async {
    final fakes = StoreFakes()
      ..api.orderList = [
        summary('1'),
        summary('2', status: OrderStatus.accepted, acceptedAt: storeNow),
        summary('3', status: OrderStatus.preparing, acceptedAt: storeNow),
        summary('4', status: OrderStatus.readyForPickup),
      ];
    await pumpStore(
      tester,
      fakes,
      prefs: {
        'store.acknowledged_orders': ['1'],
      },
    );

    expect(find.text('New, 1'), findsOneWidget);
    expect(find.text('Preparing, 2'), findsOneWidget);
    expect(find.text('Ready, 1'), findsOneWidget);
    expect(find.text('Order #AD-1'), findsOneWidget);
    expect(find.text('Auto-reject in 4:00'), findsOneWidget);

    fakes.now = storeNow.add(const Duration(minutes: 3, seconds: 30));
    await tester.pump(const Duration(seconds: 1));
    expect(find.text('Auto-reject in 0:30'), findsOneWidget);

    await tester.tap(find.text('Preparing, 2'));
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pump(const Duration(milliseconds: 400));
    expect(find.text('Order #AD-2'), findsOneWidget);
    expect(find.text('Ready by 12:20 PM'), findsNWidgets(2));
    await unmount(tester);
  });

  testWidgets('an empty tab says what shows up there', (tester) async {
    final fakes = StoreFakes();
    await pumpStore(tester, fakes);

    expect(
      find.text('No new orders. New orders ring and show up here.'),
      findsOneWidget,
    );
    expect(fakes.alarm.log, isEmpty);
    await unmount(tester);
  });

  testWidgets('a new order rings and covers the screen until acknowledged', (
    tester,
  ) async {
    final fakes = StoreFakes()..api.orderList = [summary('1')];
    final (router, container) = await pumpStore(tester, fakes);

    expect(fakes.alarm.log, ['ring 1 AD-1']);
    expect(find.text('New order'), findsOneWidget);
    expect(find.text('Stop the sound and view'), findsOneWidget);

    await tester.tap(find.text('Stop the sound and view'));
    await pumpABit(tester);
    await pumpABit(tester);

    expect(fakes.alarm.log, ['ring 1 AD-1', 'stop']);
    // The only waiting order opens.
    expect(
      router.routerDelegate.currentConfiguration.last.matchedLocation,
      '/orders/1',
    );
    expect(
      container
          .read(sharedPreferencesProvider)
          .getStringList('store.acknowledged_orders'),
      ['1'],
    );
    await unmount(tester);
  });

  testWidgets('an acknowledged order does not ring again; a newer one does', (
    tester,
  ) async {
    final fakes = StoreFakes()..api.orderList = [summary('1')];
    final (_, container) = await pumpStore(
      tester,
      fakes,
      prefs: {
        'store.acknowledged_orders': ['1'],
      },
    );
    expect(fakes.alarm.log, isEmpty);

    fakes.api.orderList = [summary('1'), summary('2')];
    fakes.events.add(
      const RealtimeEvent(
        type: RealtimeEvent.orderUpdated,
        data: {'order_id': '2'},
        eventId: 'e1',
        timestamp: null,
      ),
    );
    await pumpABit(tester);
    await pumpABit(tester);

    expect(fakes.alarm.log, ['ring 1 AD-2']);
    expect(container.read(newOrderAlarmProvider).ringing.map((o) => o.id), [
      '2',
    ]);
    await unmount(tester);
  });

  testWidgets('the alarm stops when the order is answered elsewhere', (
    tester,
  ) async {
    final fakes = StoreFakes()..api.orderList = [summary('1'), summary('2')];
    await pumpStore(tester, fakes);
    expect(fakes.alarm.log, ['ring 2 -']);
    expect(find.text('2 new orders'), findsOneWidget);

    // Accepted on another tablet, rejected by the timeout.
    fakes.api.orderList = [
      summary('1', status: OrderStatus.accepted, acceptedAt: storeNow),
      summary('2', status: OrderStatus.rejected),
    ];
    fakes.events.add(
      const RealtimeEvent(
        type: RealtimeEvent.orderUpdated,
        data: {},
        eventId: 'e2',
        timestamp: null,
      ),
    );
    await pumpABit(tester);
    await pumpABit(tester);

    expect(fakes.alarm.log, ['ring 2 -', 'stop']);
    expect(find.text('Stop the sound and view'), findsNothing);
    await unmount(tester);
  });

  testWidgets('a foreground new-order push rings at once and reloads', (
    tester,
  ) async {
    final messaging = FakeMessaging();
    addTearDown(messaging.close);
    final fakes = StoreFakes()..messaging = messaging;
    await pumpStore(tester, fakes);
    expect(fakes.devices.log, ['register fcm-1 merchant']);
    final before = fakes.api.listCalls;

    fakes.api.orderList = [summary('9')];
    messaging.foreground.add(
      const StorePush({
        'type': 'new_order',
        'order_id': '9',
        'short_code': 'AD-9',
      }),
    );
    await pumpABit(tester);
    await pumpABit(tester);

    expect(fakes.alarm.log.first, 'ring 1 AD-9');
    expect(fakes.api.listCalls, greaterThan(before));
    expect(find.text('Stop the sound and view'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('signing out silences the alarm', (tester) async {
    final fakes = StoreFakes()..api.orderList = [summary('1')];
    final (_, container) = await pumpStore(tester, fakes);

    await container.read(sessionProvider.notifier).signOut();
    await pumpABit(tester);

    expect(fakes.alarm.log, ['ring 1 AD-1', 'stop']);
    await unmount(tester);
  });

  testWidgets('a tablet gets a side rail with the new-order badge', (
    tester,
  ) async {
    final fakes = StoreFakes()..api.orderList = [summary('1')];
    await pumpStore(
      tester,
      fakes,
      tablet: true,
      prefs: {
        'store.acknowledged_orders': ['1'],
      },
    );

    expect(find.byType(NavigationRail), findsOneWidget);
    expect(find.byType(NavigationBar), findsNothing);
    expect(find.widgetWithText(Badge, '1'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('notifications off shows a warning that asks for them', (
    tester,
  ) async {
    final fakes = StoreFakes()..alarm.notifications = false;
    await pumpStore(tester, fakes);

    expect(find.textContaining('Notifications are off'), findsOneWidget);
    await tester.tap(find.text('Allow'));
    await pumpABit(tester);

    expect(fakes.alarm.log, ['ask notifications']);
    expect(find.textContaining('Notifications are off'), findsNothing);
    await unmount(tester);
  });

  test('completed statuses cover everything that left the kitchen', () {
    expect(completedStatuses, contains(OrderStatus.pickedUp));
    expect(completedStatuses, isNot(contains(OrderStatus.readyForPickup)));
  });

  testWidgets('the alarm lays out with 200 % text', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final fakes = StoreFakes()..api.orderList = [summary('1')];
    await pumpStore(tester, fakes);

    expect(tester.takeException(), isNull);
    expect(find.textContaining('Auto-reject in'), findsWidgets);
    expect(find.text('Stop the sound and view'), findsOneWidget);
    await unmount(tester);
  });
}
