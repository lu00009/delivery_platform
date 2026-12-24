import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';
import 'confirm_dialog.dart';

/// The address book: saved addresses, with delete and "add new".
class SavedAddressesScreen extends StatelessWidget {
  const SavedAddressesScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(context.l10n.locationSavedAddresses)),
    body: ConnectivityBanner(
      child: ListView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        children: const [_SavedAddresses()],
      ),
    ),
  );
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
                  title: Text(addressLabel(l, a.label)),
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

  Future<void> _delete(BuildContext context, WidgetRef ref, Address a) async {
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final confirmed = await confirmProfileAction(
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
