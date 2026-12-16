import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// First step on a new install: English, አማርኛ or Afaan Oromoo, each named in
/// its own language. The screen switches language as the customer taps, and
/// Continue saves the choice (the router then moves on to sign-in).
class LanguageScreen extends ConsumerStatefulWidget {
  const LanguageScreen({super.key});

  @override
  ConsumerState<LanguageScreen> createState() => _LanguageScreenState();
}

class _LanguageScreenState extends ConsumerState<LanguageScreen> {
  AppLanguage? _picked;

  @override
  Widget build(BuildContext context) {
    final AppLanguage language =
        _picked ?? ref.watch(effectiveLanguageProvider);
    // Preview the picked language before it is saved.
    return Localizations.override(
      context: context,
      locale: localeOf(language),
      child: Builder(
        builder: (context) {
          final l = context.l10n;
          final c = AdamaGoColors.of(context);
          final text = Theme.of(context).textTheme;
          return Scaffold(
            body: SafeArea(
              child: ListView(
                padding: const EdgeInsets.all(AdamaGoSpace.s16),
                children: [
                  const SizedBox(height: AdamaGoSpace.s32),
                  Text(l.onboardingLanguageTitle, style: text.headlineMedium),
                  const SizedBox(height: AdamaGoSpace.s8),
                  Text(
                    l.onboardingLanguageBody,
                    style: text.bodyMedium!.copyWith(color: c.textSecondary),
                  ),
                  const SizedBox(height: AdamaGoSpace.s24),
                  RadioGroup<AppLanguage>(
                    groupValue: language,
                    onChanged: (value) => setState(() => _picked = value),
                    child: Column(
                      children: [
                        for (final option in AppLanguage.values)
                          RadioListTile<AppLanguage>(
                            value: option,
                            title: Text(LanguageSwitcher.label(l, option)),
                            contentPadding: EdgeInsets.zero,
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            ),
            bottomNavigationBar: SafeArea(
              child: Padding(
                padding: const EdgeInsets.all(AdamaGoSpace.s16),
                child: AgButton(
                  label: l.commonContinue,
                  expand: true,
                  onPressed: () => unawaited(
                    ref.read(localeControllerProvider.notifier).set(language),
                  ),
                ),
              ),
            ),
          );
        },
      ),
    );
  }
}
