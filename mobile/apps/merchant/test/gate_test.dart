import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

void main() {
  testWidgets('a customer account is told this app is for stores', (
    tester,
  ) async {
    final fakes = StoreFakes(role: UserRole.customer);
    await pumpStore(tester, fakes);

    expect(find.text("This isn't a store account"), findsOneWidget);
    expect(find.text('Open the web portal'), findsNothing);
    expect(find.text('Sign out'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('an owner without a store is sent to the web portal', (
    tester,
  ) async {
    final fakes = StoreFakes()..api.stores = {};
    await pumpStore(tester, fakes);

    expect(find.text('Register your store first'), findsOneWidget);
    await tester.tap(find.text('Open the web portal'));
    await pumpABit(tester);
    expect(fakes.opened, [Uri.parse('https://portal.test')]);
    await unmount(tester);
  });

  testWidgets('a rejected store shows why and links to the portal', (
    tester,
  ) async {
    final fakes = StoreFakes()
      ..api.stores = {
        null: store(
          status: MerchantStatus.rejected,
          rejectionReason: 'Licence photo is blurry',
        ),
      };
    await pumpStore(tester, fakes);

    expect(find.text("Your store can't take orders yet"), findsOneWidget);
    expect(find.textContaining('was not approved'), findsOneWidget);
    expect(find.text('Reason: Licence photo is blurry'), findsOneWidget);
    expect(find.text('Open the web portal'), findsOneWidget);
    expect(find.text('Orders'), findsNothing);
    await unmount(tester);
  });

  testWidgets('a store in review says so; check again picks up approval', (
    tester,
  ) async {
    final fakes = StoreFakes()
      ..api.stores = {null: store(status: MerchantStatus.submitted)};
    await pumpStore(tester, fakes);
    expect(find.textContaining("We're reviewing"), findsOneWidget);

    fakes.api.stores = {null: store()};
    await tester.tap(find.text('Check again'));
    await pumpABit(tester);

    expect(find.text('Abebe Burgers'), findsNothing); // inbox, not settings
    expect(find.textContaining('No new orders'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('staff (no status in their view) go straight to the orders', (
    tester,
  ) async {
    final fakes = StoreFakes(role: UserRole.merchantStaff)
      ..api.stores = {null: store(owner: false)};
    await pumpStore(tester, fakes);

    expect(find.textContaining('No new orders'), findsOneWidget);
    await unmount(tester);
  });

  testWidgets('someone with several stores picks one, kept for next time', (
    tester,
  ) async {
    final fakes = StoreFakes()
      ..api.meFailure = const ServerFailure(
        statusCode: 422,
        code: 'MERCHANT_ID_REQUIRED',
        details: {
          'merchant_ids': ['m1', 'm2'],
        },
      )
      ..api.stores = {
        'm1': store(),
        'm2': store(id: 'm2', name: 'Abebe Burgers Bole'),
      };
    final (_, container) = await pumpStore(tester, fakes);

    expect(find.text('Choose a store'), findsOneWidget);
    await tester.tap(find.text('Abebe Burgers Bole'));
    await pumpABit(tester);

    expect(find.textContaining('No new orders'), findsOneWidget);
    final prefs = container.read(sharedPreferencesProvider);
    expect(prefs.getString('store.merchant_id'), 'm2');
    await unmount(tester);
  });

  testWidgets('a saved store the user left is forgotten', (tester) async {
    final fakes = StoreFakes();
    final (_, container) = await pumpStore(
      tester,
      fakes,
      prefs: {'store.merchant_id': 'gone'},
    );

    expect(find.textContaining('No new orders'), findsOneWidget);
    expect(
      container.read(sharedPreferencesProvider).getString('store.merchant_id'),
      isNull,
    );
    await unmount(tester);
  });

  testWidgets('an error loading the store offers retry', (tester) async {
    final fakes = StoreFakes()
      ..api.meFailure = const ServerFailure(statusCode: 500, code: 'INTERNAL');
    await pumpStore(tester, fakes);

    expect(find.text('Try again'), findsOneWidget);
    fakes.api.meFailure = null;
    await tester.tap(find.text('Try again'));
    await pumpABit(tester);
    expect(find.byType(NavigationBar), findsOneWidget);
    await unmount(tester);
  });
}
