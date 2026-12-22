import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/checkout_harness.dart';
import 'support/harness.dart';

void main() {
  testWidgets('lines are grouped by merchant, each its own delivery', (
    tester,
  ) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [cartItem('i1', quantity: 2)],
          'Kebede Pharmacy': [
            cartItem('i2', name: 'Paracetamol', unitPrice: 4500),
          ],
        }),
      ),
    );
    await pumpRoutes(tester, fakes, location: '/cart');

    expect(find.text('Abebe Burgers'), findsOneWidget);
    expect(find.text('Kebede Pharmacy'), findsOneWidget);
    expect(find.text('Each shop is delivered separately.'), findsOneWidget);
    expect(
      find.descendant(
        of: find.byKey(const ValueKey('qty-i1')),
        matching: find.text('2'),
      ),
      findsOneWidget,
    );
    // 2 × 120 + 45
    expect(find.text('ETB 285.00'), findsOneWidget);
    expect(filledEnabled(tester, 'Go to checkout'), isTrue);
  });

  testWidgets('price changed: the old and new price are shown, and '
      'accepting saves the line again at the same quantity', (tester) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [
            cartItem(
              'i1',
              quantity: 2,
              unitPrice: 13500,
              snapshotPrice: 12000,
              problems: const [
                CartItemProblem(
                  code: CartProblemCode.priceChanged,
                  oldUnitPriceSantim: 12000,
                  newUnitPriceSantim: 13500,
                ),
              ],
            ),
          ],
        }),
      ),
    );
    await pumpRoutes(tester, fakes, location: '/cart');

    expect(
      find.text('Price changed from ETB 120.00 to ETB 135.00.'),
      findsOneWidget,
    );
    expect(
      find.text('Fix the items marked above to continue.'),
      findsOneWidget,
    );
    expect(filledEnabled(tester, 'Go to checkout'), isFalse);

    await tester.tap(find.text('Accept new price'));
    await tester.pumpAndSettle();

    expect(fakes.cart.updates, [(itemId: 'i1', quantity: 2)]);
    expect(find.textContaining('Price changed'), findsNothing);
    expect(filledEnabled(tester, 'Go to checkout'), isTrue);
  });

  testWidgets('out of stock offers the quantity left; an unavailable or '
      'sold-out line offers Remove', (tester) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [
            cartItem(
              'i1',
              quantity: 5,
              problems: const [
                CartItemProblem(
                  code: CartProblemCode.outOfStock,
                  availableQty: 3,
                ),
              ],
            ),
            cartItem(
              'i2',
              name: 'Juice',
              problems: const [
                CartItemProblem(code: CartProblemCode.productUnavailable),
              ],
            ),
            cartItem(
              'i3',
              name: 'Cake',
              problems: const [
                CartItemProblem(
                  code: CartProblemCode.outOfStock,
                  availableQty: 0,
                ),
              ],
            ),
          ],
        }),
      ),
    );
    await pumpRoutes(tester, fakes, location: '/cart');

    expect(find.text('Only 3 left.'), findsOneWidget);
    expect(find.text('No longer available.'), findsOneWidget);
    expect(find.text('Out of stock.'), findsOneWidget);

    await tester.tap(find.text('Change to 3'));
    await tester.pumpAndSettle();
    expect(fakes.cart.updates, [(itemId: 'i1', quantity: 3)]);

    await tester.tap(find.text('Remove').first);
    await tester.pumpAndSettle();
    expect(fakes.cart.deletes, ['i2']);
    expect(find.text('Juice'), findsNothing);

    await tester.tap(find.text('Remove'));
    await tester.pumpAndSettle();
    expect(fakes.cart.deletes, ['i2', 'i3']);
    expect(filledEnabled(tester, 'Go to checkout'), isTrue);
  });

  testWidgets('a failed fix shows the error and reloads the cart', (
    tester,
  ) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [
            cartItem(
              'i1',
              problems: const [
                CartItemProblem(
                  code: CartProblemCode.priceChanged,
                  oldUnitPriceSantim: 12000,
                  newUnitPriceSantim: 12500,
                ),
              ],
            ),
          ],
        }),
      ),
    );
    fakes.cart.respond = () async =>
        throw const ServerFailure(statusCode: 409, code: 'OUT_OF_STOCK');
    await pumpRoutes(tester, fakes, location: '/cart');

    await tester.tap(find.text('Accept new price'));
    await tester.pumpAndSettle();
    expect(
      find.text('There is not enough of this item in stock.'),
      findsOneWidget,
    );
    expect(find.text('Accept new price'), findsOneWidget);
  });

  testWidgets('an empty cart says so', (tester) async {
    await pumpRoutes(tester, CheckoutFakes(), location: '/cart');
    expect(find.text('Your cart is empty'), findsOneWidget);
    expect(find.text('Go to checkout'), findsNothing);
  });

  testWidgets('+ and − change the quantity; − at 1 removes the line', (
    tester,
  ) async {
    final fakes = CheckoutFakes(
      cart: FakeCartApi(
        cartOf({
          'Abebe Burgers': [
            cartItem('i1', quantity: 1),
            cartItem('i2', name: 'Fries', quantity: 1),
          ],
        }),
      ),
    );
    await pumpRoutes(tester, fakes, location: '/cart');

    Finder button(String item, String tooltip) => find.descendant(
      of: find.byKey(ValueKey('qty-$item')),
      matching: find.byTooltip(tooltip),
    );

    await tester.tap(button('i1', 'Increase quantity'));
    await tester.pumpAndSettle();
    expect(fakes.cart.updates, [(itemId: 'i1', quantity: 2)]);

    await tester.tap(button('i2', 'Decrease quantity'));
    await tester.pumpAndSettle();
    expect(fakes.cart.deletes, ['i2']);
    expect(find.text('Fries'), findsNothing);
  });
}
