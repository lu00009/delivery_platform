import 'package:core/core.dart';
import 'package:customer/src/parcels/parcel_screen.dart';
import 'package:customer/src/parcels/send/send_controller.dart';
import 'package:customer/src/parcels/send/send_screen.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart' show pumpABit, testConfig;
import 'support/harness.dart';
import 'support/parcel_harness.dart';

// The sender flow and the tracking screen lay out at 360 dp in every
// language, at normal and 200 % text size (an overflow fails the test).

/// Drags the screen's vertical list to its end, a bit at a time, so every
/// lazily built row is laid out once.
Future<void> scrollThrough(WidgetTester tester) async {
  for (var i = 0; i < 12; i++) {
    await tester.dragFrom(const Offset(180, 500), const Offset(0, -300));
    await tester.pump(const Duration(milliseconds: 50));
  }
}

void main() {
  for (final language in ['en', 'am', 'om']) {
    for (final scale in [1.0, 2.0]) {
      testWidgets('send a package, every step: $language at ${scale}x', (
        tester,
      ) async {
        await pumpCustomer(
          tester,
          home: const SendScreen(),
          withLocation: true,
          language: language,
          textScale: scale,
          parcels: FakeParcelApi(config: enabledConfig),
          settle: false,
        );
        await pumpABit(tester);
        final container = ProviderScope.containerOf(
          tester.element(find.byType(SendScreen)),
        );
        final send = container.read(sendControllerProvider.notifier)
          ..choosePickup(const MapPickup(GeoPoint(8.54, 39.27)))
          ..setPickup(
            address: 'Kebele 04, next to the big roundabout on the Addis road',
            name: 'Hana Tesfaye',
            phone: '0911223344',
          );
        await scrollThrough(tester);

        for (var step = 0; step < 3; step++) {
          if (step == 1) {
            send
              ..setDropoffPoint(const GeoPoint(8.55, 39.28))
              ..setDropoff(
                address: 'Kebele 10',
                landmark: 'Opposite the Total station',
                name: 'Abebe Kebede',
                phone: '0922334455',
              );
          }
          if (step == 2) {
            send
              ..setSize(ParcelSize.large)
              ..setItem(
                description: 'Two books',
                declaredValue: '500',
                prohibitedConfirmed: true,
              );
          }
          expect(send.next(), isTrue, reason: 'step $step is complete');
          await pumpABit(tester);
          await scrollThrough(tester);
        }
        expect(container.read(sendControllerProvider).step, SendStep.review);
      });

      testWidgets('package tracking: $language at ${scale}x', (tester) async {
        final now = DateTime.utc(2026, 12, 15, 9);
        final parcel = parcelDetail(
          status: ParcelStatus.courierAtPickup,
          history: [
            parcelChange(ParcelStatus.pendingPayment, now),
            parcelChange(ParcelStatus.searchingCourier, now),
            parcelChange(ParcelStatus.courierAssigned, now),
            parcelChange(ParcelStatus.courierAtPickup, now),
          ],
          courier: courierAbel,
          pickupCode: '4821',
          trackingUrl: 'https://adamago.test/t/abc',
          waitingSince: now.subtract(const Duration(minutes: 12)),
          cancellable: true,
          cancelFee: 3000,
          pickupPhotoUrl: 'https://img.test/p.jpg',
        );
        await pumpCustomer(
          tester,
          home: const ParcelScreen(parcelId: 'p1'),
          withLocation: true,
          language: language,
          textScale: scale,
          now: now,
          parcels: FakeParcelApi(
            config: enabledConfig,
            parcels: {'p1': parcel},
          ),
          settle: false,
          extraOverrides: [appConfigProvider.overrideWithValue(testConfig)],
        );
        await pumpABit(tester);
        await scrollThrough(tester);
      });
    }
  }
}
