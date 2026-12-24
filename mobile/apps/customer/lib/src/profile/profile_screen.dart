import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../widgets/nav_bar.dart';
import 'confirm_dialog.dart';
import 'theme_settings_screen.dart';

/// Sent to support as the complaint text of an account deletion request.
/// The API has no deletion endpoint yet, so support handles it by hand.
/// Not shown in the app (support reads it), hence not localised.
const accountDeletionRequestText =
    'Account deletion request: please delete my account and personal data.';

/// Profile: who is signed in, then a menu of the account's pages, sign out,
/// and a request to delete the account.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final session = ref.watch(sessionProvider);
    if (session is! SignedIn) {
      // Signing out: the router leaves this screen.
      return const Scaffold(body: AgLoadingState());
    }
    final language = ref.watch(effectiveLanguageProvider);
    final theme = ref.watch(themeModeProvider);
    const gap = SizedBox(height: AdamaGoSpace.s16);
    return Scaffold(
      bottomNavigationBar: const CustomerNavBar(current: CustomerTab.profile),
      appBar: AppBar(
        automaticallyImplyLeading: false,
        title: Text(
          l.profileTitle,
          style: Theme.of(context).textTheme.headlineMedium,
        ),
      ),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            _Header(
              name: session.user.fullName?.trim() ?? '',
              phone: session.user.phone,
            ),
            const SizedBox(height: AdamaGoSpace.s24),
            _Menu(
              children: [
                _MenuRow(
                  icon: AgIcons.user,
                  label: l.profileEdit,
                  onTap: () => unawaited(context.push('/profile/edit')),
                ),
                _MenuRow(
                  icon: AgIcons.receipt,
                  label: l.ordersTitle,
                  onTap: () => unawaited(context.push('/orders')),
                ),
                _MenuRow(
                  icon: AgIcons.addressBook,
                  label: l.locationSavedAddresses,
                  onTap: () => unawaited(context.push('/profile/addresses')),
                ),
                _MenuRow(
                  icon: AgIcons.translate,
                  label: l.settingsLanguage,
                  value: LanguageSwitcher.label(l, language),
                  onTap: () => unawaited(context.push('/profile/language')),
                ),
                _MenuRow(
                  icon: ThemeSettingsScreen.icon(theme),
                  label: l.settingsTheme,
                  value: ThemeSettingsScreen.label(l, theme),
                  onTap: () => unawaited(context.push('/profile/theme')),
                ),
                _MenuRow(
                  icon: AgIcons.chatCircleText,
                  label: l.orderReportProblem,
                  onTap: () => unawaited(context.push('/profile/help')),
                ),
              ],
            ),
            gap,
            _Menu(
              children: [
                _MenuRow(
                  icon: AgIcons.signOut,
                  label: l.commonSignOut,
                  opensPage: false,
                  onTap: () => unawaited(_signOut(context, ref)),
                ),
                _MenuRow(
                  icon: AgIcons.trash,
                  label: l.profileDeleteAccount,
                  destructive: true,
                  opensPage: false,
                  onTap: () => unawaited(_requestDeletion(context, ref)),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _signOut(BuildContext context, WidgetRef ref) async {
    final l = context.l10n;
    final confirmed = await confirmProfileAction(
      context,
      title: l.profileSignOutTitle,
      body: l.profileSignOutBody,
      action: l.commonSignOut,
    );
    if (confirmed) {
      await ref.read(sessionProvider.notifier).signOut();
    }
  }

  Future<void> _requestDeletion(BuildContext context, WidgetRef ref) async {
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await confirmProfileAction(
      context,
      title: l.profileDeleteTitle,
      body: l.profileDeleteBody,
      action: l.profileDeleteConfirm,
      destructive: true,
    );
    if (!confirmed) {
      return;
    }
    try {
      await ref
          .read(complaintApiProvider)
          .create(
            category: ComplaintCategory.other,
            description: accountDeletionRequestText,
          );
      messenger.showSnackBar(SnackBar(content: Text(l.profileDeleteSent)));
    } on AppFailure catch (f) {
      messenger.showSnackBar(SnackBar(content: Text(f.message(l))));
    }
  }
}

/// Initial, greeting, name and phone.
class _Header extends StatelessWidget {
  const _Header({required this.name, required this.phone});

  final String name;
  final String? phone;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final phone = this.phone;
    final secondary = text.bodyMedium!.copyWith(color: c.textSecondary);
    return Column(
      children: [
        ExcludeSemantics(
          child: CircleAvatar(
            radius: 40,
            backgroundColor: c.brandSoft,
            child: name.isEmpty
                ? Icon(AgIcons.user, size: 36, color: c.brand)
                : Text(
                    name.characters.first.toUpperCase(),
                    // The circle does not grow with the text size.
                    textScaler: TextScaler.noScaling,
                    style: text.headlineMedium!.copyWith(color: c.brandPressed),
                  ),
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        if (name.isNotEmpty) ...[
          Text(l.profileGreeting, style: secondary),
          Text(name, style: text.titleLarge, textAlign: TextAlign.center),
        ],
        if (phone != null) Text(phone, style: AdamaGoText.tabular(secondary)),
      ],
    );
  }
}

/// A card of rows with a line between them.
class _Menu extends StatelessWidget {
  const _Menu({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) => AgCard(
    padding: EdgeInsets.zero,
    child: Column(
      children: [
        for (final (i, child) in children.indexed) ...[
          if (i > 0)
            const Divider(
              height: 1,
              indent: AdamaGoSpace.s16,
              endIndent: AdamaGoSpace.s16,
            ),
          child,
        ],
      ],
    ),
  );
}

class _MenuRow extends StatelessWidget {
  const _MenuRow({
    required this.icon,
    required this.label,
    required this.onTap,
    this.value,
    this.destructive = false,
    this.opensPage = true,
  });

  final IconData icon;
  final String label;
  final VoidCallback onTap;

  /// The current setting, under the label.
  final String? value;
  final bool destructive;

  /// Shows the arrow; off for rows that ask for confirmation instead.
  final bool opensPage;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final value = this.value;
    return ListTile(
      leading: Icon(icon, color: destructive ? c.error : c.brand),
      title: Text(label, style: destructive ? TextStyle(color: c.error) : null),
      subtitle: value == null ? null : Text(value),
      trailing: opensPage
          ? Icon(AgIcons.caretRight, size: 20, color: c.textSecondary)
          : null,
      onTap: onTap,
    );
  }
}
