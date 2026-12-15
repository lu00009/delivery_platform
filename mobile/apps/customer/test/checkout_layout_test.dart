import 'package:core/core.dart';
import 'package:customer/src/address/address_form_screen.dart';
import 'package:customer/src/payment/payment_screen.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';

// The cart-to-payment screens lay out at 360 dp in every language, at
// normal and 200 % text size (a layout overflow fails the test).

Cart _problemCart() => cartOf({
  'Abebe Burgers and Juice House': [
    cartItem(
      'i1',
      name: 'Special burger with extra cheese and avocado',
      quantity: 12,
      unitPrice: 125000,
      problems: const [
        CartItemProblem(
          code: CartProblemCode.priceChanged,
          oldUnitPriceSantim: 120000,
          newUnitPriceSantim: 125000,
        ),
        CartItemProblem(code: CartProblemCode.outOfStock, availableQty: 3),
      ],
    ),
    cartItem(
      'i2',
      name: 'Juice',
      problems: const [CartItemProblem(code: CartProblemCode.optionInvalid)],
    ),
  ],
  'Kebede Pharmacy': [cartItem('i3', name: 'Paracetamol')],
}, isOpenNow: false);

void main() {
  for (final language in ['en', 'am', 'om']) {
    for (final scale in [1.0, 2.0]) {
      final name = '$language at ${(scale * 100).round()} %';

      testWidgets('cart with problems lays out ($name)', (tester) async {
        await pumpRoutes(
          tester,
          CheckoutFakes(cart: FakeCartApi(_problemCart())),
          location: '/cart',
          language: language,
          textScale: scale,
        );
        await tester.fling(
          find.byType(Scrollable).first,
          const Offset(0, -3000),
          3000,
        );
        await tester.pumpAndSettle();
      });

      testWidgets('checkout lays out ($name)', (tester) async {
        await pumpRoutes(
          tester,
          CheckoutFakes(
            checkout: FakeCheckoutApi(
              quotes: [
                quoteOf('q1', [
                  quoteGroup(
                    'Abebe Burgers and Juice House',
                    subtotal: 1250000,
                    discount: 20000,
                  ),
                  quoteGroup('Kebede Pharmacy'),
                ], promo: 'ADAMA20'),
              ],
              places: [
                const ServerFailure(statusCode: 422, code: 'DELIVERY_TOO_FAR'),
              ],
            ),
          ),
          location: '/checkout',
          language: language,
          textScale: scale,
        );
        await tester.tap(find.byType(AgButton).last);
        await tester.pumpAndSettle();
        await tester.fling(
          find.byType(Scrollable).first,
          const Offset(0, -3000),
          3000,
        );
        await tester.pumpAndSettle();
      });

      testWidgets('new address lays out ($name)', (tester) async {
        await pumpRoutes(
          tester,
          CheckoutFakes(zones: FakeZoneApi(outside: (_, _) => true)),
          location: '/checkout/address/new',
          language: language,
          textScale: scale,
          settle: false,
        );
        await tester.pump(AddressFormScreen.zoneCheckDelay);
        await pumpABit(tester);
        await tester.fling(
          find.byType(Scrollable).first,
          const Offset(0, -3000),
          3000,
        );
        await tester.pump(const Duration(seconds: 2));
      });

      testWidgets('failed payment lays out ($name)', (tester) async {
        await pumpRoutes(
          tester,
          CheckoutFakes(
            payments: FakePaymentApi(
              statuses: [paymentState(PaymentStatus.failed)],
            ),
          ),
          location: paymentPath('pay1'),
          extra: paymentSession(),
          language: language,
          textScale: scale,
        );
        expect(find.byType(AgButton), findsNWidgets(2));
      });
    }
  }
}
