import 'dart:convert';
import 'dart:io';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';

/// Loads the bundled fonts, so golden images show real text and icons
/// instead of flutter_test's boxes.
Future<void> loadAppFonts() async {
  final manifest =
      jsonDecode(await rootBundle.loadString('FontManifest.json')) as List;
  for (final entry in manifest.cast<Map<String, Object?>>()) {
    final loader = FontLoader(entry['family']! as String);
    for (final font in (entry['fonts']! as List).cast<Map<String, Object?>>()) {
      loader.addFont(rootBundle.load(Uri.decodeFull(font['asset']! as String)));
    }
    await loader.load();
  }
}

/// Decodes the pictures of the item icons on screen, which the fake clock of a
/// widget test never does.
Future<void> loadItemIcons(WidgetTester tester) async {
  final icons = find.byType(ItemIcon).evaluate().toList();
  await tester.runAsync(
    () => Future.wait([
      for (final icon in icons)
        precacheImage((icon.widget as ItemIcon).iconKey.image, icon),
    ]),
  );
  await tester.pump();
}

/// Accepts tiny differences in edge smoothing between machines, which a
/// changed color or layout is far above.
class TolerantComparator extends LocalFileComparator {
  TolerantComparator(super.testFile);

  static const maxDiff = 0.002;

  @override
  Future<bool> compare(Uint8List imageBytes, Uri golden) async {
    final result = await GoldenFileComparator.compareLists(
      imageBytes,
      await getGoldenBytes(golden),
    );
    if (result.passed || result.diffPercent <= maxDiff) {
      result.dispose();
      return true;
    }
    final error = await generateFailureOutput(result, golden, basedir);
    result.dispose();
    throw FlutterError(error);
  }
}

/// Uses [TolerantComparator] for the golden files next to [testFile].
void useTolerantGoldens(String testFile) {
  goldenFileComparator = TolerantComparator(
    Directory.current.uri.resolve(testFile),
  );
}
