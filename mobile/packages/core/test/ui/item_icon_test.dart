import 'dart:ui' as ui;

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';

/// Renders [icon] in [theme] and counts its opaque pixels by color.
Future<Map<int, int>> _pixels(
  WidgetTester tester,
  ThemeData theme,
  Widget icon,
) async {
  final boundary = GlobalKey();
  await tester.pumpWidget(
    MaterialApp(
      // A new tree per call: MaterialApp animates between themes.
      key: UniqueKey(),
      theme: theme,
      home: Center(
        child: RepaintBoundary(key: boundary, child: icon),
      ),
    ),
  );
  // The picture decodes outside the fake clock.
  await tester.runAsync(
    () => precacheImage(ItemIconKey.burger.image, boundary.currentContext!),
  );
  await tester.pumpAndSettle();
  final counts = <int, int>{};
  await tester.runAsync(() async {
    final render =
        boundary.currentContext!.findRenderObject()! as RenderRepaintBoundary;
    final image = await render.toImage();
    final bytes = (await image.toByteData(
      format: ui.ImageByteFormat.rawStraightRgba,
    ))!;
    for (var i = 0; i < bytes.lengthInBytes; i += 4) {
      final rgba = bytes.getUint32(i);
      final argb = (rgba >> 8) | ((rgba & 0xFF) << 24);
      counts[argb] = (counts[argb] ?? 0) + 1;
    }
    image.dispose();
  });
  return counts;
}

void main() {
  testWidgets('every icon has its own picture', (tester) async {
    await tester.pumpWidget(const SizedBox());
    final context = tester.element(find.byType(SizedBox));
    await tester.runAsync(() async {
      for (final key in ItemIconKey.values) {
        await precacheImage(
          key.image,
          context,
          onError: (error, _) => fail('${key.wire}: $error'),
        );
      }
    });
  });

  for (final (name, theme, colors) in [
    ('light', AdamaGoTheme.light(), AdamaGoColors.light),
    ('dark', AdamaGoTheme.dark(), AdamaGoColors.dark),
  ]) {
    testWidgets('a selected icon is a filled circle in $name', (tester) async {
      final plainFill = colors.surface2.toARGB32();
      final selectedFill = colors.iconSelectedBg.toARGB32();
      Future<Map<int, int>> pixels({required bool selected}) => _pixels(
        tester,
        theme,
        ItemIcon(ItemIconKey.burger, size: 128, selected: selected),
      );
      final plain = await pixels(selected: false);
      expect(plain[plainFill], greaterThan(1000));
      expect(plain, isNot(contains(selectedFill)));
      final selected = await pixels(selected: true);
      expect(selected[selectedFill], greaterThan(1000));
      expect(selected, isNot(contains(plainFill)));
      // The picture itself: far more colors than a circle has.
      expect(plain.length, greaterThan(500));
      expect(selected.length, greaterThan(500));
    });
  }

  for (final reduceMotion in [false, true]) {
    testWidgets(
      'selecting ${reduceMotion ? 'is instant with Reduce Motion' : 'fades over 150 ms'}',
      (tester) async {
        Future<void> pump({required bool selected}) => tester.pumpWidget(
          MediaQuery(
            data: MediaQueryData(disableAnimations: reduceMotion),
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: Center(
                child: ItemIcon(ItemIconKey.burger, selected: selected),
              ),
            ),
          ),
        );
        const colors = AdamaGoColors.light;
        Color? circle() {
          final box = tester.widget<DecoratedBox>(
            find.descendant(
              of: find.byType(ItemIcon),
              matching: find.byType(DecoratedBox),
            ),
          );
          return (box.decoration as BoxDecoration).color;
        }

        await pump(selected: false);
        expect(circle(), colors.surface2);
        await pump(selected: true);
        await tester.pump(const Duration(milliseconds: 75));
        expect(
          circle(),
          reduceMotion
              ? colors.iconSelectedBg
              : Color.lerp(colors.surface2, colors.iconSelectedBg, 0.5),
        );
        await tester.pump(const Duration(milliseconds: 75));
        expect(circle(), colors.iconSelectedBg);
      },
    );
  }

  test('an unknown or missing API key is the shopping bags', () {
    expect(ItemIconKey.fromWire('shiro-stew'), ItemIconKey.shiroStew);
    expect(ItemIconKey.fromWire('sushi'), ItemIconKey.itemDefault);
    expect(ItemIconKey.fromWire(null), ItemIconKey.itemDefault);
  });
}
