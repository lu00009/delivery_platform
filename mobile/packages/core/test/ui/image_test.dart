import 'package:cached_network_image/cached_network_image.dart';
import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

/// Photos: a skeleton while they load, the item's picture when there is none
/// or it fails.
void main() {
  Future<void> pump(WidgetTester tester, Widget child) => tester.pumpWidget(
    MaterialApp(
      theme: AdamaGoTheme.light(),
      localizationsDelegates: CoreLocalizations.localizationsDelegates,
      supportedLocales: CoreLocalizations.supportedLocales,
      home: Scaffold(body: Center(child: child)),
    ),
  );

  CachedNetworkImage photo(WidgetTester tester) =>
      tester.widget(find.byType(CachedNetworkImage));

  testWidgets('no photo: the item picture, nothing to download', (
    tester,
  ) async {
    await pump(tester, const AgItemImage(url: null, icon: ItemIconKey.burger));

    expect(find.byType(ItemIcon), findsOneWidget);
    expect(find.byType(CachedNetworkImage), findsNothing);
  });

  testWidgets('loading: a skeleton; failed: the item picture', (tester) async {
    await pump(
      tester,
      const AgItemImage(
        url: 'https://img.test/a.webp',
        icon: ItemIconKey.burger,
      ),
    );
    final context = tester.element(find.byType(CachedNetworkImage));

    await pump(tester, photo(tester).placeholder!(context, ''));
    expect(find.byType(AgSkeleton), findsOneWidget);

    await pump(
      tester,
      const AgItemImage(
        url: 'https://img.test/a.webp',
        icon: ItemIconKey.burger,
      ),
    );
    final again = tester.element(find.byType(CachedNetworkImage));
    await pump(tester, photo(tester).errorWidget!(again, '', Object()));
    expect(find.byType(ItemIcon), findsOneWidget);
    expect(find.byIcon(AgIcons.imageBroken), findsNothing);
  });
}
