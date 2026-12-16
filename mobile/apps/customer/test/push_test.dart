import 'package:core/core.dart';
import 'package:customer/src/push/push_service.dart';
import 'package:customer/src/routes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/order_harness.dart';

void main() {
  testWidgets('signed in: asks for permission, then registers the token', (
    tester,
  ) async {
    final fakes = OrderFakes();
    final push = FakePushMessaging(fakes.log);
    addTearDown(push.close);
    await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      push: push,
      services: [pushServiceProvider],
    );

    expect(fakes.log, ['permission', 'register tok-1 android customer']);

    // A rotated token is registered too.
    push.refresh.add('tok-2');
    await pumpABit(tester);
    expect(fakes.log.last, 'register tok-2 android customer');
  });

  testWidgets('signed out: nothing is registered', (tester) async {
    final fakes = OrderFakes();
    final push = FakePushMessaging(fakes.log);
    addTearDown(push.close);
    await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      push: push,
      services: [pushServiceProvider],
    );
    push.refresh.add('tok-2');
    await pumpABit(tester);
    expect(fakes.log, isEmpty);
  });

  testWidgets('sign-out removes the token before the logout call', (
    tester,
  ) async {
    final fakes = OrderFakes();
    final push = FakePushMessaging(fakes.log);
    addTearDown(push.close);
    final (_, container) = await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      push: push,
      services: [pushServiceProvider],
    );
    fakes.log.clear();

    await container.read(sessionProvider.notifier).signOut();
    await pumpABit(tester);

    expect(fakes.log, ['unregister tok-1', 'delete token', 'logout']);
  });

  testWidgets('session expired: the token is deleted on the device', (
    tester,
  ) async {
    final fakes = OrderFakes();
    final push = FakePushMessaging(fakes.log);
    addTearDown(push.close);
    final (_, container) = await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      push: push,
      services: [pushServiceProvider],
    );
    fakes.log.clear();

    container.read(sessionProvider.notifier).onSessionExpired();
    await pumpABit(tester);

    expect(fakes.log, ['delete token']);
  });

  testWidgets('foreground: a snack bar whose View opens the order', (
    tester,
  ) async {
    final fakes = OrderFakes(
      orders: FakeOrderApi(orders: {'o1': orderDetail()}),
    );
    final push = FakePushMessaging(fakes.log);
    addTearDown(push.close);
    final (_, container) = await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      push: push,
      services: [pushServiceProvider],
    );

    push.foreground.add(
      const PushNotification(
        title: 'Your order is on the way',
        body: 'AD-7K3Q9',
        data: {'type': 'order_on_the_way', 'order_id': 'o1'},
      ),
    );
    // Let the snack bar finish sliding in before tapping it. It starts a
    // frame or two after it is shown, so pump in steps (1 s in all, well
    // under its 4 s display time).
    for (var i = 0; i < 10; i++) {
      await tester.pump(const Duration(milliseconds: 100));
    }
    expect(find.text('Your order is on the way\nAD-7K3Q9'), findsOneWidget);

    await tester.tap(find.text('View'));
    await pumpABit(tester);
    expect(container.read(deepLinkProvider), '/orders/o1');
  });

  testWidgets('background tap and the notification that started the app '
      'open their order', (tester) async {
    final fakes = OrderFakes();
    final push = FakePushMessaging(
      fakes.log,
      initial: const PushNotification(data: {'order_id': 'o7'}),
    );
    addTearDown(push.close);
    final (_, container) = await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      push: push,
      services: [pushServiceProvider],
    );
    expect(container.read(deepLinkProvider), '/orders/o7');

    container.read(deepLinkProvider.notifier).take();
    push.opened.add(const PushNotification(data: {'order_id': 'o8'}));
    await pumpABit(tester);
    expect(container.read(deepLinkProvider), '/orders/o8');

    // No order: nothing to open.
    container.read(deepLinkProvider.notifier).take();
    push.opened.add(const PushNotification(data: {'type': 'promo'}));
    await pumpABit(tester);
    expect(container.read(deepLinkProvider), isNull);
  });

  test('deep links wait until onboarding is done', () {
    expect(customerCanOpenDeepLink('/'), isTrue);
    expect(customerCanOpenDeepLink('/orders'), isTrue);
    for (final location in [
      '/splash',
      '/welcome',
      '/sign-in',
      '/sign-in/code',
      '/add-phone',
      '/location',
      '/location/map',
    ]) {
      expect(customerCanOpenDeepLink(location), isFalse, reason: location);
    }
  });

  test('a notification leads to its order', () {
    expect(
      const PushNotification(data: {'order_id': 'o1'}).location,
      '/orders/o1',
    );
    expect(const PushNotification(data: {'order_id': ''}).location, isNull);
    expect(const PushNotification().location, isNull);
  });

  testWidgets('push off (no Firebase): nothing happens', (tester) async {
    final fakes = OrderFakes();
    await pumpOrderApp(
      tester,
      fakes,
      location: '/',
      signedIn: true,
      services: [pushServiceProvider],
    );
    expect(fakes.log, isEmpty);
    expect(find.byType(SnackBar), findsNothing);
  });
}
