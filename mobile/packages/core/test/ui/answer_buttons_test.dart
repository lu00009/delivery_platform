import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

Future<void> _pump(WidgetTester tester, {double textScale = 1}) async {
  tester.view
    ..physicalSize = const Size(360, 800)
    ..devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    MaterialApp(
      theme: AdamaGoTheme.light(),
      localizationsDelegates: localizationsDelegates,
      supportedLocales: supportedLocales,
      home: MediaQuery.withClampedTextScaling(
        minScaleFactor: textScale,
        maxScaleFactor: textScale,
        child: Scaffold(
          body: AgAnswerButtons(
            secondary: AgButton(
              label: 'Decline',
              variant: AgButtonVariant.secondary,
              size: AgButtonSize.large,
              onPressed: () {},
            ),
            primary: AgButton(
              label: 'Accept',
              size: AgButtonSize.large,
              onPressed: () {},
            ),
          ),
        ),
      ),
    ),
  );
}

void main() {
  testWidgets('the two answers share the width', (tester) async {
    await _pump(tester);
    final decline = tester.getRect(find.widgetWithText(AgButton, 'Decline'));
    final accept = tester.getRect(find.widgetWithText(AgButton, 'Accept'));
    expect(decline.width, accept.width);
    expect(decline.top, accept.top);
    expect(decline.right, lessThan(accept.left));
  });

  testWidgets('with large text the main answer goes on top', (tester) async {
    await _pump(tester, textScale: 2);
    final decline = tester.getRect(find.widgetWithText(AgButton, 'Decline'));
    final accept = tester.getRect(find.widgetWithText(AgButton, 'Accept'));
    expect(accept.bottom, lessThan(decline.top));
    expect(accept.left, decline.left);
  });
}
