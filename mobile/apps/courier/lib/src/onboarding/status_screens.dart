import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';

/// Signed in with a phone that belongs to a customer or merchant account:
/// the server keeps the role of an existing user.
class WrongAccountScreen extends ConsumerWidget {
  const WrongAccountScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    return Scaffold(
      body: SafeArea(
        child: AgEmptyState(
          icon: AgIcons.warningCircle,
          title: l.courierWrongAccountTitle,
          message: l.courierWrongAccountBody,
          actionLabel: l.commonSignOut,
          onAction: () =>
              unawaited(ref.read(sessionProvider.notifier).signOut()),
        ),
      ),
    );
  }
}

/// Submitted, waiting for an admin.
class PendingApprovalScreen extends ConsumerWidget {
  const PendingApprovalScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    return _StatusScaffold(
      child: AgEmptyState(
        icon: AgIcons.hourglass,
        title: l.courierPendingTitle,
        message: l.courierPendingBody,
        actionLabel: l.courierCheckAgain,
        onAction: () =>
            unawaited(ref.read(courierProfileProvider.notifier).refresh()),
      ),
    );
  }
}

/// Rejected, with the admin's reason; the courier can fix and resubmit.
class RejectedScreen extends StatelessWidget {
  const RejectedScreen({super.key, required this.reason});

  final String? reason;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final r = reason?.trim();
    return _StatusScaffold(
      child: AgEmptyState(
        icon: AgIcons.xCircle,
        title: l.courierRejectedTitle,
        message: r == null || r.isEmpty
            ? l.courierRejectedNoReason
            : l.courierRejectedReason(r),
        actionLabel: l.courierRejectedAction,
        onAction: () => unawaited(context.push<void>('/application')),
      ),
    );
  }
}

/// Suspended by an admin: cannot go online.
class SuspendedScreen extends ConsumerWidget {
  const SuspendedScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    return _StatusScaffold(
      child: AgEmptyState(
        icon: AgIcons.warningCircle,
        title: l.courierSuspendedTitle,
        message: l.courierSuspendedBody,
        actionLabel: l.courierCheckAgain,
        onAction: () =>
            unawaited(ref.read(courierProfileProvider.notifier).refresh()),
      ),
    );
  }
}

/// Pull to refresh and a sign-out action around a status message.
class _StatusScaffold extends ConsumerWidget {
  const _StatusScaffold({required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        actions: [
          IconButton(
            tooltip: l.commonSignOut,
            icon: const Icon(AgIcons.signOut),
            onPressed: () =>
                unawaited(ref.read(sessionProvider.notifier).signOut()),
          ),
        ],
      ),
      body: ConnectivityBanner(
        child: RefreshIndicator(
          onRefresh: ref.read(courierProfileProvider.notifier).refresh,
          child: LayoutBuilder(
            builder: (context, box) => SingleChildScrollView(
              physics: const AlwaysScrollableScrollPhysics(),
              child: ConstrainedBox(
                constraints: BoxConstraints(minHeight: box.maxHeight),
                child: Center(child: child),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
