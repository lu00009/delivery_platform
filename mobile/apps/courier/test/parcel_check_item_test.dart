import 'package:core/core.dart';
import 'package:courier/src/onboarding/image_pipeline.dart';
import 'package:courier/src/parcels/parcel_models.dart';
import 'package:courier/src/part2_routes.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/parcel_fakes.dart';
import 'support/part1_fakes.dart' show FakeUploadApi;
import 'support/part2_fakes.dart';

Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.pump();
  }
}

Future<void> tapKey(WidgetTester tester, String key) async {
  await tester.ensureVisible(find.byKey(ValueKey(key)));
  await tester.pump();
  await tester.tap(find.byKey(ValueKey(key)));
  await settle(tester);
}

/// The courier has arrived at the pickup point: the check-item step is open.
CourierParcel atPickup({
  String description = 'Two books and a phone charger',
}) => parcelOf(
  status: ParcelStatus.courierAtPickup,
  step: ParcelStep.pickUp,
  description: description,
  waitStartedAt: t0,
);

Future<({FakeCourierParcelApi parcels, FakeUploadApi uploads})> pumpCheckItem(
  WidgetTester tester, {
  FakeUploadApi? uploads,
}) async {
  final parcels = FakeCourierParcelApi()..active = atPickup;
  final upload = uploads ?? FakeUploadApi();
  await pumpPart2(
    tester,
    parcelPath,
    await part2Overrides(
      api: FakeDeliveryApi(),
      parcels: parcels,
      extra: [
        uploadApiProvider.overrideWithValue(upload),
        photoPickerProvider.overrideWithValue(TinyPicker()),
        imageEncoderProvider.overrideWithValue(TinyEncoder()),
      ],
    ),
  );
  await settle(tester);
  return (parcels: parcels, uploads: upload);
}

