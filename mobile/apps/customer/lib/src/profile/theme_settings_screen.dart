import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Light, dark or the device's setting; applies at once and is saved on the
/// device.
class ThemeSettingsScreen extends ConsumerWidget {
  const ThemeSettingsScreen({super.key});

  static String label(CoreLocalizations l, ThemeMode mode) => switch (mode) {
    ThemeMode.system => l.themeSystem,
    ThemeMode.light => l.themeLight,
    ThemeMode.dark => l.themeDark,
  };

  static IconData icon(ThemeMode mode) => switch (mode) {
    ThemeMode.system => AgIcons.deviceMobile,
    ThemeMode.light => AgIcons.sun,
    ThemeMode.dark => AgIcons.moon,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(title: Text(l.settingsTheme)),
      body: RadioGroup<ThemeMode>(
        groupValue: ref.watch(themeModeProvider),
        onChanged: (mode) {
          if (mode != null) {
            unawaited(ref.read(themeModeProvider.notifier).set(mode));
          }
        },
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            for (final mode in ThemeMode.values)
              RadioListTile<ThemeMode>(
                value: mode,
                title: Text(label(l, mode)),
                secondary: Icon(icon(mode)),
                contentPadding: EdgeInsets.zero,
              ),
          ],
        ),
      ),
    );
  }
}
