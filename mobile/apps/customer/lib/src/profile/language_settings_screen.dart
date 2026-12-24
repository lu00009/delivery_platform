import 'package:core/core.dart';
import 'package:flutter/material.dart';

/// Change the app's language; applies at once.
class LanguageSettingsScreen extends StatelessWidget {
  const LanguageSettingsScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(context.l10n.settingsLanguage)),
    body: ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: const [LanguageSwitcher()],
    ),
  );
}
