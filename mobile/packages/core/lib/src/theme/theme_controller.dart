import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/enums.dart';
import '../providers.dart';
import 'adamago_tokens.dart';

/// Light, dark or follow the system (default). Saved on the device.
final themeModeProvider = NotifierProvider<ThemeModeController, ThemeMode>(
  ThemeModeController.new,
);

class ThemeModeController extends Notifier<ThemeMode> {
  static const _key = 'settings.theme_mode';

  @override
  ThemeMode build() {
    final saved = ref.watch(sharedPreferencesProvider).getString(_key);
    return ThemeMode.values.asNameMap()[saved] ?? ThemeMode.system;
  }

  Future<void> set(ThemeMode mode) async {
    state = mode;
    final prefs = ref.read(sharedPreferencesProvider);
    if (mode == ThemeMode.system) {
      await prefs.remove(_key);
    } else {
      await prefs.setString(_key, mode.name);
    }
  }
}

/// AdamaGo themes for [language]: Amharic gets the taller Ethiopic body
/// line heights.
({ThemeData light, ThemeData dark}) adamaGoThemes(AppLanguage language) {
  final ethiopic = language == AppLanguage.am;
  return (
    light: AdamaGoTheme.light(ethiopic: ethiopic),
    dark: AdamaGoTheme.dark(ethiopic: ethiopic),
  );
}
