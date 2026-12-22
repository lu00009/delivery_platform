import 'dart:async';

import 'package:core/core.dart';
import 'package:customer/src/parcels/device_services.dart';
import 'package:customer/src/parcels/send/send_controller.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';

import 'support/checkout_harness.dart'
    show FakePaymentApi, pumpABit, paymentSession;
import 'support/order_harness.dart';
import 'support/parcel_harness.dart';

/// The text field inside the `AgTextField` keyed [key].
Finder field(String key) => find.descendant(
  of: find.byKey(ValueKey(key)),
  matching: find.byType(TextField),
);

/// The text in the `AgTextField` keyed [key].
String textOf(WidgetTester tester, String key) =>
    tester.widget<TextField>(field(key)).controller!.text;

Future<void> tapNext(WidgetTester tester) async {
  await tester.tap(find.byKey(const ValueKey('send-next')));
  await pumpABit(tester);
}

/// Opens `/send` from home, signed in as Hana (0911 22 33 44), whose
/// delivery location is the saved address a1.
Future<(GoRouter, ProviderContainer)> openSend(
  WidgetTester tester,
  OrderFakes fakes,
) async {
  final (router, container) = await pumpOrderApp(
    tester,
    fakes,
    location: '/',
    signedIn: true,
  );
  // Tall enough that every field of a step is built (the steps are lazy
  // lists).
  tester.view.physicalSize = const Size(360, 2600);
  for (var i = 0; i < 20 && container.read(sessionProvider) is! SignedIn; i++) {
    await pumpABit(tester);
  }
  unawaited(router.push('/send'));
  await pumpABit(tester);
  await pumpABit(tester);
  return (router, container);
}

/// Fills the drop-off step: pin (set directly; the map needs tiles), address,
/// landmark, recipient.
Future<void> fillDropoff(
  WidgetTester tester,
  ProviderContainer container, {
  String phone = '0922334455',
}) async {
  container
      .read(sendControllerProvider.notifier)
      .setDropoffPoint(const GeoPoint(8.55, 39.28));
  await tester.enterText(field('dropoff-address'), 'Kebele 10');
  await tester.enterText(
    field('dropoff-landmark'),
    'Opposite the Total station',
  );
  await tester.enterText(field('recipient-name'), 'Abebe Kebede');
  await tester.enterText(field('recipient-phone'), phone);
  await pumpABit(tester);
}

Future<void> fillItem(WidgetTester tester) async {
  await tester.tap(find.byKey(const ValueKey('size-small')));
  await tester.enterText(field('item-description'), 'Two books');
  await tester.enterText(field('item-value'), '500');
  await tester.scrollUntilVisible(
    find.byKey(const ValueKey('prohibited-confirm')),
    200,
    scrollable: find.byType(Scrollable).last,
  );
  await tester.tap(find.byKey(const ValueKey('prohibited-confirm')));
  await pumpABit(tester);
}

