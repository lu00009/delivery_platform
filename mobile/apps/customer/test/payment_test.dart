import 'dart:convert';
import 'dart:ui';

import 'package:core/core.dart';
import 'package:customer/src/payment/payment_screen.dart';
import 'package:customer/src/payment/pending_payment.dart';
import 'package:customer/src/routes.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';

const _waiting = 'Waiting for your payment';
const _succeeded = 'Payment received';

Future<void> _returnFromBrowser(WidgetTester tester) async {
  tester.binding
    ..handleAppLifecycleStateChanged(AppLifecycleState.inactive)
    ..handleAppLifecycleStateChanged(AppLifecycleState.hidden)
    ..handleAppLifecycleStateChanged(AppLifecycleState.paused);
  await tester.pump();
  tester.binding
    ..handleAppLifecycleStateChanged(AppLifecycleState.hidden)
    ..handleAppLifecycleStateChanged(AppLifecycleState.inactive)
    ..handleAppLifecycleStateChanged(AppLifecycleState.resumed);
  await pumpABit(tester);
}

Future<String?> _savedPending() async => (await SharedPreferences.getInstance())
    .getString('customer.pending_payment');

void main() {
  testWidgets('full flow: cart → checkout → payment page → pending, then '
      'succeeded from the status poll', (tester) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [cartItem('i1', quantity: 2)],
        }),
      ),
      checkout: FakeCheckoutApi(
        quotes: [
          quoteOf('q1', [quoteGroup('Abebe Burgers')]),
        ],
      ),
      payments: FakePaymentApi(
        statuses: [
          paymentState(PaymentStatus.initiated),
          paymentState(PaymentStatus.pending),
          paymentState(PaymentStatus.succeeded),
        ],
      ),
    );
    await pumpRoutes(tester, fakes, location: '/cart');

    await tester.tap(find.text('Go to checkout'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Pay ETB 275.00'));
    await pumpABit(tester);

    // Saved before the page opened, for a restart mid-payment.
    final saved = jsonDecode((await _savedPending())!) as Map<String, Object?>;
    expect(saved['payment_id'], 'pay1');
    expect(fakes.launcher.opened, hasLength(1));
    expect(fakes.payments.polls, 1);
    expect(find.text(_waiting), findsOneWidget);

    // Coming back from the page proves nothing: still waiting.
    await _returnFromBrowser(tester);
    expect(fakes.payments.polls, 2);
    expect(find.text(_waiting), findsOneWidget);
    expect(find.text(_succeeded), findsNothing);

    await tester.pump(PaymentScreen.pollEvery);
    await pumpABit(tester);
    expect(fakes.payments.polls, 3);
    expect(find.text(_succeeded), findsOneWidget);
    expect(find.text('ETB 275.00'), findsOneWidget);
    expect(await _savedPending(), isNull);

    // No more polling once settled.
    await tester.pump(const Duration(seconds: 30));
    expect(fakes.payments.polls, 3);
    await tester.tap(find.text('Back to home'));
    await tester.pumpAndSettle();
    expect(find.text('HOME'), findsOneWidget);
  });

  testWidgets('pending: polls every 3 s for 2 minutes, then offers Check '
      'again', (tester) async {
    final fakes = CheckoutFakes(
      payments: FakePaymentApi(statuses: [paymentState(PaymentStatus.pending)]),
    );
    await pumpRoutes(
      tester,
      fakes,
      location: paymentPath('pay1'),
      extra: paymentSession(),
      settle: false,
    );
    await pumpABit(tester);
    expect(fakes.payments.polls, 1);

    await tester.pump(PaymentScreen.pollEvery);
    await pumpABit(tester);
    expect(fakes.payments.polls, 2);

    for (
      var t = Duration.zero;
      t < PaymentScreen.pollFor;
      t += PaymentScreen.pollEvery
    ) {
      await tester.pump(PaymentScreen.pollEvery);
    }
    await pumpABit(tester);
    // One poll right away, then one every 3 s for 2 minutes.
    expect(fakes.payments.polls, 41);
    expect(find.text('Still waiting for confirmation'), findsOneWidget);
    expect(find.text('Check again'), findsOneWidget);
    expect(find.text(_succeeded), findsNothing);

    await tester.pump(const Duration(minutes: 1));
    expect(fakes.payments.polls, 41, reason: 'stopped after 2 minutes');

    fakes.payments.statuses.add(paymentState(PaymentStatus.succeeded));
    await tester.tap(find.text('Check again'));
    await pumpABit(tester);
    expect(fakes.payments.polls, 42);
    expect(find.text(_succeeded), findsOneWidget);
  });

  testWidgets('failed: says so, and Pay again starts a new attempt for the '
      'same checkout and opens its page', (tester) async {
    final fakes = CheckoutFakes(
      payments: FakePaymentApi(
        sessions: [paymentSession(id: 'pay2')],
        statuses: [
          paymentState(PaymentStatus.failed),
          paymentState(PaymentStatus.pending, id: 'pay2'),
        ],
      ),
    );
    await pumpRoutes(
      tester,
      fakes,
      location: paymentPath('pay1'),
      extra: paymentSession(),
      settle: false,
    );
    await pumpABit(tester);

    expect(find.text("Payment didn't go through"), findsOneWidget);
    expect(find.text(_succeeded), findsNothing);
    expect(await _savedPending(), isNull);

    await tester.tap(find.text('Pay again'));
    await pumpABit(tester);

    final call = fakes.payments.initiateCalls.single;
    expect(call.group, 'g1');
    expect(call.key, isNotEmpty);
    expect(fakes.launcher.opened.map((o) => o.url.toString()), [
      'https://checkout.example/pay1',
      'https://checkout.example/pay2',
    ]);
    expect(find.text(_waiting), findsOneWidget);
    final saved = jsonDecode((await _savedPending())!) as Map<String, Object?>;
    expect(saved['payment_id'], 'pay2');
  });

  testWidgets('telebirr opens in its own app', (tester) async {
    final fakes = CheckoutFakes();
    await pumpRoutes(
      tester,
      fakes,
      location: paymentPath('pay1'),
      extra: paymentSession(provider: PaymentProviderName.telebirr),
      settle: false,
    );
    await pumpABit(tester);
    expect(fakes.launcher.opened.single.external, isTrue);
  });

  testWidgets('after a restart, the status screen polls without opening the '
      'page again', (tester) async {
    final fakes = CheckoutFakes(
      payments: FakePaymentApi(
        statuses: [paymentState(PaymentStatus.succeeded)],
      ),
    );
    await pumpRoutes(
      tester,
      fakes,
      location: paymentPath('pay1'),
      prefs: {
        'customer.pending_payment': jsonEncode(
          PendingPayment(
            paymentId: 'pay1',
            checkoutGroupId: 'g1',
            startedAt: testNow,
          ).toJson(),
        ),
      },
    );
    expect(fakes.launcher.opened, isEmpty);
    expect(find.text(_succeeded), findsOneWidget);
    expect(await _savedPending(), isNull);
  });

  group('restart during payment', () {
    const user = AuthUser(
      id: 'u1',
      phone: '+251911223344',
      phoneVerified: true,
      role: UserRole.customer,
      status: UserStatus.active,
      fullName: null,
    );

    String? route(String location, {String? pending}) => customerRoute(
      session: const SignedIn(user),
      languageChosen: true,
      hasDeliveryLocation: true,
      location: location,
      pendingPaymentId: pending,
    );

    test('a start that would open home opens the pending payment', () {
      expect(route('/splash', pending: 'pay1'), '/payments/pay1');
      expect(route('/splash'), '/');
      // Only on start: home stays reachable from the status screen.
      expect(route('/', pending: 'pay1'), isNull);
    });

    test('only a payment started in the last 30 minutes counts', () {
      final p = PendingPayment(
        paymentId: 'pay1',
        checkoutGroupId: 'g1',
        startedAt: testNow,
      );
      expect(p.isRecent(testNow.add(const Duration(minutes: 29))), isTrue);
      expect(p.isRecent(testNow.add(const Duration(minutes: 30))), isFalse);
      expect(
        PendingPayment.tryParse(jsonDecode(jsonEncode(p.toJson()))),
        isA<PendingPayment>().having((x) => x.paymentId, 'id', 'pay1'),
      );
    });
  });
}
