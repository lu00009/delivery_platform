import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

Future<void> pumpGallery(
  WidgetTester tester, {
  required String language,
  double textScale = 1,
}) async {
  SharedPreferences.setMockInitialValues({'settings.language': language});
  final prefs = await SharedPreferences.getInstance();
  // The Design Brief's base layout: 360 × 800.
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      overrides: [sharedPreferencesProvider.overrideWithValue(prefs)],
      child: Consumer(
        builder: (context, ref, _) {
          final lang = ref.watch(effectiveLanguageProvider);
          return MaterialApp(
            theme: adamaGoThemes(lang).light,
            locale: localeOf(lang),
            supportedLocales: supportedLocales,
            localizationsDelegates: localizationsDelegates,
            builder: (context, child) => MediaQuery(
              data: MediaQuery.of(context)
                  .copyWith(textScaler: TextScaler.linear(textScale)),
              child: child!,
            ),
            home: const ComponentGalleryScreen(),
          );
        },
      ),
    ),
  );
  await tester.pump();
}

/// Scrolls through the whole list so every section builds and lays out.
/// Skeletons shimmer forever, so this pumps frames instead of settling.
Future<void> scrollThrough(WidgetTester tester) async {
  for (var i = 0; i < 40; i++) {
    await tester.dragFrom(const Offset(180, 600), const Offset(0, -400));
    await tester.pump(const Duration(milliseconds: 50));
  }
}

void main() {
  for (final language in ['en', 'am', 'om']) {
    testWidgets('gallery lays out at 360 dp in $language, light and dark', (
      tester,
    ) async {
      await pumpGallery(tester, language: language);
      await scrollThrough(tester);
      // Dark tab.
      await tester.tap(find.byType(Tab).last);
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      await scrollThrough(tester);
      expect(tester.takeException(), isNull);
    });
  }

  testWidgets('gallery survives 200 % text size', (tester) async {
    await pumpGallery(tester, language: 'om', textScale: 2);
    await scrollThrough(tester);
    expect(tester.takeException(), isNull);
  });
}
