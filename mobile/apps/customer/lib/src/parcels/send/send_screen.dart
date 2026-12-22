import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../payment/payment_screen.dart';
import 'dropoff_step.dart';
import 'item_step.dart';
import 'pickup_step.dart';
import 'review_step.dart';
import 'send_controller.dart';

/// "Send a package": pickup → drop-off → item → review and pay, one step at
/// a time. Back goes one step back; leaving from the first step (with
/// something entered) asks first. Every step stays built, so what was typed
/// survives going back and forth.
class SendScreen extends ConsumerWidget {
  const SendScreen({super.key});

  static const _steps = SendStep.values;

  String _title(CoreLocalizations l, SendStep step) => switch (step) {
    SendStep.pickup => l.parcelStepPickup,
    SendStep.dropoff => l.parcelStepDropoff,
    SendStep.item => l.parcelStepItem,
    SendStep.review => l.parcelStepReview,
  };

  Future<void> _back(BuildContext context, WidgetRef ref) async {
    final send = ref.read(sendControllerProvider.notifier);
    if (send.back()) {
      return;
    }
    final s = ref.read(sendControllerProvider);
    final started =
        s.dropoffPoint != null ||
        s.recipientName.isNotEmpty ||
        s.description.isNotEmpty ||
        s.size != null;
    if (s.locked || !started || await _confirmLeave(context)) {
      if (context.mounted) {
        context.pop();
      }
    }
  }

  Future<bool> _confirmLeave(BuildContext context) async {
    final l = context.l10n;
    final leave = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l.parcelLeaveTitle),
        content: Text(l.parcelLeaveBody),
        actions: [
          AgButton(
            label: l.parcelStay,
            variant: AgButtonVariant.tertiary,
            onPressed: () => Navigator.of(context).pop(false),
          ),
          AgButton(
            label: l.parcelLeave,
            variant: AgButtonVariant.destructive,
            onPressed: () => Navigator.of(context).pop(true),
          ),
        ],
      ),
    );
    return leave ?? false;
  }

  Future<void> _pay(BuildContext context, WidgetRef ref) async {
    final session = await ref.read(sendControllerProvider.notifier).pay();
    if (session != null && context.mounted) {
      context.pushReplacement(paymentPath(session.paymentId), extra: session);
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final step = ref.watch(sendControllerProvider.select((s) => s.step));
    final last = step == SendStep.review;
    final text = Theme.of(context).textTheme;
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) {
          unawaited(_back(context, ref));
        }
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text(l.parcelSendTitle),
          leading: BackButton(onPressed: () => unawaited(_back(context, ref))),
          bottom: PreferredSize(
            preferredSize: const Size.fromHeight(48),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(
                AdamaGoSpace.s16,
                0,
                AdamaGoSpace.s16,
                AdamaGoSpace.s8,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Semantics(
                    liveRegion: true,
                    child: Text(
                      '${l.parcelStepOf(step.index + 1, _steps.length)} · '
                      '${_title(l, step)}',
                      style: text.labelLarge,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  const SizedBox(height: AdamaGoSpace.s8),
                  LinearProgressIndicator(
                    value: (step.index + 1) / _steps.length,
                  ),
                ],
              ),
            ),
          ),
        ),
        body: ConnectivityBanner(
          child: IndexedStack(
            index: step.index,
            children: const [
              PickupStep(),
              DropoffStep(),
              ItemStep(),
              ReviewStep(),
            ],
          ),
        ),
        bottomNavigationBar: SafeArea(
          child: Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            child: last
                ? SendPayButton(onPay: () => unawaited(_pay(context, ref)))
                : AgButton(
                    key: const ValueKey('send-next'),
                    label: l.parcelNext,
                    expand: true,
                    onPressed: () =>
                        ref.read(sendControllerProvider.notifier).next(),
                  ),
          ),
        ),
      ),
    );
  }
}
