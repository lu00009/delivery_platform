import 'package:core/core.dart';
import 'package:core/testing.dart';
import 'package:courier/src/offers/offer_controller.dart';
import 'package:courier/src/parcels/parcel_models.dart';
import 'package:courier/src/part2_routes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/parcel_fakes.dart';
import 'support/part2_fakes.dart';

Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.pump();
  }
}

String textOf(WidgetTester tester, String key) =>
    tester.widget<Text>(find.byKey(ValueKey(key))).data ?? '';

void main() {
  part2Test('a parcel offer is polled only when no order offer waits', (
    tester,
  ) async {
    final parcels = FakeCourierParcelApi()..offer = () => parcelOfferOf();
    final alert = FakeAlert();
    final withParcel = part2Container(
      await part2Overrides(
        api: FakeDeliveryApi(),
        parcels: parcels,
        alert: alert,
      ),
    )..listen(offerControllerProvider, (_, _) {});
    await settle(tester);

    expect(withParcel.read(offerControllerProvider).parcelOffer?.id, 'po1');
    expect(alert.rings, ['AS-4F7KQ']);

    final busyParcels = FakeCourierParcelApi()..offer = () => parcelOfferOf();
    final withOrder = part2Container(
      await part2Overrides(
        api: FakeDeliveryApi()..offer = () => offerOf(),
        parcels: busyParcels,
      ),
    )..listen(offerControllerProvider, (_, _) {});
    await settle(tester);

    expect(withOrder.read(offerControllerProvider).offer?.id, 'o1');
    expect(withOrder.read(offerControllerProvider).parcelOffer, isNull);
    expect(busyParcels.calls, isNot(contains('parcel-offers/current')));
  });

  part2Test('the parcel offer card shows the package, its size and limits, '
      'the distances and the earning; accepting opens the parcel', (
    tester,
  ) async {
    final parcels = FakeCourierParcelApi()
      ..offer = (() => parcelOfferOf())
      ..accept = (() => parcelOf())
      ..active = (() => parcelOf());
    await pumpPart2(
      tester,
      offerPath,
      await part2Overrides(api: FakeDeliveryApi(), parcels: parcels),
    );
    await settle(tester);

    expect(find.byKey(const ValueKey('parcel-offer')), findsOneWidget);
    expect(find.text('Package'), findsOneWidget);
    expect(
      find.byKey(const ValueKey('parcel-offer-size-icon')),
      findsOneWidget,
    );
    expect(textOf(tester, 'parcel-offer-size'), 'Medium');
    expect(textOf(tester, 'parcel-offer-limits'), isNotEmpty);
    expect(find.byKey(const ValueKey('offer-earning')), findsOneWidget);
    expect(find.byKey(const ValueKey('offer-countdown')), findsOneWidget);
    expect(find.byKey(const ValueKey('offer-decline')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('offer-accept')));
    await settle(tester);

    expect(parcels.calls, contains('accept po1'));
    expect(find.byKey(const ValueKey('parcel-offer')), findsNothing);
    expect(find.byKey(const ValueKey('step-0')), findsOneWidget);
  });

  part2Test('earnings list packages and cancellation fees on their own tab', (
    tester,
  ) async {
    final parcels = FakeCourierParcelApi()
      ..earningList = [
        ParcelEarning(
          id: 'e1',
          parcelId: 'p1',
          shortCode: 'AS-4F7KQ',
          kind: ParcelEarningKind.parcel,
          outcome: ParcelStatus.delivered,
          size: ParcelSize.small,
          amountSantim: 6400,
          earnedAt: DateTime.utc(2026, 12, 15, 8),
        ),
        ParcelEarning(
          id: 'e2',
          parcelId: 'p2',
          shortCode: 'AS-9XW2M',
          kind: ParcelEarningKind.cancellationFee,
          outcome: ParcelStatus.refusedAtPickup,
          size: ParcelSize.large,
          amountSantim: 3000,
          earnedAt: DateTime.utc(2026, 12, 15, 8, 30),
        ),
      ];
    await pumpPart2(
      tester,
      earningsPath,
      await part2Overrides(api: FakeDeliveryApi(), parcels: parcels),
    );
    await settle(tester);

    await tester.tap(find.text('Packages'));
    await tester.pumpAndSettle();

    await tester.drag(find.byType(TabBar), const Offset(0, -400));
    await tester.pumpAndSettle();
    expect(find.byKey(const ValueKey('parcel-earning-e1')), findsOneWidget);
    expect(find.byKey(const ValueKey('parcel-earning-e2')), findsOneWidget);
    expect(find.text('AS-4F7KQ · Small'), findsOneWidget);
    expect(find.text('AS-9XW2M · Cancellation fee'), findsOneWidget);
    expect(find.textContaining('Refused at pickup'), findsOneWidget);
  });

  part2Test('earnings show the balances; the payouts tab the history', (
    tester,
  ) async {
    final payouts = FakePayoutApi()..history = [payoutOf(reference: 'FT1')];
    await pumpPart2(
      tester,
      earningsPath,
      await part2Overrides(api: FakeDeliveryApi(), payouts: payouts),
    );
    await settle(tester);
    expect(find.text('ETB 1,500.00'), findsOneWidget);
    expect(find.text('Withdraw'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('Payouts'),
      200,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.tap(find.text('Payouts'));
    await tester.pumpAndSettle();
    expect(find.text('Automatic weekly payout'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('payout-p1')),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    expect(find.textContaining('Reference: FT1'), findsOneWidget);
  });

  part2Test('the three periods are boxes of one size', (tester) async {
    await pumpPart2(
      tester,
      earningsPath,
      await part2Overrides(api: FakeDeliveryApi()),
    );
    await settle(tester);

    Size box(String key) =>
        tester.getSize(find.byKey(ValueKey('earnings-$key')));
    expect(box('week'), box('today'));
    expect(box('month'), box('today'));
  });

  part2Test('earnings lay out with 200 % text', (tester) async {
    tester.platformDispatcher.textScaleFactorTestValue = 2;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await pumpPart2(
      tester,
      earningsPath,
      await part2Overrides(api: FakeDeliveryApi()),
    );
    await settle(tester);

    expect(tester.takeException(), isNull);
    expect(find.byKey(const ValueKey('earnings-month')), findsOneWidget);
    await tester.drag(find.byType(NestedScrollView), const Offset(0, -2000));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.byType(TabBar), findsOneWidget);
  });
}
