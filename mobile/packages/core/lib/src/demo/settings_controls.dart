import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../l10n/gen/core_localizations.dart';
import '../l10n/locale_controller.dart';
import '../l10n/localization.dart';
import '../models/enums.dart';
import '../theme/theme_controller.dart';

/// Language picker: English, አማርኛ, Afaan Oromoo (each in its own language).
/// Saves the choice and sends it to `PATCH /me`.
class LanguageSwitcher extends ConsumerWidget {
  const LanguageSwitcher({super.key});

  static String label(CoreLocalizations l, AppLanguage language) =>
      switch (language) {
        AppLanguage.en => l.languageEnglish,
        AppLanguage.am => l.languageAmharic,
        AppLanguage.om => l.languageOromo,
      };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final current = ref.watch(effectiveLanguageProvider);
    return RadioGroup<AppLanguage>(
      groupValue: current,
      onChanged: (value) =>
          unawaited(ref.read(localeControllerProvider.notifier).set(value)),
      child: Column(
        children: [
          for (final language in AppLanguage.values)
            RadioListTile<AppLanguage>(
              value: language,
              title: Text(label(l, language)),
              contentPadding: EdgeInsets.zero,
            ),
        ],
      ),
    );
  }
}

/// Theme: follow the device (default), light or dark. Saved on the device.
class ThemeModeSwitcher extends ConsumerWidget {
  const ThemeModeSwitcher({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final mode = ref.watch(themeModeProvider);
    return RadioGroup<ThemeMode>(
      groupValue: mode,
      onChanged: (value) {
        if (value != null) {
          unawaited(ref.read(themeModeProvider.notifier).set(value));
        }
      },
      child: Column(
        children: [
          for (final (value, label) in [
            (ThemeMode.system, l.themeSystem),
            (ThemeMode.light, l.themeLight),
            (ThemeMode.dark, l.themeDark),
          ])
            RadioListTile<ThemeMode>(
              value: value,
              title: Text(label),
              contentPadding: EdgeInsets.zero,
            ),
        ],
      ),
    );
  }
}