void main() {
  testWidgets('pickup: defaults to the sender; name, phone and address are '
      'checked before moving on', (tester) async {
    await openSend(tester, OrderFakes());

    expect(find.text('Step 1 of 4 · Pickup'), findsOneWidget);
    // Defaults: the saved delivery address, and the sender hands it over:
    // their own details, without fields to fill.
    expect(
      find.text('You hand it over yourself: Hana Tesfaye · 09 11 22 33 44'),
      findsOneWidget,
    );
    expect(field('pickup-name'), findsNothing);
    expect(find.text('Near Adama University main gate'), findsWidgets);

    // Someone else: their name and phone, both checked.
    await tester.tap(find.byKey(const ValueKey('pickup-someone-else')));
    await pumpABit(tester);
    expect(textOf(tester, 'pickup-name'), '');
    expect(textOf(tester, 'pickup-phone'), '');

    await tester.enterText(field('pickup-address'), '');
    await tester.enterText(field('pickup-phone'), '0912');
    await tapNext(tester);

    expect(find.text('Step 1 of 4 · Pickup'), findsOneWidget);
    expect(find.text('Enter the address or area.'), findsOneWidget);
    expect(find.text('Enter a name.'), findsOneWidget);
    expect(
      find.text('Enter an Ethiopian mobile number, e.g. 0911234567.'),
      findsOneWidget,
    );

    await tester.enterText(field('pickup-phone'), '');
    await pumpABit(tester);
    expect(find.text('Enter a phone number.'), findsOneWidget);

    // Back to the sender: their details again, valid.
    await tester.tap(find.byKey(const ValueKey('pickup-someone-else')));
    await pumpABit(tester);
    expect(field('pickup-name'), findsNothing);
    expect(
      find.text('You hand it over yourself: Hana Tesfaye · 09 11 22 33 44'),
      findsOneWidget,
    );

    await tester.enterText(field('pickup-address'), 'Kebele 04');
    await tapNext(tester);
    expect(find.text('Step 2 of 4 · Drop-off'), findsOneWidget);
  });

  testWidgets('drop-off: pin, address, landmark and recipient are required; '
      'the recipient cannot be the sender', (tester) async {
    final (_, container) = await openSend(tester, OrderFakes());
    await tapNext(tester);
    expect(find.text('Step 2 of 4 · Drop-off'), findsOneWidget);

    await tapNext(tester);
    expect(find.text('Step 2 of 4 · Drop-off'), findsOneWidget);
    expect(find.text('Set the drop-off point on the map.'), findsOneWidget);
    expect(find.text('Enter the address or area.'), findsOneWidget);
    expect(find.text('Enter a landmark the courier can find.'), findsOneWidget);
    expect(find.text('Enter a name.'), findsOneWidget);
    expect(find.text('Enter a phone number.'), findsOneWidget);

    await fillDropoff(tester, container, phone: '0911223344');
    await tapNext(tester);
    expect(
      find.text("The recipient's phone can't be your own number."),
      findsOneWidget,
    );
    expect(find.text('Step 2 of 4 · Drop-off'), findsOneWidget);

    await tester.enterText(field('recipient-phone'), '0922334455');
    await tapNext(tester);
    expect(find.text('Step 3 of 4 · What you\'re sending'), findsOneWidget);
  });

  testWidgets('drop-off: the recipient can be picked from contacts; refused '
      'access says how to allow it', (tester) async {
    final fakes = OrderFakes();
    await openSend(tester, fakes);
    await tapNext(tester);

    fakes.contacts.next = const ContactPicked(
      PickedContact(
        name: 'Abebe Kebede',
        phones: ['+1 555 0100', '+251 92 233 4455'],
      ),
    );
    await tester.tap(find.byKey(const ValueKey('pick-contact')));
    await pumpABit(tester);
    expect(textOf(tester, 'recipient-name'), 'Abebe Kebede');
    expect(textOf(tester, 'recipient-phone'), '09 22 33 44 55');

    fakes.contacts.next = const ContactPickDenied();
    await tester.tap(find.byKey(const ValueKey('pick-contact')));
    await pumpABit(tester);
    expect(
      find.text('Allow access to contacts in Settings, or type the number.'),
      findsOneWidget,
    );
    await tester.pump(const Duration(milliseconds: 750));
    await tester.tap(find.text('Open Settings'));
    await pumpABit(tester);
    expect(fakes.contacts.settingsOpened, 1);
  });

  testWidgets('item: size, description, value and the prohibited items box '
      'are required; the value has a limit', (tester) async {
    final fakes = OrderFakes()..parcels = FakeParcelApi(config: enabledConfig);
    final (_, container) = await openSend(tester, fakes);
    await tapNext(tester);
    await fillDropoff(tester, container);
    await tapNext(tester);

    await tapNext(tester);
    expect(find.text('Step 3 of 4 · What you\'re sending'), findsOneWidget);
    expect(find.text('Choose a size.'), findsOneWidget);
    expect(find.text("Say what's inside."), findsOneWidget);
    expect(find.text('Enter the value in birr (0 or more).'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Tick the box to confirm.'),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    expect(find.text('Tick the box to confirm.'), findsOneWidget);

    // Sizes show examples, weight limits and the starting price.
    expect(
      find.text('Up to 5 kg · shoebox size (35 × 25 × 15 cm)'),
      findsOneWidget,
    );
    expect(find.text('From ETB 80.00'), findsOneWidget);

    await fillItem(tester);
    await tester.enterText(field('item-value'), '20000');
    await tapNext(tester);
    expect(
      find.text('The most you can declare is ETB 10,000.00.'),
      findsOneWidget,
    );

    await tester.enterText(field('item-value'), '500');
    await tapNext(tester);
    expect(find.text('Step 4 of 4 · Review and pay'), findsOneWidget);
  });

  testWidgets('item: photos upload as soon as they are added', (tester) async {
    final fakes = OrderFakes();
    final (_, container) = await openSend(tester, fakes);
    await tapNext(tester);
    await fillDropoff(tester, container);
    await tapNext(tester);

    await tester.scrollUntilVisible(
      find.byKey(const ValueKey('add-photo')),
      200,
      scrollable: find.byType(Scrollable).last,
    );
    await tester.tap(find.byKey(const ValueKey('add-photo')));
    await tester.pump();
    await tester.pump(const Duration(seconds: 1));
    await tester.tap(find.text('Take a photo'));
    await tester.pump(const Duration(milliseconds: 500));
    await pumpABit(tester);

    expect(fakes.uploads.presigned, [UploadPurpose.parcelPhoto]);
    expect(fakes.uploads.confirmed, ['parcel/1.jpg']);
    expect(
      container.read(sendControllerProvider).photos.single.objectKey,
      'parcel/1.jpg',
    );
  });

  testWidgets('review: price, vehicles and the cancellation policy; Pay '
      'creates the parcel once, reusing the Idempotency-Key on retry, and '
      'opens the payment status', (tester) async {
    final fakes = OrderFakes()
      ..parcels = FakeParcelApi(
        config: enabledConfig,
        creates: [
          const ServerFailure(statusCode: 503, code: 'SERVICE_UNAVAILABLE'),
          parcelDetail(),
        ],
      )
      ..payments = FakePaymentApi(sessions: [paymentSession(id: 'pay9')]);
    final (router, container) = await openSend(tester, fakes);
    await tapNext(tester);
    await fillDropoff(tester, container);
    await tapNext(tester);
    await fillItem(tester);
    await tapNext(tester);

    expect(find.text('Step 4 of 4 · Review and pay'), findsOneWidget);
    expect(find.text('ETB 120.00'), findsOneWidget);
    expect(find.text('Motorbike'), findsOneWidget);
    expect(
      find.text(
        'After a courier accepts: ETB 30.00 is kept for the courier and you '
        'get the rest back.',
      ),
      findsOneWidget,
    );

    await tester.tap(find.text('Pay ETB 120.00 with Chapa'));
    await pumpABit(tester);
    expect(fakes.parcels.createCalls, hasLength(1));
    expect(
      find.text(
        'Our service is temporarily unavailable. Please try again in a '
        'moment.',
      ),
      findsOneWidget,
    );

    await tester.tap(find.text('Pay ETB 120.00 with Chapa'));
    await pumpABit(tester);
    await pumpABit(tester);
    final calls = fakes.parcels.createCalls;
    expect(calls, hasLength(2));
    expect(calls[1].key, calls[0].key);
    expect(calls[1].quoteId, 'pq1');
    expect(calls[1].dropoff.recipientPhone, '+251922334455');
    expect(calls[1].pickup.contactPhone, '+251911223344');
    expect(calls[1].declaredValueSantim, 50000);
    expect(calls[1].prohibitedConfirmed, isTrue);
    expect(fakes.payments.parcelInitiateCalls.single.parcel, 'p1');
    expect(router.state.matchedLocation, '/payments/pay9');
  });
}
