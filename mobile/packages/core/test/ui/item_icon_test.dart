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
  // The SVG decodes outside the fake clock.
  await tester.runAsync(() => Future<void>.delayed(Duration.zero));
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
  for (final (name, theme, colors) in [
    ('light', AdamaGoTheme.light(), AdamaGoColors.light),
    ('dark', AdamaGoTheme.dark(), AdamaGoColors.dark),
  ]) {
    testWidgets('every icon is painted in the $name theme colors', (
      tester,
    ) async {
      for (final key in ItemIconKey.values) {
        final pixels = await _pixels(tester, theme, ItemIcon(key, size: 128));
        for (final color in [
          colors.iconLine,
          key.hotFood ? colors.iconAccent : colors.iconAccentMuted,
          colors.iconBg,
        ]) {
          expect(
            pixels[color.toARGB32()] ?? 0,
            greaterThan(20),
            reason: '${key.wire}: $color',
          );
        }
        // Tangerine is only for hot food.
        if (!key.hotFood) {
          expect(
            pixels,
            isNot(contains(colors.iconAccent.toARGB32())),
            reason: key.wire,
          );
        }
        // The placeholders of the bundled SVG never reach the screen.
        expect(pixels, isNot(contains(0xFF000001)), reason: key.wire);
        expect(pixels, isNot(contains(0xFF000002)), reason: key.wire);
      }
    });
  }

  test('hot food is cooked dishes only', () {
    expect(ItemIconKey.burger.hotFood, isTrue);
    expect(ItemIconKey.injeraCombo.hotFood, isTrue);
    expect(ItemIconKey.pharmacyDefault.hotFood, isFalse);
    expect(ItemIconKey.water.hotFood, isFalse);
  });

  for (final (name, theme, colors) in [
    ('light', AdamaGoTheme.light(), AdamaGoColors.light),
    ('dark', AdamaGoTheme.dark(), AdamaGoColors.dark),
  ]) {
    testWidgets('a selected icon is a filled circle in $name', (tester) async {
      const key = ItemIconKey.burger;
      final fill = colors.iconSelectedBg.toARGB32();
      final line = colors.iconSelectedLine.toARGB32();
      final plain = await _pixels(
        tester,
        theme,
        const ItemIcon(key, size: 128, selected: false),
      );
      expect(plain, isNot(contains(fill)));
      expect(plain, contains(colors.iconBg.toARGB32()));
      final selected = await _pixels(
        tester,
        theme,
        const ItemIcon(key, size: 128, selected: true),
      );
      expect(selected[fill], greaterThan(1000));
      expect(selected[line], greaterThan(20));
      expect(selected, isNot(contains(colors.iconBg.toARGB32())));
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
        double opacity() => tester
            .widget<FadeTransition>(
              find.descendant(
                of: find.byType(AnimatedOpacity),
                matching: find.byType(FadeTransition),
              ),
            )
            .opacity
            .value;
        await pump(selected: false);
        expect(opacity(), 0);
        await pump(selected: true);
        await tester.pump(const Duration(milliseconds: 75));
        expect(opacity(), reduceMotion ? 1 : closeTo(0.5, 0.01));
        await tester.pump(const Duration(milliseconds: 75));
        expect(opacity(), 1);
      },
    );
  }

  test('an unknown or missing API key is the bag', () {
    expect(ItemIconKey.fromWire('shiro-stew'), ItemIconKey.shiroStew);
    expect(ItemIconKey.fromWire('sushi'), ItemIconKey.itemDefault);
    expect(ItemIconKey.fromWire(null), ItemIconKey.itemDefault);
  });
}