void main() {
  part2Test('shows the size, its limits and the description; '
      'continuing needs a photo', (tester) async {
    await pumpCheckItem(tester);

    expect(find.byKey(const ValueKey('check-item')), findsOneWidget);
    expect(find.text('Check the item'), findsOneWidget);
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('check-size'))).data,
      'Small',
    );
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('check-limits'))).data,
      'Up to 5 kg · shoebox size (35 × 25 × 15 cm)',
    );
    expect(
      tester.widget<Text>(find.byKey(const ValueKey('check-description'))).data,
      'Two books and a phone charger',
    );
    expect(find.byKey(const ValueKey('check-photo-required')), findsOneWidget);
    expect(enabled(tester, const ValueKey('check-ok')), isFalse);
    expect(enabled(tester, const ValueKey('check-refuse')), isTrue);
    // The wait timer runs from the arrival.
    expect(find.byKey(const ValueKey('wait-timer')), findsOneWidget);
    // The pickup code comes after the check.
    expect(find.byKey(const ValueKey('pickup-code-entry')), findsNothing);
  });

  part2Test('a photo enables "Item matches"; the code entry follows and '
      'the photo goes with the code', (tester) async {
    final fakes = await pumpCheckItem(tester);

    await tapKey(tester, 'check-photo-camera');

    expect(fakes.uploads.confirmed, hasLength(1));
    expect(find.byKey(const ValueKey('check-photo-required')), findsNothing);
    expect(enabled(tester, const ValueKey('check-ok')), isTrue);

    await tapKey(tester, 'check-ok');

    expect(find.byKey(const ValueKey('check-item')), findsNothing);
    expect(find.byKey(const ValueKey('step-1-done')), findsOneWidget);
    expect(find.byKey(const ValueKey('pickup-code-entry')), findsOneWidget);

    fakes.parcels.steps.add(
      () =>
          parcelOf(status: ParcelStatus.onTheWay, step: ParcelStep.goToDropoff),
    );
    await tester.enterText(find.byKey(const ValueKey('pickup-code')), '4821');
    await tapKey(tester, 'pickup-code-confirm');

    expect(fakes.parcels.calls, contains('picked-up 4821'));
    expect(fakes.parcels.lastPickupPhoto, fakes.uploads.confirmed.single);
    expect(find.byKey(const ValueKey('step-3')), findsOneWidget);
  });

  part2Test('"Retake photo" goes back to the check', (tester) async {
    await pumpCheckItem(tester);
    await tapKey(tester, 'check-photo-camera');
    await tapKey(tester, 'check-ok');

    await tapKey(tester, 'recheck-item');

    expect(find.byKey(const ValueKey('check-item')), findsOneWidget);
    expect(find.byKey(const ValueKey('pickup-code-entry')), findsNothing);
  });

  part2Test('refusing asks for a reason and sends it with the photo', (
    tester,
  ) async {
    final fakes = await pumpCheckItem(tester);
    await tapKey(tester, 'check-photo-gallery');
    fakes.parcels.steps.add(
      () => parcelOf(
        status: ParcelStatus.refusedAtPickup,
        step: ParcelStep.unknown,
      ),
    );

    await tapKey(tester, 'check-refuse');
    await tester.pumpAndSettle();

    expect(find.text('Why are you refusing this package?'), findsOneWidget);
    expect(find.byKey(const ValueKey('refuse-prohibited')), findsOneWidget);
    expect(find.byKey(const ValueKey('refuse-tooLarge')), findsOneWidget);
    expect(find.byKey(const ValueKey('refuse-notAsDescribed')), findsOneWidget);
    expect(find.byKey(const ValueKey('refuse-senderAbsent')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('refuse-tooLarge')));
    await tester.pumpAndSettle();

    expect(fakes.parcels.lastRefusal?.reason, RefusalReason.tooLarge);
    expect(fakes.parcels.lastRefusal?.photoKey, fakes.uploads.confirmed.single);
    expect(fakes.parcels.calls, contains('refuse TOO_LARGE'));
    expect(find.text('Package refused'), findsOneWidget);
  });

  part2Test('the sender being absent may be refused without a photo', (
    tester,
  ) async {
    final fakes = await pumpCheckItem(tester);
    fakes.parcels.steps.add(
      () => parcelOf(
        status: ParcelStatus.refusedAtPickup,
        step: ParcelStep.unknown,
      ),
    );

    await tapKey(tester, 'check-refuse');
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('refuse-senderAbsent')));
    await tester.pumpAndSettle();

    expect(fakes.parcels.lastRefusal?.reason, RefusalReason.senderAbsent);
    expect(fakes.parcels.lastRefusal?.photoKey, isNull);
    expect(fakes.uploads.presigns, 0);
  });

  part2Test('closing the reasons sheet refuses nothing', (tester) async {
    final fakes = await pumpCheckItem(tester);

    await tapKey(tester, 'check-refuse');
    await tester.pumpAndSettle();
    await tester.tapAt(const Offset(180, 40)); // the scrim above the sheet
    await tester.pumpAndSettle();

    expect(fakes.parcels.lastRefusal, isNull);
    expect(find.byKey(const ValueKey('check-item')), findsOneWidget);
  });

  part2Test('a failed upload can be retried; until then continuing is off', (
    tester,
  ) async {
    final fakes = await pumpCheckItem(
      tester,
      uploads: FakeUploadApi()..failPutTimes = 1,
    );

    await tapKey(tester, 'check-photo-camera');

    expect(find.byKey(const ValueKey('check-photo-retry')), findsOneWidget);
    expect(enabled(tester, const ValueKey('check-ok')), isFalse);

    await tapKey(tester, 'check-photo-retry');

    expect(fakes.uploads.confirmed, hasLength(1));
    expect(enabled(tester, const ValueKey('check-ok')), isTrue);
  });

  part2Test('shows the sender\'s declared value and photos to compare', (
    tester,
  ) async {
    final parcels = FakeCourierParcelApi()
      ..active = () => atPickup().copyWith(
        declaredValueSantim: 150000,
        photoUrls: const [
          'https://img.example/a.jpg',
          'https://img.example/b.jpg',
        ],
      );
    await pumpPart2(
      tester,
      parcelPath,
      await part2Overrides(api: FakeDeliveryApi(), parcels: parcels),
    );
    await settle(tester);

    expect(find.text('Declared value'), findsOneWidget);
    expect(find.text('ETB 1,500.00'), findsOneWidget);
    expect(find.text("Sender's photos"), findsOneWidget);
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('check-sender-photos')),
        matching: find.byType(AgImage),
      ),
      findsNWidgets(2),
    );
  });

  part2Test('a tap on a sender\'s photo opens it full screen', (tester) async {
    final parcels = FakeCourierParcelApi()
      ..active = () =>
          atPickup().copyWith(photoUrls: const ['https://img.example/a.jpg']);
    await pumpPart2(
      tester,
      parcelPath,
      await part2Overrides(api: FakeDeliveryApi(), parcels: parcels),
    );
    await settle(tester);

    final thumb = find.byKey(const ValueKey('check-sender-photo-0'));
    await tester.ensureVisible(thumb);
    await settle(tester);
    await tester.tap(thumb);
    await settle(tester);
    expect(find.byKey(const ValueKey('photo-view')), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('photo-view-close')));
    await settle(tester);
    expect(find.byKey(const ValueKey('photo-view')), findsNothing);
    expect(find.byKey(const ValueKey('check-sender-photos')), findsOneWidget);
  });

  part2Test('without photos or a value, neither is shown', (tester) async {
    await pumpCheckItem(tester);

    expect(find.text('Declared value'), findsNothing);
    expect(find.text("Sender's photos"), findsNothing);
  });
}
