import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../connectivity/connectivity.dart';
import '../l10n/localization.dart';
import '../theme/adamago_tokens.dart';
import 'chips_and_pills.dart';
import 'icons.dart';

/// Banner: offline, closed merchant, outside zone, refund in progress…
/// Info / warning / error / success, with an icon, optional action and an
/// optional dismiss button.
class AgBanner extends StatelessWidget {
  const AgBanner({
    super.key,
    required this.message,
    this.tone = StatusTone.info,
    this.actionLabel,
    this.onAction,
    this.onDismiss,
  });

  final String message;
  final StatusTone tone;
  final String? actionLabel;
  final VoidCallback? onAction;
  final VoidCallback? onDismiss;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final color = toneColor(c, tone);
    final icon = switch (tone) {
      StatusTone.success => AgIcons.checkCircle,
      StatusTone.warning => AgIcons.warning,
      StatusTone.error => AgIcons.warningCircle,
      StatusTone.info || StatusTone.neutral => AgIcons.info,
    };
    final label = actionLabel;
    final dismiss = onDismiss;
    return Semantics(
      container: true,
      liveRegion: true,
      child: Container(
        decoration: BoxDecoration(
          color: c.surface,
          borderRadius: AdamaGoRadius.cardAll,
          border: Border(left: BorderSide(color: color, width: 4)),
          boxShadow: Theme.of(context).brightness == Brightness.light
              ? AdamaGoShadow.float
              : null,
        ),
        padding: const EdgeInsets.fromLTRB(
          AdamaGoSpace.s12,
          AdamaGoSpace.s12,
          AdamaGoSpace.s4,
          AdamaGoSpace.s12,
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: color, size: 20),
            const SizedBox(width: AdamaGoSpace.s8),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    message,
                    style: Theme.of(context).textTheme.bodySmall!
                        .copyWith(color: c.text),
                  ),
                  if (label != null)
                    TextButton(
                      onPressed: onAction,
                      style: TextButton.styleFrom(
                        padding: EdgeInsets.zero,
                        minimumSize: const Size(48, 40),
                        alignment: Alignment.centerLeft,
                      ),
                      child: Text(label),
                    ),
                ],
              ),
            ),
            if (dismiss != null)
              IconButton(
                onPressed: dismiss,
                tooltip: context.l10n.commonDismiss,
                icon: Icon(AgIcons.x, color: c.textSecondary),
              ),
          ],
        ),
      ),
    );
  }
}

/// Shows an offline banner above [child] while the device has no network,
/// so the last loaded data stays visible underneath.
class ConnectivityBanner extends ConsumerWidget {
  const ConnectivityBanner({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final online = ref.watch(isOnlineProvider);
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Column(
      children: [
        AnimatedSize(
          duration: reduceMotion
              ? Duration.zero
              : const Duration(milliseconds: 200),
          child: online
              ? const SizedBox(width: double.infinity)
              : SafeArea(
                  bottom: false,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(
                      AdamaGoSpace.s16,
                      AdamaGoSpace.s8,
                      AdamaGoSpace.s16,
                      0,
                    ),
                    child: AgBanner(
                      message: context.l10n.stateOfflineBanner,
                      tone: StatusTone.warning,
                    ),
                  ),
                ),
        ),
        Expanded(child: child),
      ],
    );
  }
}
