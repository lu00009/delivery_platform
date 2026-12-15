import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';

/// Sent to support as the complaint text of an account deletion request.
/// The API has no deletion endpoint yet, so support handles it by hand.
/// Not shown in the app (support reads it), hence not localised.
const accountDeletionRequestText =
    'Account deletion request: please delete my account and personal data.';

/// Profile: name, phone, language, saved addresses, sign out, and a
/// request to delete the account.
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
    final text = Theme.of(context).textTheme;
    final phone = session.user.phone;
    const gap = SizedBox(height: AdamaGoSpace.s16);
    return Scaffold(
      appBar: AppBar(title: Text(l.profileTitle)),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            _NameField(initial: session.user.fullName ?? ''),
            if (phone != null) ...[
              gap,
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(AgIcons.phone),
                title: Text(l.profilePhone),
                subtitle: Text(
                  phone,
                  style: AdamaGoText.tabular(text.bodyMedium!),
                ),
              ),
            ],
            gap,
            _Heading(l.settingsLanguage),
            const LanguageSwitcher(),
            gap,
            _Heading(l.locationSavedAddresses),
            const _SavedAddresses(),
            gap,
            const Divider(),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(AgIcons.signOut),
              title: Text(l.commonSignOut),
              onTap: () => unawaited(_signOut(context, ref)),
            ),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(
                AgIcons.trash,
                color: AdamaGoColors.of(context).error,
              ),
              title: Text(l.profileDeleteAccount),
              onTap: () => unawaited(_requestDeletion(context, ref)),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _signOut(BuildContext context, WidgetRef ref) async {
    final l = context.l10n;
    final confirmed = await _confirm(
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
    final confirmed = await _confirm(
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

Future<bool> _confirm(
  BuildContext context, {
  required String title,
  required String body,
  required String action,
  bool destructive = false,
}) async {
  final l = context.l10n;
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(body),
      actions: [
        AgButton(
          label: l.commonCancel,
          variant: AgButtonVariant.tertiary,
          onPressed: () => Navigator.of(context).pop(false),
        ),
        AgButton(
          label: action,
          variant: destructive
              ? AgButtonVariant.destructive
              : AgButtonVariant.primary,
          onPressed: () => Navigator.of(context).pop(true),
        ),
      ],
    ),
  );
  return answer ?? false;
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);

  final String text;

  @override
  Widget build(BuildContext context) => Semantics(
    header: true,
    child: Text(text, style: Theme.of(context).textTheme.titleMedium),
  );
}

/// The name, saved with `PATCH /me`.
class _NameField extends ConsumerStatefulWidget {
  const _NameField({required this.initial});

  final String initial;

  @override
  ConsumerState<_NameField> createState() => _NameFieldState();
}

class _NameFieldState extends ConsumerState<_NameField> {
  /// Same limit as the API (`FullName`).
  static const _maxLength = 200;

  late final _name = TextEditingController(text: widget.initial);
  bool _busy = false;
  bool _empty = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final l = context.l10n;
    final name = _name.text.trim();
    if (name.isEmpty) {
      setState(() => _empty = true);
      return;
    }
    FocusScope.of(context).unfocus();
    final messenger = ScaffoldMessenger.of(context);
    setState(() => _busy = true);
    try {
      await ref.read(authApiProvider).setFullName(name);
      await ref.read(sessionProvider.notifier).refreshUser();
      messenger.showSnackBar(SnackBar(content: Text(l.profileNameSaved)));
    } on AppFailure catch (f) {
      messenger.showSnackBar(SnackBar(content: Text(f.message(l))));
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Expanded(
          child: AgTextField(
            controller: _name,
            label: l.profileName,
            enabled: !_busy,
            error: _empty ? l.profileNameRequired : null,
            autofillHints: const [AutofillHints.name],
            textInputAction: TextInputAction.done,
            onSubmitted: (_) => unawaited(_save()),
            onChanged: (_) {
              if (_empty) {
                setState(() => _empty = false);
              }
            },
            maxLength: _maxLength,
          ),
        ),
        const SizedBox(width: AdamaGoSpace.s8),
        AgButton(
          label: l.commonSave,
          variant: AgButtonVariant.secondary,
          loading: _busy,
          onPressed: () => unawaited(_save()),
        ),
      ],
    );
  }
}

/// `GET /me/addresses`, with delete and "add new".
class _SavedAddresses extends ConsumerWidget {
  const _SavedAddresses();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final addresses = ref.watch(savedAddressesProvider);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        AsyncValueView<List<Address>>(
          value: addresses,
          onRetry: () => ref.invalidate(savedAddressesProvider),
          isEmpty: (a) => a.isEmpty,
          empty: Padding(
            padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
            child: Text(l.locationNoSavedAddresses),
          ),
          loading: const Padding(
            padding: EdgeInsets.all(AdamaGoSpace.s16),
            child: AgLoadingState(),
          ),
          data: (list) => Column(
            children: [
              for (final a in list)
                ListTile(
                  key: ValueKey(a.id),
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(_labelIcon(a.label)),
                  title: Text(_labelText(l, a.label)),
                  subtitle: Text(a.addressText),
                  trailing: IconButton(
                    tooltip: l.commonDelete,
                    icon: const Icon(AgIcons.trash),
                    onPressed: () => unawaited(_delete(context, ref, a)),
                  ),
                ),
            ],
          ),
        ),
        Align(
          alignment: AlignmentDirectional.centerStart,
          child: AgButton(
            label: l.addressAddNew,
            icon: AgIcons.plus,
            variant: AgButtonVariant.tertiary,
            onPressed: () async {
              final added = await context.push<Address>(
                '/checkout/address/new',
              );
              if (added != null) {
                ref.invalidate(savedAddressesProvider);
              }
            },
          ),
        ),
      ],
    );
  }

  static IconData _labelIcon(AddressLabel label) => switch (label) {
    AddressLabel.home => AgIcons.house,
    AddressLabel.work => AgIcons.briefcase,
    AddressLabel.other || AddressLabel.unknown => AgIcons.mapPin,
  };

  static String _labelText(CoreLocalizations l, AddressLabel label) =>
      switch (label) {
        AddressLabel.home => l.addressLabelHome,
        AddressLabel.work => l.addressLabelWork,
        AddressLabel.other || AddressLabel.unknown => l.addressLabelOther,
      };

  Future<void> _delete(BuildContext context, WidgetRef ref, Address a) async {
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await _confirm(
      context,
      title: l.profileAddressDeleteTitle,
      body: a.addressText,
      action: l.commonDelete,
      destructive: true,
    );
    if (!confirmed) {
      return;
    }
    try {
      await ref.read(addressApiProvider).delete(a.id);
      ref.invalidate(savedAddressesProvider);
    } on AppFailure catch (f) {
      messenger.showSnackBar(SnackBar(content: Text(f.message(l))));
    }
  }
}
