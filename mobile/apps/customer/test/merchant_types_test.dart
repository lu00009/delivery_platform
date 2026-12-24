import 'dart:async';

import 'package:core/core.dart';
import 'package:customer/src/home/home_screen.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/harness.dart';

void main() {
  testWidgets('home leaves out a merchant type that is switched off', (
    tester,
  ) async {
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      browse: FakeBrowseApi(
        merchant(isOpenNow: true),
        cards: [card('a')],
        categories: const [MerchantCategory.food, MerchantCategory.groceryShop],
      ),
      withLocation: true,
    );
    await tester.pumpAndSettle();

    final chips = find.byType(AgCategoryButton);
    expect(chips, findsNWidgets(2));
    expect(
      tester.widgetList<AgCategoryButton>(chips).map((c) => c.label),
      isNot(contains('Pharmacy')),
    );
  });

  testWidgets('home offers every type that is on', (tester) async {
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      browse: FakeBrowseApi(merchant(isOpenNow: true), cards: [card('a')]),
      withLocation: true,
    );
    await tester.pumpAndSettle();

    expect(find.byType(AgCategoryButton), findsNWidgets(3));
  });

  testWidgets('pull to refresh picks up a type switched off meanwhile', (
    tester,
  ) async {
    final browse = FakeBrowseApi(merchant(isOpenNow: true), cards: [card('a')]);
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      browse: browse,
      withLocation: true,
    );
    await tester.pumpAndSettle();
    expect(find.byType(AgCategoryButton), findsNWidgets(3));

    browse.categories = const [
      MerchantCategory.food,
      MerchantCategory.groceryShop,
    ];
    await tester.fling(
      find.byType(AgMerchantCard).first,
      const Offset(0, 400),
      1000,
    );
    await tester.pumpAndSettle();

    expect(find.byType(AgCategoryButton), findsNWidgets(2));
  });

  testWidgets('no type shows until the active types have loaded', (
    tester,
  ) async {
    final browse = FakeBrowseApi(
      merchant(isOpenNow: true),
      cards: [card('a')],
      categories: const [MerchantCategory.food, MerchantCategory.groceryShop],
    )..categoriesGate = Completer<void>();
    await pumpCustomer(
      tester,
      home: const HomeScreen(),
      browse: browse,
      withLocation: true,
    );
    await tester.pump();

    expect(find.byType(AgCategoryButton), findsNothing);

    browse.categoriesGate!.complete();
    await tester.pumpAndSettle();

    expect(find.byType(AgCategoryButton), findsNWidgets(2));
    expect(
      tester
          .widgetList<AgCategoryButton>(find.byType(AgCategoryButton))
          .map((c) => c.label),
      isNot(contains('Pharmacy')),
    );
  });
}
