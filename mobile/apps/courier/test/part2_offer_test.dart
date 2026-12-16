import 'dart:async';

import 'package:core/core.dart';
import 'package:courier/src/offers/offer_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/part2_fakes.dart';

/// A container with the part 2 fakes, its offer controller started.
Future<ProviderContainer> start(
  FakeDeliveryApi api, {
  FakeAlert? alert,
  CountingShift? shift,
  FixedProfile? profile,
  Stream<RealtimeEvent>? events,
  DateTime Function()? clock,
}) async {
  final container = part2Container(
    await part2Overrides(
      api: api,
      alert: alert,
      shift: shift,
      profile: profile,
      events: events,
      clock: clock,
    ),
  );
  container.listen(offerControllerProvider, (_, _) {});
  return container;
}

Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.pump();
  }
}

void main() {
  part2Test('a polled offer rings and opens the offer screen', (tester) async {
    final api = FakeDeliveryApi()..offer = () => offerOf();
    final alert = FakeAlert();
    final c = await start(api, alert: alert);
    await settle(tester);

    expect(c.read(offerControllerProvider).offer?.id, 'o1');
    expect(alert.rings, ['AD-7K3Q9']);
    expect(c.read(deepLinkProvider), offerPath);
  });

  part2Test('the countdown follows the server, not the phone clock', (
    tester,
  ) async {
    // The phone is two years behind; the server says 30 s are left.
    final phone = DateTime.utc(2024, 12, 15, 9);
    final api = FakeDeliveryApi()
      ..offer = (() => offerOf(
        secondsLeft: 30,
        expiresAt: DateTime.utc(2026, 12, 15, 9, 0, 30),
      ));
    final c = await start(api, clock: () => phone);
    await settle(tester);

    final state = c.read(offerControllerProvider);
    expect(state.deadline, phone.add(const Duration(seconds: 30)));
    expect(state.secondsLeft(phone), 30);
    expect(state.secondsLeft(phone.add(const Duration(seconds: 12))), 18);
  });

  part2Test('the same offer polled again keeps its countdown', (tester) async {
    var now = t0;
    final api = FakeDeliveryApi()..offer = () => offerOf(secondsLeft: 30);
    final alert = FakeAlert();
    final c = await start(api, alert: alert, clock: () => now);
    await settle(tester);
    final first = c.read(offerControllerProvider).deadline;

    now = t0.add(const Duration(seconds: 10));
    api.offer = () => offerOf(secondsLeft: 21);
    await tester.pump(OfferController.pollEvery);
    await settle(tester);

    expect(c.read(offerControllerProvider).deadline, first);
    expect(alert.rings, hasLength(1));
  });

  part2Test('polls every 10 s while online, never while offline', (
    tester,
  ) async {
    final api = FakeDeliveryApi();
    final profile = FixedProfile(approvedProfile());
    await start(api, profile: profile);
    await settle(tester);
    final atStart = api.calls.where((x) => x == 'offers/current').length;

    await tester.pump(const Duration(seconds: 30));
    await settle(tester);
    final online = api.calls.where((x) => x == 'offers/current').length;
    expect(online - atStart, 3);

    profile.setOnlineValue(false);
    await settle(tester);
    await tester.pump(const Duration(seconds: 60));
    await settle(tester);
    expect(api.calls.where((x) => x == 'offers/current').length, online);
  });

  part2Test('a WebSocket offer.new event loads the offer at once', (
    tester,
  ) async {
    final events = StreamController<RealtimeEvent>.broadcast();
    addTearDown(events.close);
    final api = FakeDeliveryApi();
    final c = await start(
      api,
      events: events.stream,
      profile: FixedProfile(approvedProfile(isOnline: false)),
    );
    await settle(tester);
    expect(api.calls, isEmpty);

    api.offer = () => offerOf();
    events.add(
      const RealtimeEvent(
        type: 'offer.new',
        data: {},
        eventId: 'e1',
        timestamp: null,
      ),
    );
    await settle(tester);

    expect(api.calls, ['offers/current']);
    expect(c.read(offerControllerProvider).offer?.id, 'o1');
  });

  part2Test('an offer revoked on the server leaves the screen as expired', (
    tester,
  ) async {
    final events = StreamController<RealtimeEvent>.broadcast();
    addTearDown(events.close);
    final api = FakeDeliveryApi()..offer = () => offerOf();
    final alert = FakeAlert();
    final c = await start(api, alert: alert, events: events.stream);
    await settle(tester);

    api.offer = () => null;
    events.add(
      const RealtimeEvent(
        type: 'offer.revoked',
        data: {},
        eventId: 'e2',
        timestamp: null,
      ),
    );
    await settle(tester);

    expect(c.read(offerControllerProvider).offer, isNull);
    expect(c.read(offerControllerProvider).outcome, OfferOutcome.expired);
    expect(alert.stops, greaterThan(0));
  });

  part2Test('at the deadline the offer expires and stops ringing', (
    tester,
  ) async {
    var now = t0;
    final api = FakeDeliveryApi()..offer = () => offerOf(secondsLeft: 5);
    final alert = FakeAlert();
    final c = await start(
      api,
      alert: alert,
      clock: () => now,
      profile: FixedProfile(approvedProfile(isOnline: false)),
    );
    await c.read(offerControllerProvider.notifier).refresh();
    await settle(tester);
    api.offer = () => null;

    now = t0.add(const Duration(seconds: 5));
    await tester.pump(const Duration(seconds: 5));
    await settle(tester);

    expect(c.read(offerControllerProvider).outcome, OfferOutcome.expired);
    expect(alert.stops, greaterThan(0));
  });

  group('accept', () {
    part2Test('success holds the delivery and refreshes the shift', (
      tester,
    ) async {
      final shift = CountingShift();
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => deliveryOf());
      final c = await start(api, shift: shift);
      await settle(tester);

      await c.read(offerControllerProvider.notifier).accept();

      expect(api.calls, contains('accept o1'));
      expect(c.read(offerControllerProvider).accepted?.orderId, 'order-o1');
      expect(shift.refreshes, 1);
    });

    for (final (code, outcome) in [
      ('OFFER_EXPIRED', OfferOutcome.expired),
      ('ALREADY_ASSIGNED', OfferOutcome.taken),
      ('COURIER_BUSY', OfferOutcome.busy),
      ('COURIER_NOT_AVAILABLE', OfferOutcome.notAvailable),
    ]) {
      part2Test('$code is shown as $outcome', (tester) async {
        final alert = FakeAlert();
        final api = FakeDeliveryApi()
          ..offer = (() => offerOf())
          ..accept = (() => throw serverFailure(code));
        final c = await start(api, alert: alert);
        await settle(tester);
        api.offer = () => null;

        await c.read(offerControllerProvider.notifier).accept();

        final state = c.read(offerControllerProvider);
        expect(state.offer, isNull);
        expect(state.outcome, outcome);
        expect(state.accepted, isNull);
        expect(alert.stops, greaterThan(0));
      });
    }

    part2Test('a lost answer is checked: the delivery shows it went through', (
      tester,
    ) async {
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => throw const TimeoutFailure())
        ..current = (() => deliveryOf());
      final c = await start(api);
      await settle(tester);

      await c.read(offerControllerProvider.notifier).accept();

      expect(c.read(offerControllerProvider).accepted?.orderId, 'order-o1');
      expect(api.calls.where((x) => x.startsWith('accept')), hasLength(1));
    });

    part2Test('a lost answer that did not go through keeps the offer', (
      tester,
    ) async {
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => throw const NoConnectionFailure());
      final c = await start(api);
      await settle(tester);

      await c.read(offerControllerProvider.notifier).accept();

      final state = c.read(offerControllerProvider);
      expect(state.offer?.id, 'o1');
      expect(state.error, isA<NoConnectionFailure>());
    });
  });

  part2Test('decline sends the reason and clears the offer', (tester) async {
    final api = FakeDeliveryApi()..offer = () => offerOf();
    final c = await start(api);
    await settle(tester);
    api.offer = () => null;

    await c.read(offerControllerProvider.notifier).decline('too_far');

    expect(api.calls, contains('decline o1 too_far'));
    expect(c.read(offerControllerProvider).offer, isNull);
    expect(c.read(offerControllerProvider).outcome, isNull);
  });

  group('screen', () {
    part2Test('shows countdown, earning, distances; accept opens delivery', (
      tester,
    ) async {
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => deliveryOf())
        ..current = (() => deliveryOf());
      final router = await pumpPart2(
        tester,
        offerPath,
        await part2Overrides(api: api),
      );
      await settle(tester);

      expect(find.text('30 s'), findsOneWidget);
      expect(find.text('ETB 45.00'), findsOneWidget);
      expect(find.text('1.2 km'), findsOneWidget);
      expect(find.text('3.4 km'), findsOneWidget);
      expect(find.text('3 items'), findsOneWidget);
      expect(find.text('Adama Burger House'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('offer-accept')));
      await settle(tester);

      expect(router.routerDelegate.currentConfiguration.uri.path, '/delivery');
    });

    part2Test('another courier winning is said plainly', (tester) async {
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => throw serverFailure('ALREADY_ASSIGNED'));
      await pumpPart2(tester, offerPath, await part2Overrides(api: api));
      await settle(tester);
      api.offer = () => null;

      await tester.tap(find.byKey(const ValueKey('offer-accept')));
      await settle(tester);

      expect(find.text('Another courier took this order.'), findsOneWidget);
    });

    part2Test('both buttons are disabled while accepting', (tester) async {
      final pending = Completer<Never>();
      final api = FakeDeliveryApi()
        ..offer = (() => offerOf())
        ..accept = (() => pending.future);
      await pumpPart2(tester, offerPath, await part2Overrides(api: api));
      await settle(tester);

      await tester.tap(find.byKey(const ValueKey('offer-accept')));
      await tester.pump();

      expect(enabled(tester, const ValueKey('offer-accept')), isFalse);
      expect(enabled(tester, const ValueKey('offer-decline')), isFalse);
    });
  });
}
