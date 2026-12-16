import 'package:core/core.dart';
import 'package:customer/src/address/address_form_screen.dart';
import 'package:customer/src/address/delivery_map.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';

Finder _field(String label) => find.descendant(
  of: find.widgetWithText(AgTextField, label),
  matching: find.byType(TextField),
);

/// Lets the zone check after a pin move run.
Future<void> _afterZoneCheck(WidgetTester tester) async {
  await tester.pump(AddressFormScreen.zoneCheckDelay);
  await pumpABit(tester);
}

void main() {
  testWidgets('a saved address outside the delivery area is refused with a '
      'message; one inside is used for the quote', (tester) async {
    final fakes = CheckoutFakes(
      addresses: FakeAddressApi([
        address('a1'),
        address('far', label: AddressLabel.work, latitude: 9.03, text: 'Addis'),
      ]),
      zones: FakeZoneApi(outside: (lat, _) => lat > 9),
      checkout: FakeCheckoutApi(
        quotes: [
          quoteOf('q1', [quoteGroup('Abebe Burgers')]),
        ],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');
    await tester.tap(find.text('Change'));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Work'));
    await tester.pumpAndSettle();
    expect(
      find.text(
        "We don't deliver to this address yet. Choose another one or add a "
        'new address.',
      ),
      findsOneWidget,
    );
    expect(find.text('Delivery address'), findsOneWidget, reason: 'still here');

    await tester.tap(find.text('Home'));
    await tester.pumpAndSettle();
    expect(find.text('Checkout'), findsWidgets);
    expect(fakes.checkout.quoteCalls.map((c) => c.addressId), ['a1', 'a1']);
  });

  testWidgets('new address: outside the zone blocks Save; inside saves the '
      'landmark and instructions and returns to checkout', (tester) async {
    final fakes = CheckoutFakes(
      zones: FakeZoneApi(outside: (_, _) => true),
      checkout: FakeCheckoutApi(
        quotes: [
          quoteOf('q1', [quoteGroup('Abebe Burgers')]),
        ],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');
    await tester.tap(find.text('Change'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Add a new address'));
    await tester.pump();
    await _afterZoneCheck(tester);

    expect(find.textContaining("We don't deliver here yet."), findsOneWidget);
    expect(filledEnabled(tester, 'Save address'), isFalse);

    // Dragging the pin moves it; the new point is checked again.
    fakes.zones.outside = null;
    final checks = fakes.zones.checks.length;
    await tester.drag(
      find.byKey(const ValueKey('delivery-pin')),
      const Offset(60, 40),
    );
    await _afterZoneCheck(tester);
    expect(fakes.zones.checks.length, checks + 1);
    final dragged = fakes.zones.checks.last;
    expect(dragged, isNot(fakes.zones.checks.first));
    expect(dragged.longitude, greaterThan(fakes.zones.checks.first.longitude));
    expect(dragged.latitude, lessThan(fakes.zones.checks.first.latitude));

    // So does tapping the map (reported once a double tap is ruled out).
    await tester.tapAt(
      tester.getCenter(find.byType(DeliveryMap)) + const Offset(-80, -60),
    );
    await tester.pump(kDoubleTapTimeout);
    await _afterZoneCheck(tester);
    expect(fakes.zones.checks.length, checks + 2);
    expect(find.textContaining("We don't deliver here yet."), findsNothing);

    await tester.enterText(
      _field('Landmark'),
      'Near Adama University main gate',
    );
    await tester.enterText(_field('Address'), 'Kebele 04');
    await tester.enterText(_field('Instructions for the courier'), 'Blue gate');

    expect(filledEnabled(tester, 'Save address'), isTrue);
    await tester.tap(find.text('Save address'));
    await tester.pumpAndSettle();
    final saved = fakes.addresses.created.single;
    expect(saved.addressText, 'Kebele 04');
    expect(saved.landmark, 'Near Adama University main gate');
    expect(saved.instructions, 'Blue gate');
    expect(saved.latitude, fakes.zones.checks.last.latitude);
    // Back on checkout, quoted for the new address.
    expect(fakes.checkout.quoteCalls.last.addressId, saved.id);
  });
}
