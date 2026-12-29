import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../orders/order_widgets.dart';
import 'order_alarm.dart';

/// Covers the app while new orders ring: how many, their codes with the
/// time left, and one big button that silences the alarm and shows them.
class AlarmOverlay extends ConsumerWidget {
  const AlarmOverlay({super.key, required this.onView});

  /// After the alarm is silenced: the orders that were ringing.
  final void Function(List<MerchantOrderSummary> orders) onView;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final ringing = ref.watch(newOrderAlarmProvider).ringing;
    final reduceMotion = MediaQuery.maybeDisableAnimationsOf(context) ?? false;
    return Material(
      color: c.accent,
      child: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(AdamaGoSpace.s24),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 520),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  _Bell(color: c.onAccent, animate: !reduceMotion),
                  const SizedBox(height: AdamaGoSpace.s16),
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      l.storeAlarmTitle(ringing.length),
                      textAlign: TextAlign.center,
                      style: AdamaGoText.display.copyWith(color: c.onAccent),
                    ),
                  ),
                  const SizedBox(height: AdamaGoSpace.s24),
                  for (final o in ringing.take(3)) ...[
                    Container(
                      padding: const EdgeInsets.all(AdamaGoSpace.s12),
                      decoration: BoxDecoration(
                        color: c.surface,
                        borderRadius: AdamaGoRadius.cardAll,
                      ),
                      // A Wrap: with large text the time goes under the code.
                      child: Wrap(
                        alignment: WrapAlignment.spaceBetween,
                        spacing: AdamaGoSpace.s12,
                        children: [
                          Text(
                            l.orderTitle(o.shortCode),
                            style: AdamaGoText.title.copyWith(color: c.text),
                          ),
                          if (o.acceptDeadlineAt case final DateTime d)
                            AutoRejectCountdown(deadline: d),
                        ],
                      ),
                    ),
                    const SizedBox(height: AdamaGoSpace.s8),
                  ],
                  const SizedBox(height: AdamaGoSpace.s16),
                  FilledButton.icon(
                    style: FilledButton.styleFrom(
                      backgroundColor: c.surface,
                      foregroundColor: c.text,
                      minimumSize: Size.fromHeight(AgButtonSize.large.height),
                      textStyle: AdamaGoText.heading2,
                    ),
                    icon: const Icon(AgIcons.bell),
                    label: Text(l.storeAlarmAcknowledge),
                    onPressed: () async {
                      final orders = List.of(ringing);
                      await ref
                          .read(newOrderAlarmProvider.notifier)
                          .acknowledge();
                      onView(orders);
                    },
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

class _Bell extends StatefulWidget {
  const _Bell({required this.color, required this.animate});

  final Color color;
  final bool animate;

  @override
  State<_Bell> createState() => _BellState();
}

class _BellState extends State<_Bell> with SingleTickerProviderStateMixin {
  late final AnimationController _shake = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 700),
  );

  @override
  void initState() {
    super.initState();
    if (widget.animate) {
      unawaited(_shake.repeat(reverse: true));
    }
  }

  @override
  void dispose() {
    _shake.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ScaleTransition(
    scale: Tween<double>(
      begin: 1,
      end: 1.15,
    ).animate(CurvedAnimation(parent: _shake, curve: Curves.easeInOut)),
    child: Icon(AgIcons.bell, size: 96, color: widget.color),
  );
}
