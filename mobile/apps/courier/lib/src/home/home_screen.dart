import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/part2_common.dart';
import '../location/location_tracker.dart';
import '../location/permissions.dart';
import '../part2_routes.dart' show earningsPath;
import '../providers.dart';
import '../shift/shift_controller.dart';
import '../widgets/labels.dart';
import 'active_delivery_banner.dart';

/// Home of an approved courier: the Online/Offline toggle (the state the
/// server confirmed, never a guess), why no orders arrive if so, and today's
/// earnings.
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key, required this.profile});

  final CourierProfile profile;

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(onResume: () => unawaited(_refresh()));
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  Future<void> _refresh() async {
    ref.invalidate(todayEarningsProvider);
    await ref.read(shiftProvider.notifier).refresh();
  }

  /// Permissions first (only the steps still missing), then the API.
  Future<void> _goOnline() async {
    final step = await nextPermissionStep(
      ref.read(permissionGatewayProvider),
      ref.read(skippedPermissionsProvider),
    );
    if (!mounted) {
      return;
    }
    if (step != null) {
      final ok = await context.push<bool>('/permissions');
      if (ok != true || !mounted) {
        return;
      }
    }
    await ref.read(shiftProvider.notifier).goOnline();
  }

  Future<void> _fixPermission() async {
    final ok = await context.push<bool>('/permissions');
    if (ok == true) {
      await ref.read(shiftProvider.notifier).resume();
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final profile = widget.profile;
    final shift = ref.watch(shiftProvider);
    final now = ref.watch(clockProvider)();
    final online = profile.isOnline;
    final error = shift.error;
    final forced = shift.forcedOffline;
    final tracker = shift.tracker;
    return Scaffold(
      appBar: AppBar(
        title: Text(profile.fullName),
        actions: [
          IconButton(
            tooltip: l.commonSignOut,
            icon: const Icon(AgIcons.signOut),
            onPressed: online || shift.busy
                ? null
                : () => unawaited(ref.read(sessionProvider.notifier).signOut()),
          ),
        ],
      ),
      body: ConnectivityBanner(
        child: Stack(
          children: [
            RefreshIndicator(
              onRefresh: _refresh,
              child: ListView(
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(AdamaGoSpace.s16),
                children: [
                  const ActiveDeliveryBanner(),
                  if (forced != null && !online)
                    _Gap(
                      AgBanner(
                        message: forcedOfflineMessage(l, forced),
                        tone: StatusTone.error,
                        onDismiss: ref
                            .read(shiftProvider.notifier)
                            .dismissForcedOffline,
                      ),
                    ),
                  if (online && shift.needsLocationPermission)
                    _Gap(
                      AgBanner(
                        message: l.courierNeedsPermission,
                        tone: StatusTone.warning,
                        actionLabel: l.courierAllow,
                        onAction: () => unawaited(_fixPermission()),
                      ),
                    )
                  else if (online && tracker.isStale(now))
                    _Gap(
                      AgBanner(
                        message: staleMessage(l, tracker.problem),
                        tone: StatusTone.warning,
                        actionLabel: switch (tracker.problem) {
                          TrackingProblem.permissionDenied ||
                          TrackingProblem.serviceDisabled => l.courierAllow,
                          _ => null,
                        },
                        onAction: () => unawaited(_fixPermission()),
                      ),
                    ),
                  if (error != null)
                    _Gap(
                      AgBanner(
                        message: error.message(l),
                        tone: StatusTone.error,
                      ),
                    ),
                  _OnlineToggle(
                    online: online,
                    busy: shift.busy,
                    delivering:
                        online && tracker.mode == TrackingMode.delivering,
                    onPressed: () => unawaited(
                      online
                          ? ref.read(shiftProvider.notifier).goOffline()
                          : _goOnline(),
                    ),
                  ),
                  const SizedBox(height: AdamaGoSpace.s24),
                  const _TodayEarningsCard(),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Gap extends StatelessWidget {
  const _Gap(this.child);

  final Widget child;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
    child: child,
  );
}

/// The big round toggle. Shows the server's state; while a request is in
/// flight it shows a spinner, not the state it hopes for.
class _OnlineToggle extends StatelessWidget {
  const _OnlineToggle({
    required this.online,
    required this.busy,
    required this.delivering,
    required this.onPressed,
  });

  final bool online;
  final bool busy;
  final bool delivering;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final color = online ? c.success : c.textSecondary;
    final hint = delivering
        ? l.courierDeliveringHint
        : (online ? l.courierOnlineHint : l.courierOfflineHint);
    return Column(
      children: [
        const SizedBox(height: AdamaGoSpace.s16),
        Semantics(
          button: true,
          toggled: online,
          label: online ? l.courierGoOffline : l.courierGoOnline,
          excludeSemantics: true,
          child: Material(
            color: online ? c.success : c.surface2,
            shape: CircleBorder(side: BorderSide(color: color, width: 4)),
            child: InkWell(
              customBorder: const CircleBorder(),
              onTap: busy ? null : onPressed,
              child: SizedBox.square(
                dimension: 180,
                child: Center(
                  child: busy
                      ? CircularProgressIndicator(
                          color: online ? c.onAction : c.brand,
                        )
                      : Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Icon(
                              AgIcons.power,
                              size: 56,
                              color: online ? c.onAction : c.textSecondary,
                            ),
                            const SizedBox(height: AdamaGoSpace.s8),
                            Text(
                              online ? l.courierOnline : l.courierOffline,
                              style: AdamaGoText.heading2.copyWith(
                                color: online ? c.onAction : c.text,
                              ),
                            ),
                          ],
                        ),
                ),
              ),
            ),
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s16),
        Text(hint, textAlign: TextAlign.center),
        const SizedBox(height: AdamaGoSpace.s16),
        AgButton(
          label: online ? l.courierGoOffline : l.courierGoOnline,
          size: AgButtonSize.large,
          variant: online ? AgButtonVariant.secondary : AgButtonVariant.primary,
          loading: busy,
          onPressed: busy ? null : onPressed,
        ),
      ],
    );
  }
}

class _TodayEarningsCard extends ConsumerWidget {
  const _TodayEarningsCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final earnings = ref.watch(todayEarningsProvider);
    return AgCard(
      child: Row(
        children: [
          Icon(AgIcons.wallet, color: c.brand, size: 32),
          const SizedBox(width: AdamaGoSpace.s16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l.courierTodayEarnings,
                  style: AdamaGoText.caption.copyWith(color: c.textSecondary),
                ),
                const SizedBox(height: AdamaGoSpace.s4),
                switch (earnings) {
                  AsyncData(:final value) => Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      MoneyText(
                        Money(value.totals.netSantim),
                        style: AdamaGoText.heading1,
                      ),
                      Text(l.courierTodayDeliveries(value.totals.orderCount)),
                      if (value.pendingPayoutSantim > 0)
                        Text(
                          l.courierPendingPayout(
                            Money(value.pendingPayoutSantim).format(
                              languageCode: Localizations.localeOf(context)
                                  .languageCode,
                            ),
                          ),
                          style: AdamaGoText.bodySmall.copyWith(
                            color: c.textSecondary,
                          ),
                        ),
                    ],
                  ),
                  AsyncError() => Row(
                    children: [
                      Expanded(child: Text(l.courierEarningsError)),
                      TextButton(
                        onPressed: () => ref.invalidate(todayEarningsProvider),
                        child: Text(l.commonRetry),
                      ),
                    ],
                  ),
                  _ => const Padding(
                    padding: EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
                    child: LinearProgressIndicator(),
                  ),
                },
                Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: TextButton(
                    key: const ValueKey('see-earnings'),
                    onPressed: () => context.push(earningsPath),
                    child: Text(
                      ref.watch(courierStringsProvider).homeSeeEarnings,
                    ),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
