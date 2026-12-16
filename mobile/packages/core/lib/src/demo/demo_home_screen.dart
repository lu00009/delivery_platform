import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../auth/phone.dart';
import '../auth/session.dart';
import '../l10n/localization.dart';
import '../providers.dart';
import '../theme/adamago_tokens.dart';
import '../ui/banners.dart';
import '../ui/buttons.dart';
import '../ui/icons.dart';
import 'settings_controls.dart';

/// Placeholder home of the customer, courier and merchant apps until their
/// real screens exist: who is signed in, language and theme, the component
/// gallery, sign out.
class DemoHomeScreen extends ConsumerWidget {
  const DemoHomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final config = ref.watch(appConfigProvider);
    final session = ref.watch(sessionProvider);
    final user = session is SignedIn ? session.user : null;
    final phone = user?.phone;
    return Scaffold(
      appBar: AppBar(title: Text(config.appName)),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            if (user != null)
              Text(
                phone != null ? EthiopianPhone.format(phone) : user.role.name,
                style: AdamaGoText.tabular(text.titleLarge!),
              ),
            Text(
              config.flavor.name,
              style: text.bodySmall!.copyWith(color: c.textSecondary),
            ),
            const SizedBox(height: AdamaGoSpace.s24),
            Text(l.settingsLanguage, style: text.titleMedium),
            const SizedBox(height: AdamaGoSpace.s8),
            const LanguageSwitcher(),
            const SizedBox(height: AdamaGoSpace.s24),
            Text(l.settingsTheme, style: text.titleMedium),
            const SizedBox(height: AdamaGoSpace.s8),
            const ThemeModeSwitcher(),
            const SizedBox(height: AdamaGoSpace.s32),
            AgButton(
              label: l.demoComponentGallery,
              icon: AgIcons.squaresFour,
              onPressed: () => context.push('/gallery'),
              variant: AgButtonVariant.secondary,
              expand: true,
            ),
            const SizedBox(height: AdamaGoSpace.s12),
            AgButton(
              label: l.commonSignOut,
              icon: AgIcons.signOut,
              onPressed: () => ref.read(sessionProvider.notifier).signOut(),
              variant: AgButtonVariant.tertiary,
              expand: true,
            ),
          ],
        ),
      ),
    );
  }
}
