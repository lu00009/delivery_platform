import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

/// Bottom sheets and dialogs animate in.
Future<void> pumpSheet(WidgetTester tester) async {
  await tester.pump();
  await tester.pump(const Duration(milliseconds: 400));
}

void main() {
  late StoreFakes fakes;

  setUp(() {
    fakes = StoreFakes()
      ..api.orderList = [summary('1')]
      ..api.details = {'1': detail('1')};
  });

  testWidgets('shows items with options and notes, totals and time left', (
    tester,
  ) async {
    await pumpStore(tester, fakes, location: '/orders/1');

    expect(find.text('Order #AD-1'), findsOneWidget);
    expect(find.text('2×'), findsOneWidget);
    expect(find.text('Special burger'), findsOneWidget);
    expect(find.text('Size: Large'), findsOneWidget);
    expect(find.text('Note: No onions please'), findsOneWidget);
    expect(find.text('Auto-reject in 4:00'), findsOneWidget);
    expect(find.text('ETB 216.00'), findsOneWidget); // you earn
    expect(find.text('Customer: +2519******12'), findsOneWidget);
    expect(find.text('Deliver to'), findsNothing); // only after accepting
    // The order open on screen does not ring.
    expect(fakes.alarm.log, isEmpty);
    await unmount(tester);
  });

  testWidgets('accept with a prep time from the picker', (tester) async {
    await pumpStore(tester, fakes, location: '/orders/1');

    await tester.tap(find.text('Accept'));
    await pumpSheet(tester);
    expect(find.text('How long will it take?'), findsOneWidget);
    for (final m in [10, 15, 20, 30, 45]) {
      expect(find.text('$m min'), findsOneWidget);
    }
    // The store's usual 20 minutes is preselected.
    expect(find.text('Accept · 20 min'), findsOneWidget);
    await tester.tap(find.text('30 min'));
    await tester.pump();
    await tester.tap(find.text('Accept · 30 min'));
    await pumpSheet(tester);
    await pumpABit(tester);

    expect(fakes.api.calls.single, isCall('accept', {'id': '1', 'prep': 30}));
    expect(find.text('Start preparing'), findsOneWidget);
    expect(find.text('Deliver to'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('reject needs a reason, and a note for "other"', (tester) async {
    await pumpStore(tester, fakes, location: '/orders/1');

    await tester.tap(find.text('Reject'));
    await pumpSheet(tester);
    final confirm = find.widgetWithText(FilledButton, 'Reject order');
    expect(tester.widget<FilledButton>(confirm).onPressed, isNull);

    await tester.tap(find.text('Other reason'));
    await tester.pump();
    await tester.tap(confirm);
    await tester.pump();
    expect(find.text('Write a short reason.'), findsOneWidget);
    expect(fakes.api.calls, isEmpty);

    await tester.enterText(find.byType(TextField), 'Gas ran out');
    await tester.tap(confirm);
    await pumpSheet(tester);
    await pumpABit(tester);

    expect(
      fakes.api.calls.single,
      isCall('reject', {
        'id': '1',
        'reason': RejectReason.other,
        'note': 'Gas ran out',
      }),
    );
    expect(find.text('Reason: Other reason'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('reject with a listed reason sends no note', (tester) async {
    await pumpStore(tester, fakes, location: '/orders/1');

    await tester.tap(find.text('Reject'));
    await pumpSheet(tester);
    await tester.tap(find.text('Items out of stock'));
    await tester.pump();
    await tester.tap(find.text('Reject order'));
    await pumpSheet(tester);
    await pumpABit(tester);

    expect(
      fakes.api.calls.single,
      isCall('reject', {
        'id': '1',
        'reason': RejectReason.outOfStock,
        'note': null,
      }),
    );
    await unmount(tester);
  });

  testWidgets('preparing, then ready for pickup', (tester) async {
    fakes.api.details = {'1': detail('1', status: OrderStatus.accepted)};
    await pumpStore(tester, fakes, location: '/orders/1');

    await tester.tap(find.text('Start preparing'));
    await pumpABit(tester);
    await tester.tap(find.text('Ready for pickup'));
    await pumpABit(tester);

    expect(fakes.api.calls.map((c) => c.$1), ['preparing', 'ready']);
    expect(find.text('Start preparing'), findsNothing);
    expect(find.text('Ready for pickup'), findsWidgets); // the status pill
    await unmount(tester);
  });

  testWidgets('someone else answered first: says so and shows the latest', (
    tester,
  ) async {
    await pumpStore(tester, fakes, location: '/orders/1');
    fakes.api.writeFailure = const ServerFailure(
      statusCode: 409,
      code: 'INVALID_TRANSITION',
    );
    fakes.api.details = {
      '1': detail(
        '1',
        status: OrderStatus.rejected,
        cancelReason: 'MERCHANT_TIMEOUT',
      ),
    };

    await tester.tap(find.text('Accept'));
    await pumpSheet(tester);
    await tester.tap(find.text('Accept · 20 min'));
    await pumpSheet(tester);
    await pumpABit(tester);

    expect(
      find.text('This order changed in the meantime. Showing the latest.'),
      findsOneWidget,
    );
    expect(find.text('Reason: Not answered in time'), findsOneWidget);
    expect(find.text('Accept'), findsNothing);
    await unmount(tester);
  });

  testWidgets('an unknown order shows the error with retry', (tester) async {
    await pumpStore(tester, fakes, location: '/orders/nope');

    expect(find.text('Try again'), findsOneWidget);
    await unmount(tester);
  });
}
