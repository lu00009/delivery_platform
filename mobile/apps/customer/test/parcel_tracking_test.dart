import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit;
import 'support/harness.dart';
import 'support/order_harness.dart';
import 'support/parcel_harness.dart';

/// Opens `/parcels/p1` showing [parcel], on a tall screen so every section
/// is built.
Future<OrderFakes> openParcel(
  WidgetTester tester,
  ParcelDetail parcel, {
  ParcelConfig config = enabledConfig,
}) async {
  final fakes = OrderFakes()
    ..parcels = FakeParcelApi(config: config, parcels: {parcel.id: parcel});
  await pumpOrderApp(tester, fakes, location: '/parcels/${parcel.id}');
  tester.view.physicalSize = const Size(360, 3000);
  await pumpABit(tester);
  return fakes;
}

final DateTime searchingAt = orderNow.subtract(const Duration(minutes: 3));

List<ParcelStatusChange> paidHistory(List<ParcelStatus> more) => [
  parcelChange(ParcelStatus.pendingPayment, DateTime.utc(2026, 12, 15, 8)),
  parcelChange(ParcelStatus.searchingCourier, searchingAt),
  for (final s in more) parcelChange(s, orderNow),
];

void main() {
  group('cancel', () {
    testWidgets('after a courier accepts, the fee and the refund are shown '
        'before confirming; keeping it cancels nothing', (tester) async {
      final fakes = await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.courierAssigned,
          history: paidHistory([ParcelStatus.courierAssigned]),
          courier: courierAbel,
          pickupCode: '4821',
          cancellable: true,
          cancelFee: 3000,
        ),
      );

      await tester.tap(find.byKey(const ValueKey('parcel-cancel')));
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.text('Cancel this package?'), findsOneWidget);
      expect(
        find.text(
          'A courier has accepted it. ETB 30.00 is kept for the courier, and '
          'you get ETB 90.00 back.',
        ),
        findsOneWidget,
      );
      expect(find.text('Cancel and pay ETB 30.00'), findsOneWidget);

      await tester.tap(find.text('Keep package'));
      await tester.pump(const Duration(milliseconds: 300));
      expect(fakes.parcels.cancels, isEmpty);
      expect(find.text('Cancel this package?'), findsNothing);

      await tester.tap(find.byKey(const ValueKey('parcel-cancel')));
      await tester.pump(const Duration(milliseconds: 300));
      await tester.enterText(find.byType(TextField), 'Changed my mind');
      await tester.tap(find.text('Cancel and pay ETB 30.00'));
      await pumpABit(tester);
      await tester.pump(const Duration(milliseconds: 300));

      expect(fakes.parcels.cancels.single, (
        id: 'p1',
        reason: 'Changed my mind',
      ));
      expect(find.text('Package cancelled.'), findsOneWidget);
      expect(find.byKey(const ValueKey('parcel-cancel')), findsNothing);
    });

    testWidgets('while searching it is free, with a full refund', (
      tester,
    ) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.searchingCourier,
          history: paidHistory(const []),
          pickupCode: '4821',
        ),
      );

      await tester.tap(find.byKey(const ValueKey('parcel-cancel')));
      await tester.pump(const Duration(milliseconds: 300));
      expect(
        find.text("It's free: you get the full ETB 120.00 back."),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('cancel-confirm')),
          matching: find.text('Cancel package'),
        ),
        findsOneWidget,
      );
    });

    testWidgets('without the API figure, the configured fee is shown', (
      tester,
    ) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.courierAtPickup,
          history: paidHistory([ParcelStatus.courierAtPickup]),
          pickupCode: '4821',
        ),
      );

      await tester.tap(find.byKey(const ValueKey('parcel-cancel')));
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.text('Cancel and pay ETB 30.00'), findsOneWidget);
    });

    testWidgets('a failed cancel stays in the dialog with the reason', (
      tester,
    ) async {
      final fakes = await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.courierAssigned,
          history: paidHistory([ParcelStatus.courierAssigned]),
          cancelFee: 3000,
        ),
      );
      fakes.parcels.cancelFailure = const ServerFailure(
        statusCode: 409,
        code: 'PARCEL_NOT_CANCELLABLE',
      );

      await tester.tap(find.byKey(const ValueKey('parcel-cancel')));
      await tester.pump(const Duration(milliseconds: 300));
      await tester.tap(find.text('Cancel and pay ETB 30.00'));
      await pumpABit(tester);
      expect(
        find.text(
          "This package can't be cancelled any more: the courier has it.",
        ),
        findsOneWidget,
      );
      expect(find.text('Cancel this package?'), findsOneWidget);
    });

    testWidgets('no cancel once picked up', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.onTheWay,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.onTheWay]),
          courier: courierAbel,
          pickupCode: '4821',
        ),
      );
      expect(find.byKey(const ValueKey('parcel-cancel')), findsNothing);
      // The pickup code is gone too.
      expect(find.byKey(const ValueKey('pickup-code')), findsNothing);
    });
  });

  group('tracking', () {
    testWidgets('before pickup: the pickup code large, the courier and the '
        'map; share sends the tracking link', (tester) async {
      final semantics = tester.ensureSemantics();
      final fakes = await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.courierAssigned,
          history: paidHistory([ParcelStatus.courierAssigned]),
          courier: courierAbel,
          pickupCode: '4821',
          trackingUrl: 'https://adamago.test/t/abc',
        ),
      );

      expect(find.text('Pickup code'), findsOneWidget);
      expect(
        tester.getSemantics(find.byKey(const ValueKey('pickup-code'))).label,
        contains('Pickup code 4 8 2 1'),
      );
      semantics.dispose();
      expect(find.text('Abel Girma'), findsOneWidget);
      expect(find.byKey(const ValueKey('courier-marker')), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('share-tracking')));
      await pumpABit(tester);
      expect(
        fakes.sharer.shared.single,
        contains('https://adamago.test/t/abc'),
      );
      expect(fakes.sharer.shared.single, contains('AS-4F7KQ'));
    });

    testWidgets('the courier waiting at pickup shows a timer against the '
        'free time', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.courierAtPickup,
          history: paidHistory([ParcelStatus.courierAtPickup]),
          courier: courierAbel,
          pickupCode: '4821',
          waitingSince: orderNow.subtract(const Duration(minutes: 3)),
        ),
      );
      expect(find.text('The courier is waiting: 03:00'), findsOneWidget);
      expect(
        find.text('Free waiting time: 10 min. Please be ready.'),
        findsOneWidget,
      );
    });

    testWidgets('searching for long: no courier yet, cancel is free', (
      tester,
    ) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.searchingCourier,
          history: [
            parcelChange(
              ParcelStatus.searchingCourier,
              orderNow.subtract(const Duration(minutes: 15)),
            ),
          ],
        ),
      );
      expect(find.byKey(const ValueKey('no-courier-yet')), findsOneWidget);
      expect(
        find.text(
          "We're still looking for a courier. You can cancel for free while "
          'we search.',
        ),
        findsOneWidget,
      );
    });

    testWidgets('refused at pickup: the reason and the refund', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.refusedAtPickup,
          history: paidHistory([
            ParcelStatus.courierAtPickup,
            ParcelStatus.refusedAtPickup,
          ]),
          refusalReason: RefusalReason.tooLarge,
          cancellationFee: 3000,
          pickupCode: '4821',
        ),
      );
      final banner = find.byKey(const ValueKey('refused-banner'));
      expect(
        find.descendant(
          of: banner,
          matching: find.textContaining(
            'The courier refused the package: It was bigger or heavier than '
            'the size chosen.',
          ),
        ),
        findsOneWidget,
      );
      expect(
        find.descendant(
          of: banner,
          matching: find.textContaining('Refund: ETB 90.00.'),
        ),
        findsOneWidget,
      );
      expect(find.byKey(const ValueKey('pickup-code')), findsNothing);
      expect(find.byKey(const ValueKey('parcel-cancel')), findsNothing);
    });

    testWidgets('returning: the return code', (tester) async {
      final semantics = tester.ensureSemantics();
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.returning,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.returning]),
          courier: courierAbel,
          returnCode: '7310',
        ),
      );
      expect(find.text('Coming back to you'), findsWidgets);
      expect(find.text('Return code'), findsOneWidget);
      expect(
        tester.getSemantics(find.byKey(const ValueKey('return-code'))).label,
        contains('Return code 7 3 1 0'),
      );
      semantics.dispose();
    });

    testWidgets('test server: the recipient\'s code is shown', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.onTheWay,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.onTheWay]),
          courier: courierAbel,
          testDeliveryCode: '4821',
        ),
      );
      expect(find.byKey(const ValueKey('test-delivery-code')), findsOneWidget);
      expect(find.text("Recipient's code (test only)"), findsOneWidget);
    });

    testWidgets('real server: no recipient\'s code', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.onTheWay,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.onTheWay]),
          courier: courierAbel,
        ),
      );
      expect(find.byKey(const ValueKey('test-delivery-code')), findsNothing);
    });

    testWidgets('failed: a full refund', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.failed,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.failed]),
        ),
      );
      expect(
        find.descendant(
          of: find.byKey(const ValueKey('failed-banner')),
          matching: find.textContaining('Refund: ETB 120.00.'),
        ),
        findsOneWidget,
      );
    });

    testWidgets('returned', (tester) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.returned,
          history: paidHistory([ParcelStatus.returning, ParcelStatus.returned]),
        ),
      );
      expect(
        find.text('Your package was brought back to you.'),
        findsOneWidget,
      );
    });

    testWidgets('unpaid: Pay now starts the payment and opens its status', (
      tester,
    ) async {
      final fakes = await openParcel(tester, parcelDetail());
      expect(
        find.text("Payment isn't finished. Pay to send your package."),
        findsOneWidget,
      );
      await tester.tap(find.byKey(const ValueKey('parcel-pay-now')));
      await pumpABit(tester);
      await pumpABit(tester);
      expect(fakes.payments.parcelInitiateCalls.single.parcel, 'p1');
      expect(find.text('Payment'), findsWidgets);
    });

    testWidgets('delivered: receipt and the photo taken at pickup', (
      tester,
    ) async {
      await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.delivered,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.delivered]),
          pickupPhotoUrl: 'https://img.test/pickup.jpg',
        ),
      );
      expect(find.text('Delivered to Abebe Kebede.'), findsOneWidget);
      expect(find.text('Receipt'), findsOneWidget);
      expect(find.text('Photo taken at pickup'), findsOneWidget);
      expect(find.byKey(const ValueKey('share-tracking')), findsNothing);
    });

    testWidgets('offline after loading: the parcel stays shown', (
      tester,
    ) async {
      final fakes = await openParcel(
        tester,
        parcelDetail(
          status: ParcelStatus.onTheWay,
          history: paidHistory([ParcelStatus.pickedUp, ParcelStatus.onTheWay]),
        ),
      );
      fakes.parcels.parcels.clear(); // the next poll fails
      await tester.pump(const Duration(seconds: 11));
      await pumpABit(tester);
      expect(find.text('On the way'), findsWidgets);
    });
  });

  group('entry points', () {
    testWidgets('packages are mixed into the orders list with a Package '
        'label; Send a package is on top', (tester) async {
      final fakes = OrderFakes(orders: FakeOrderApi(history: [summary('o1')]))
        ..parcels = FakeParcelApi(
          config: enabledConfig,
          history: [parcelSummary()],
          parcels: {
            'p1': parcelDetail(
              status: ParcelStatus.onTheWay,
              history: paidHistory([ParcelStatus.onTheWay]),
            ),
          },
        );
      await pumpOrderApp(tester, fakes, location: '/orders');

      expect(find.byKey(const ValueKey('send-package-card')), findsOneWidget);
      expect(find.text('Package'), findsOneWidget);
      expect(find.text('To Abebe Kebede'), findsOneWidget);
      // The active package comes before the delivered order.
      expect(
        tester.getTopLeft(find.text('To Abebe Kebede')).dy,
        lessThan(tester.getTopLeft(find.text('Abebe Burgers')).dy),
      );

      await tester.tap(find.text('To Abebe Kebede'));
      await pumpABit(tester);
      await pumpABit(tester);
      expect(find.text('Package AS-4F7KQ'), findsOneWidget);
    });

    testWidgets('parcels switched off: no way in', (tester) async {
      final fakes = OrderFakes(orders: FakeOrderApi(history: [summary('o1')]));
      await pumpOrderApp(tester, fakes, location: '/orders');
      expect(find.byKey(const ValueKey('send-package-card')), findsNothing);
    });

    testWidgets('Home shows Send a package only when the API offers it', (
      tester,
    ) async {
      await pumpCustomer(
        tester,
        home: const HomeScreen(),
        withLocation: true,
        parcels: FakeParcelApi(config: enabledConfig),
      );
      expect(find.text('Send a package'), findsOneWidget);
    });

    testWidgets('Home hides it while the config fails or is off', (
      tester,
    ) async {
      await pumpCustomer(
        tester,
        home: const HomeScreen(),
        withLocation: true,
        parcels: FakeParcelApi(
          config: const ServerFailure(statusCode: 404, code: 'NOT_FOUND'),
        ),
      );
      expect(find.text('Send a package'), findsNothing);
    });
  });
}
