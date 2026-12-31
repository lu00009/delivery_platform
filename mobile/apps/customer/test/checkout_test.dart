import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';

const _expired = ServerFailure(statusCode: 409, code: 'QUOTE_EXPIRED');

final _q1 = quoteOf('q1', [
  quoteGroup('Abebe Burgers', subtotal: 24000, delivery: 3000, service: 500),
  quoteGroup('Kebede Pharmacy', subtotal: 4500, delivery: 2500, service: 500),
]);

Future<void> _scrollTo(WidgetTester tester, Finder finder) => tester
    .scrollUntilVisible(finder, 200, scrollable: find.byType(Scrollable).first);

void main() {
  testWidgets('shows each merchant\'s subtotal, fees and total, and the '
      'grand total before Pay', (tester) async {
    final fakes = CheckoutFakes(checkout: FakeCheckoutApi(quotes: [_q1]));
    await pumpRoutes(tester, fakes, location: '/checkout');

    // The saved address of the delivery location is used.
    expect(fakes.checkout.quoteCalls, [(addressId: 'a1', promo: null)]);
    expect(find.text('Near Adama University main gate'), findsOneWidget);

    expect(find.text('Abebe Burgers'), findsOneWidget);
    expect(find.text('ETB 275.00'), findsOneWidget); // 240 + 30 + 5
    expect(find.text('Kebede Pharmacy'), findsOneWidget);
    expect(find.text('ETB 75.00'), findsOneWidget); // 45 + 25 + 5
    // The sums over both merchants.
    await _scrollTo(tester, find.text('ETB 55.00')); // 30 + 25 delivery
    expect(find.text('ETB 285.00'), findsOneWidget); // 240 + 45 subtotal
    // Grand total above the button and on it.
    expect(find.text('ETB 350.00'), findsOneWidget);
    expect(find.text('Pay ETB 350.00'), findsOneWidget);
    expect(filledEnabled(tester, 'Pay ETB 350.00'), isTrue);
  });

  testWidgets('QUOTE_EXPIRED: quotes again and, with the same numbers, '
      'places the new quote with a new Idempotency-Key', (tester) async {
    final q2 = quoteOf('q2', _q1.groups);
    final fakes = CheckoutFakes(
      checkout: FakeCheckoutApi(
        quotes: [_q1, q2],
        places: [_expired, placed()],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');

    await tester.tap(find.text('Pay ETB 350.00'));
    await pumpABit(tester);

    final calls = fakes.checkout.placeCalls;
    expect(calls.map((c) => c.quoteId), ['q1', 'q2']);
    expect(calls[1].key, isNot(calls[0].key));
    expect(calls.map((c) => c.method), everyElement(PaymentMethod.chapa));
    expect(fakes.checkout.quoteCalls, hasLength(2));
    // Payment started and its page opened.
    expect(fakes.payments.initiateCalls.single.group, 'g1');
    expect(
      fakes.launcher.opened.single.url.toString(),
      'https://checkout.example/pay1',
    );
    expect(fakes.launcher.opened.single.external, isFalse);
    expect(find.text('Waiting for your payment'), findsOneWidget);
  });

  testWidgets('QUOTE_EXPIRED with a new total stops so the customer sees it', (
    tester,
  ) async {
    final q2 = quoteOf('q2', [
      quoteGroup(
        'Abebe Burgers',
        subtotal: 26000,
        delivery: 3000,
        service: 500,
      ),
      quoteGroup(
        'Kebede Pharmacy',
        subtotal: 4500,
        delivery: 2500,
        service: 500,
      ),
    ]);
    final fakes = CheckoutFakes(
      checkout: FakeCheckoutApi(quotes: [_q1, q2], places: [_expired]),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');

    await tester.tap(find.text('Pay ETB 350.00'));
    await tester.pumpAndSettle();

    expect(fakes.checkout.placeCalls, hasLength(1));
    expect(fakes.payments.initiateCalls, isEmpty);
    expect(
      find.text('Prices were updated. Check the new total before paying.'),
      findsOneWidget,
    );
    expect(find.text('Pay ETB 370.00'), findsOneWidget);
    expect(filledEnabled(tester, 'Pay ETB 370.00'), isTrue);
  });

  testWidgets('Pay is off while placing, and a retry after a failure reuses '
      'the Idempotency-Key', (tester) async {
    final fakes = CheckoutFakes(
      checkout: FakeCheckoutApi(
        quotes: [_q1],
        places: [const TimeoutFailure(), placed()],
      ),
    );
    final gate = Completer<void>();
    fakes.checkout.placeGate = () => gate.future;
    await pumpRoutes(tester, fakes, location: '/checkout');

    await tester.tap(find.text('Pay ETB 350.00'));
    await tester.pump();
    final pay = tester.widget<FilledButton>(
      find.ancestor(
        of: find.byType(CircularProgressIndicator),
        matching: find.byType(FilledButton),
      ),
    );
    expect(pay.enabled, isFalse);
    // A second tap while in flight sends nothing.
    await tester.tap(find.byWidget(pay), warnIfMissed: false);
    await tester.pump();
    expect(fakes.checkout.placeCalls, hasLength(1));

    gate.complete();
    await tester.pumpAndSettle();
    expect(
      find.text('The server is taking too long to respond. Please try again.'),
      findsOneWidget,
    );
    expect(filledEnabled(tester, 'Pay ETB 350.00'), isTrue);

    fakes.checkout.placeGate = () async {};
    await tester.tap(find.text('Pay ETB 350.00'));
    await pumpABit(tester);
    final calls = fakes.checkout.placeCalls;
    expect(calls, hasLength(2));
    expect(calls[1].key, calls[0].key);
    expect(calls[1].quoteId, 'q1');
    expect(find.text('Waiting for your payment'), findsOneWidget);
  });

  testWidgets('a refused promo code keeps the last quote and says why; an '
      'accepted one shows the discount', (tester) async {
    final withPromo = quoteOf('q3', [
      quoteGroup(
        'Abebe Burgers',
        subtotal: 24000,
        delivery: 3000,
        service: 500,
        discount: 2000,
      ),
    ], promo: 'ADAMA20');
    final fakes = CheckoutFakes(
      checkout: FakeCheckoutApi(
        quotes: [
          quoteOf('q1', [quoteGroup('Abebe Burgers')]),
          const ServerFailure(statusCode: 422, code: 'PROMO_CODE_INVALID'),
          withPromo,
        ],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');
    expect(find.text('Pay ETB 275.00'), findsOneWidget);

    await _scrollTo(tester, find.text('Apply'));
    await tester.enterText(find.byType(TextField), 'WRONG');
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();
    expect(find.text('This promo code is not valid.'), findsOneWidget);
    expect(find.text('Pay ETB 275.00'), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'adama20');
    await tester.tap(find.text('Apply'));
    await tester.pumpAndSettle();
    expect(fakes.checkout.quoteCalls.last.promo, 'adama20');
    expect(find.text('Promo code ADAMA20 applied'), findsOneWidget);
    expect(find.text('-ETB 20.00'), findsWidgets);
    expect(find.text('Pay ETB 255.00'), findsOneWidget);
  });

  testWidgets('an address outside the delivery area blocks Pay', (
    tester,
  ) async {
    final fakes = CheckoutFakes(
      checkout: FakeCheckoutApi(
        quotes: [
          const ServerFailure(statusCode: 422, code: 'ADDRESS_NOT_SERVED'),
        ],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/checkout');
    expect(
      find.text(
        "We don't deliver to this address yet. Choose another address.",
      ),
      findsOneWidget,
    );
    expect(filledEnabled(tester, 'Checkout'), isFalse);
  });
}
