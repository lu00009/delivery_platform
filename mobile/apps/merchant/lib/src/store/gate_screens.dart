import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import 'store_providers.dart';

/// A full-screen message with the web portal link and sign out: the states
/// in which the order screens cannot open yet.
class _GateLayout extends ConsumerWidget {
  const _GateLayout({
    required this.icon,
    required this.title,
    required this.body,
    this.extra,
    this.showPortal = true,
    this.onCheckAgain,
  });

  final IconData icon;
  final String title;
  final String body;
  final String? extra;
  final bool showPortal;
  final VoidCallback? onCheckAgain;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final hasPortal = ref.watch(appConfigProvider).webPortalUrl.isNotEmpty;
    final note = extra;
    final check = onCheckAgain;
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AdamaGoSpace.s24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Icon(icon, size: 64, color: c.brand),
                  const SizedBox(height: AdamaGoSpace.s16),
                  Text(
                    title,
                    style: AdamaGoText.heading1,
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  Text(
                    body,
                    style: AdamaGoText.body.copyWith(color: c.textSecondary),
                    textAlign: TextAlign.center,
                  ),
                  if (note != null) ...[
                    const SizedBox(height: AdamaGoSpace.s16),
                    AgBanner(message: note, tone: StatusTone.warning),
                  ],
                  const SizedBox(height: AdamaGoSpace.s24),
                  if (showPortal && hasPortal)
                    AgButton(
                      label: l.storeOpenPortal,
                      expand: true,
                      onPressed: () => openWebPortal(context, ref),
                    ),
                  if (check != null) ...[
                    const SizedBox(height: AdamaGoSpace.s12),
                    AgButton(
                      label: l.storeCheckAgain,
                      icon: AgIcons.arrowClockwise,
                      variant: AgButtonVariant.secondary,
                      expand: true,
                      onPressed: check,
                    ),
                  ],
                  const SizedBox(height: AdamaGoSpace.s12),
                  AgButton(
                    label: l.commonSignOut,
                    icon: AgIcons.signOut,
                    variant: AgButtonVariant.tertiary,
                    expand: true,
                    onPressed: () =>
                        unawaited(ref.read(sessionProvider.notifier).signOut()),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Signed in with a customer or courier account.
class NotAStoreAccountScreen extends StatelessWidget {
  const NotAStoreAccountScreen({super.key});

  @override
  Widget build(BuildContext context) => _GateLayout(
    icon: AgIcons.storefront,
    title: context.l10n.storeNotMerchantTitle,
    body: context.l10n.storeNotMerchantBody,
    showPortal: false,
  );
}

/// A store owner without a store: registration is in the web portal.
class NoStoreScreen extends ConsumerWidget {
  const NoStoreScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => _GateLayout(
    icon: AgIcons.storefront,
    title: context.l10n.storeNoStoreTitle,
    body: context.l10n.storeNoStoreBody,
    onCheckAgain: () => ref.invalidate(storeGateProvider),
  );
}

/// The owner's store is a draft, in review, rejected or suspended.
class StoreStatusScreen extends ConsumerWidget {
  const StoreStatusScreen({super.key, required this.store});

  final MerchantMe store;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final reason = store.rejectionReason;
    return _GateLayout(
      icon: store.status == MerchantStatus.submitted
          ? AgIcons.hourglass
          : AgIcons.warningCircle,
      title: l.storeStatusTitle,
      body: switch (store.status) {
        MerchantStatus.draft => l.storeStatusDraft,
        MerchantStatus.submitted => l.storeStatusSubmitted,
        MerchantStatus.rejected => l.storeStatusRejected,
        MerchantStatus.suspended => l.storeStatusSuspended,
        _ => l.storeStatusOther,
      },
      extra: store.status == MerchantStatus.rejected && reason != null
          ? l.storeReason(reason)
          : null,
      showPortal: store.status != MerchantStatus.suspended,
      onCheckAgain: () => ref.invalidate(storeGateProvider),
    );
  }
}

/// Someone who works for several stores picks the one for this device.
class ChooseStoreScreen extends ConsumerWidget {
  const ChooseStoreScreen({super.key, required this.stores});

  final List<MerchantMe> stores;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l.storeChooseTitle)),
      body: ListView(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        children: [
          Text(
            l.storeChooseBody,
            style: AdamaGoText.body.copyWith(color: c.textSecondary),
          ),
          const SizedBox(height: AdamaGoSpace.s16),
          for (final s in stores) ...[
            AgCard(
              onTap: () =>
                  unawaited(ref.read(storeGateProvider.notifier).choose(s.id)),
              child: Row(
                children: [
                  Icon(AgIcons.storefront, color: c.brand),
                  const SizedBox(width: AdamaGoSpace.s12),
                  Expanded(child: Text(s.name, style: AdamaGoText.title)),
                  Icon(AgIcons.caretRight, color: c.textSecondary),
                ],
              ),
            ),
            const SizedBox(height: AdamaGoSpace.s12),
          ],
        ],
      ),
    );
  }
}
