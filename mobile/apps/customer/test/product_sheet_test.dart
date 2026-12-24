import 'package:core/core.dart';
import 'package:customer/src/product/product_sheet.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

/// A button that opens the burger's sheet and shows whether it was added.
class _Host extends StatefulWidget {
  const _Host();

  @override
  State<_Host> createState() => _HostState();
}

class _HostState extends State<_Host> {
  bool? _added;

  @override
  Widget build(BuildContext context) => Scaffold(
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextButton(
            onPressed: () async {
              final added = await showProductSheet(context, product: burger());
              setState(() => _added = added);
            },
            child: const Text('open'),
          ),
          Text('added: $_added'),
        ],
      ),
    ),
  );
}

Future<void> openSheet(WidgetTester tester) async {
  await tester.tap(find.text('open'));
  await tester.pumpAndSettle();
}

/// Options may be below the fold: scroll to them like a customer would.
Future<void> tapOption(WidgetTester tester, String name) async {
  await tester.ensureVisible(find.text(name));
  await tester.pumpAndSettle();
  await tester.tap(find.text(name));
}

Future<void> tapAdd(WidgetTester tester) async {
  await tester.tap(find.textContaining('Add to cart'));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('a required group must be chosen before adding', (tester) async {
    final cart = FakeCartApi();
    await pumpCustomer(tester, home: const _Host(), cart: cart);
    await openSheet(tester);

    expect(find.text('Required · Choose 1'), findsOneWidget);
    expect(find.text('Optional · Choose up to 2'), findsOneWidget);
    expect(find.text('Add to cart · ETB 120.00'), findsOneWidget);
    // No error before the first try.
    expect(find.text('Choose at least 1.'), findsNothing);

    await tapAdd(tester);
    expect(cart.calls, isEmpty);
    expect(find.text('Choose at least 1.'), findsOneWidget);
    expect(find.text('Complete the choices marked above.'), findsOneWidget);

    await tapOption(tester, 'Large');
    await tester.pumpAndSettle();
    expect(find.text('Choose at least 1.'), findsNothing);
    expect(find.text('Add to cart · ETB 150.00'), findsOneWidget);

    await tester.tap(find.byTooltip('Increase quantity'));
    await tester.pumpAndSettle();
    expect(find.text('Add to cart · ETB 300.00'), findsOneWidget);

    await tester.enterText(find.byType(TextField), '  no onions ');
    await tapAdd(tester);

    expect(cart.calls, hasLength(1));
    final call = cart.calls.single;
    expect(call.productId, 'burger');
    expect(call.quantity, 2);
    expect(call.optionIds, ['large']);
    expect(call.note, 'no onions');
    expect(call.idempotencyKey, isNotEmpty);
    // The sheet closed and reported the item as added.
    expect(find.text('added: true'), findsOneWidget);
  });

  testWidgets('a multi-choice group stops at its maximum', (tester) async {
    await pumpCustomer(tester, home: const _Host());
    await openSheet(tester);

    CheckboxListTile tile(String name) => tester.widget<CheckboxListTile>(
      find.widgetWithText(CheckboxListTile, name),
    );

    await tapOption(tester, 'Large');
    await tapOption(tester, 'Cheese');
    await tester.pumpAndSettle();
    await tapOption(tester, 'Egg');
    await tester.pumpAndSettle();

    expect(tile('Cheese').value, isTrue);
    expect(tile('Egg').value, isTrue);
    expect(tile('Avocado').onChanged, isNull, reason: 'max 2 reached');

    await tapOption(tester, 'Avocado');
    await tester.pumpAndSettle();
    expect(tile('Avocado').value, isFalse);
    // 120 + 30 + 10 + 5
    expect(find.text('Add to cart · ETB 165.00'), findsOneWidget);

    // Un-choosing one frees a slot.
    await tapOption(tester, 'Egg');
    await tester.pumpAndSettle();
    expect(tile('Avocado').onChanged, isNotNull);
  });

  testWidgets('a failed add keeps the sheet open, and repeating the same add '
      'reuses its Idempotency-Key', (tester) async {
    final cart = FakeCartApi()
      ..respond = () async =>
          throw const ServerFailure(statusCode: 409, code: 'OUT_OF_STOCK');
    await pumpCustomer(tester, home: const _Host(), cart: cart);
    await openSheet(tester);
    await tapOption(tester, 'Small');
    await tester.pumpAndSettle();

    await tapAdd(tester);
    expect(
      find.text('There is not enough of this item in stock.'),
      findsOneWidget,
    );
    expect(find.text('added: null'), findsOneWidget);

    cart.respond = () async {};
    await tapAdd(tester);
    expect(cart.calls, hasLength(2));
    expect(cart.calls[1].idempotencyKey, cart.calls[0].idempotencyKey);
    expect(find.text('added: true'), findsOneWidget);
  });

  testWidgets('a changed choice gets a new Idempotency-Key', (tester) async {
    final cart = FakeCartApi()
      ..respond = () async => throw const TimeoutFailure();
    await pumpCustomer(tester, home: const _Host(), cart: cart);
    await openSheet(tester);
    await tapOption(tester, 'Small');
    await tester.pumpAndSettle();
    await tapAdd(tester);

    await tapOption(tester, 'Large');
    await tester.pumpAndSettle();
    await tapAdd(tester);

    expect(cart.calls, hasLength(2));
    expect(cart.calls[1].idempotencyKey, isNot(cart.calls[0].idempotencyKey));
  });
}
