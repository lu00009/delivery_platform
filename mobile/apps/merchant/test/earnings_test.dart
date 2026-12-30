import 'package:core/core.dart';
import 'package:core/testing.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

void main() {
  testWidgets('the owner withdraws from Earnings', (tester) async {
    final fakes = StoreFakes()
      ..payouts.history = [payoutOf(kind: PayoutKind.weekly)];
    await pumpStore(tester, fakes);
    await tester.tap(find.text('Settings'));
    await pumpABit(tester);
    await tester.tap(find.text('Earnings'));
    await tester.pumpAndSettle();
    expect(find.text('ETB 1,500.00'), findsOneWidget);
    expect(find.text('Automatic weekly payout'), findsOneWidget);

    await tester.tap(find.byKey(const ValueKey('payout-withdraw')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('payout-withdraw-send')));
    await tester.pumpAndSettle();
    expect(fakes.payouts.calls, ['withdraw:150000']);
    expect(find.text('ETB 0.00'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('the payout account opens from Earnings', (tester) async {
    final fakes = StoreFakes();
    final (router, _) = await pumpStore(tester, fakes);
    router.push<void>('/earnings').ignore();
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const ValueKey('payout-account')));
    await tester.pumpAndSettle();

    expect(find.byType(PayoutAccountScreen), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('staff have no way in', (tester) async {
    final fakes = StoreFakes(role: UserRole.merchantStaff)
      ..api.stores = {null: store(owner: false)};
    final (router, _) = await pumpStore(tester, fakes);
    await tester.tap(find.text('Settings'));
    await pumpABit(tester);
    expect(find.text('Earnings'), findsNothing);

    for (final path in ['/earnings', payoutAccountPath]) {
      router.push<void>(path).ignore();
      await tester.pumpAndSettle();
      expect(
        find.text('Only the store owner can see earnings.'),
        findsOneWidget,
      );
      router.pop();
      await tester.pumpAndSettle();
    }
    await unmount(tester);
  });
}
