import 'dart:async';

import 'package:core/core.dart';
import 'package:courier/src/delivery/delivery_controller.dart';
import 'package:courier/src/delivery/delivery_models.dart';
import 'package:courier/src/part2_routes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/part2_fakes.dart';

final arrived = DateTime.utc(2026, 12, 15, 9, 5);

Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.pump();
  }
}

Future<void> tapKey(WidgetTester tester, String key) async {
  await tester.ensureVisible(find.byKey(ValueKey(key)));
  await tester.tap(find.byKey(ValueKey(key)));
  await settle(tester);
}

void main() {
  part2Test('steps are in order; only the current one can be pressed', (
    tester,
  ) async {
    final api = FakeDeliveryApi()..current = (() => deliveryOf());
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    expect(find.text('Delivery AD-7K3Q9'), findsOneWidget);
    expect(find.text('Arrived at merchant'), findsOneWidget);
    expect(enabled(tester, const ValueKey('step-0')), isTrue);
    expect(find.byKey(const ValueKey('step-1-later')), findsOneWidget);
    expect(find.byKey(const ValueKey('step-2-later')), findsOneWidget);
    expect(find.byKey(const ValueKey('step-3-later')), findsOneWidget);
  });

  part2Test('"Picked up" stays disabled until the order is ready', (
    tester,
  ) async {
    final api = FakeDeliveryApi()
      ..current = (() => deliveryOf(arrivedAtMerchant: arrived));
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    expect(find.byKey(const ValueKey('step-0-done')), findsOneWidget);
    expect(enabled(tester, const ValueKey('step-1')), isFalse);
    expect(find.byKey(const ValueKey('pickup-locked')), findsOneWidget);
    expect(find.text('Being prepared: usually about 20 min.'), findsOneWidget);
  });

  part2Test('the server marking it ready enables "Picked up"', (tester) async {
    final events = StreamController<RealtimeEvent>.broadcast();
    addTearDown(events.close);
    final api = FakeDeliveryApi()
      ..current = (() => deliveryOf(arrivedAtMerchant: arrived));
    await pumpPart2(
      tester,
      deliveryPath,
      await part2Overrides(api: api, events: events.stream),
    );
    await settle(tester);

    api.current = () => deliveryOf(
      status: OrderStatus.readyForPickup,
      arrivedAtMerchant: arrived,
    );
    events.add(
      const RealtimeEvent(
        type: RealtimeEvent.orderUpdated,
        data: {'order_id': 'order-o1'},
        eventId: 'e1',
        timestamp: null,
      ),
    );
    await settle(tester);

    expect(enabled(tester, const ValueKey('step-1')), isTrue);
    expect(find.text('Ready for pickup.'), findsOneWidget);
  });

  part2Test('a step is disabled while in flight; the screen shows the answer', (
    tester,
  ) async {
    final answer = Completer<Delivery>();
    final api = FakeDeliveryApi()..current = (() => deliveryOf());
    api.steps.add(() => answer.future);
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    await tester.tap(find.byKey(const ValueKey('step-0')));
    await tester.pump();
    expect(enabled(tester, const ValueKey('step-0')), isFalse);

    // A second tap while in flight sends nothing.
    await tester.tap(find.byKey(const ValueKey('step-0')));
    await tester.pump();
    expect(api.calls.where((c) => c == 'arrived-at-merchant'), hasLength(1));

    answer.complete(deliveryOf(arrivedAtMerchant: arrived));
    await settle(tester);
    expect(find.byKey(const ValueKey('step-0-done')), findsOneWidget);
    expect(find.byKey(const ValueKey('pickup-locked')), findsOneWidget);
  });

  part2Test('a lost answer shows an error; pressing again is safe', (
    tester,
  ) async {
    final api = FakeDeliveryApi()
      ..current = (() =>
          deliveryOf(status: OrderStatus.onTheWay, arrivedAtMerchant: arrived));
    api.steps
      ..add(() => throw const TimeoutFailure())
      // The first call went through: the server says the step is past.
      ..add(() => throw serverFailure('INVALID_DELIVERY_STEP'));
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    await tapKey(tester, 'step-2');
    expect(find.byKey(const ValueKey('step-error')), findsOneWidget);
    expect(enabled(tester, const ValueKey('step-2')), isTrue);

    api.current = () => deliveryOf(
      status: OrderStatus.onTheWay,
      arrivedAtMerchant: arrived,
      arrivedAtCustomer: arrived,
    );
    await tapKey(tester, 'step-2');

    // No error: the screen shows the server's state, the code entry.
    expect(find.byKey(const ValueKey('step-error')), findsNothing);
    expect(find.byKey(const ValueKey('delivery-code')), findsOneWidget);
  });

  part2Test('ORDER_NOT_READY reloads and says so', (tester) async {
    final api = FakeDeliveryApi()
      ..current = (() => deliveryOf(
        status: OrderStatus.readyForPickup,
        arrivedAtMerchant: arrived,
      ));
    api.steps.add(() => throw serverFailure('ORDER_NOT_READY'));
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    api.current = () =>
        deliveryOf(status: OrderStatus.preparing, arrivedAtMerchant: arrived);
    await tapKey(tester, 'step-1');

    expect(find.text("The order isn't ready yet."), findsOneWidget);
    expect(enabled(tester, const ValueKey('step-1')), isFalse);
  });

  group('delivery code', () {
    Delivery atCustomer({int attemptsLeft = 5}) => deliveryOf(
      status: OrderStatus.onTheWay,
      arrivedAtMerchant: arrived,
      arrivedAtCustomer: arrived,
      attemptsLeft: attemptsLeft,
    );

    part2Test('a wrong code shows the tries left', (tester) async {
      final api = FakeDeliveryApi()..current = (() => atCustomer());
      api.steps.add(
        () => throw serverFailure(
          'INVALID_DELIVERY_OTP',
          status: 422,
          details: {'attempts_left': 3},
        ),
      );
      await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
      await settle(tester);

      await tester.enterText(find.byType(EditableText).first, '1234');
      await settle(tester);
      await tapKey(tester, 'step-3');

      expect(api.calls, contains('deliver 1234'));
      expect(find.text('Wrong code. 3 tries left.'), findsOneWidget);
    });

    part2Test('a locked code asks to contact support', (tester) async {
      final api = FakeDeliveryApi()
        ..current = (() => atCustomer(attemptsLeft: 0));
      await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
      await settle(tester);

      expect(find.byKey(const ValueKey('code-locked')), findsOneWidget);
      expect(find.byKey(const ValueKey('delivery-code')), findsNothing);
    });

    part2Test('the right code completes the delivery', (tester) async {
      final shift = CountingShift();
      final api = FakeDeliveryApi()..current = (() => atCustomer());
      api.steps.add(
        () => deliveryOf(
          status: OrderStatus.delivered,
          arrivedAtMerchant: arrived,
          arrivedAtCustomer: arrived,
        ),
      );
      await pumpPart2(
        tester,
        deliveryPath,
        await part2Overrides(api: api, shift: shift),
      );
      await settle(tester);

      await tester.enterText(find.byType(EditableText).first, '4821');
      await settle(tester);
      await tapKey(tester, 'step-3');

      expect(find.byKey(const ValueKey('delivered')), findsOneWidget);
      expect(find.text('Well done. You earned ETB 45.00.'), findsOneWidget);
      expect(shift.refreshes, greaterThan(0));
    });

    part2Test('a lost answer to the code, then no delivery: delivered', (
      tester,
    ) async {
      final api = FakeDeliveryApi()..current = (() => atCustomer());
      api.steps.add(() => throw serverFailure('INVALID_DELIVERY_STEP'));
      await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
      await settle(tester);
      api.current = () => null;

      await tester.enterText(find.byType(EditableText).first, '4821');
      await settle(tester);
      await tapKey(tester, 'step-3');

      expect(find.byKey(const ValueKey('delivered')), findsOneWidget);
    });
  });

  part2Test('Navigate goes to the merchant, then to the customer', (
    tester,
  ) async {
    final launcher = FakeLauncher();
    final api = FakeDeliveryApi()..current = (() => deliveryOf());
    await pumpPart2(
      tester,
      deliveryPath,
      await part2Overrides(api: api, launcher: launcher),
    );
    await settle(tester);

    await tapKey(tester, 'navigate');
    expect(launcher.opened.single.latitude, 8.54);
    expect(launcher.opened.single.label, 'Adama Burger House');

    api.steps.add(
      () =>
          deliveryOf(status: OrderStatus.onTheWay, arrivedAtMerchant: arrived),
    );
    final container = ProviderScope.containerOf(
      tester.element(find.byType(Scaffold).first),
    );
    await container
        .read(deliveryControllerProvider.notifier)
        .arrivedAtMerchant();
    await settle(tester);
    await tapKey(tester, 'navigate');

    expect(launcher.opened.last.latitude, 8.55);
    expect(launcher.opened.last.longitude, 39.28);
  });

  part2Test('no map app: says so', (tester) async {
    final launcher = FakeLauncher()..result = false;
    final api = FakeDeliveryApi()..current = (() => deliveryOf());
    await pumpPart2(
      tester,
      deliveryPath,
      await part2Overrides(api: api, launcher: launcher),
    );
    await settle(tester);

    await tapKey(tester, 'navigate');

    expect(find.text('No map app could open this place.'), findsOneWidget);
  });

  part2Test('no active delivery: empty state', (tester) async {
    final api = FakeDeliveryApi();
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    expect(find.text('No active delivery'), findsWidgets);
  });

  part2Test('loading failure offers a retry', (tester) async {
    final api = FakeDeliveryApi()
      ..current = (() => throw const NoConnectionFailure());
    await pumpPart2(tester, deliveryPath, await part2Overrides(api: api));
    await settle(tester);

    expect(find.byType(AgErrorState), findsOneWidget);
  });

  group('resume', () {
    part2Test('a restart mid-delivery opens the delivery', (tester) async {
      final api = FakeDeliveryApi()..current = (() => deliveryOf());
      final c = part2Container(await part2Overrides(api: api));
      c.listen(resumeDeliveryProvider, (_, _) {});
      await settle(tester);

      expect(c.read(deepLinkProvider), deliveryPath);
    });

    part2Test('no active delivery: stays home', (tester) async {
      final api = FakeDeliveryApi();
      final c = part2Container(await part2Overrides(api: api));
      c.listen(resumeDeliveryProvider, (_, _) {});
      await settle(tester);

      expect(c.read(deepLinkProvider), isNull);
    });
  });
}
