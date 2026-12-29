import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../issues/issue_sheet.dart';
import 'delivery_controller.dart';
import 'delivery_models.dart';
import 'navigation.dart';
import 'part2_common.dart';

/// `/delivery`: the courier's active delivery, its steps in order and the
/// delivery code. Opens after accepting an offer and when the app restarts
/// mid-delivery.
class DeliveryScreen extends ConsumerWidget {
  const DeliveryScreen({super.key});

  void _home(BuildContext context, WidgetRef ref) {
    ref.read(deliveryControllerProvider.notifier).reset();
    context.go('/');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(deliveryControllerProvider);
    final s = ref.watch(courierStringsProvider);
    final controller = ref.read(deliveryControllerProvider.notifier);
    final current = state.delivery.value;
    final completed = state.completed;

    final Widget body;
    if (completed != null) {
      body = _Delivered(delivery: completed, onDone: () => _home(context, ref));
    } else if (state.ended) {
      body = AgEmptyState(
        icon: AgIcons.info,
        title: s.deliveryEnded,
        actionLabel: s.backToHome,
        onAction: () => _home(context, ref),
      );
    } else {
      body = RefreshIndicator(
        onRefresh: controller.refresh,
        child: AsyncValueView<Delivery?>(
          value: state.delivery,
          onRetry: () => unawaited(controller.refresh()),
          isEmpty: (d) => d == null,
          empty: AgEmptyState(
            icon: AgIcons.package,
            title: s.deliveryNone,
            message: s.deliveryNoneBody,
            actionLabel: s.backToHome,
            onAction: () => _home(context, ref),
          ),
          data: (d) => _DeliveryBody(delivery: d!, state: state),
        ),
      );
    }
    return Scaffold(
      appBar: AppBar(
        title: Text(
          current == null ? s.deliveryNone : s.deliveryTitle(current.shortCode),
        ),
        actions: [
          if (current != null)
            IconButton(
              key: const ValueKey('report-issue'),
              tooltip: s.issueOpen,
              icon: const Icon(AgIcons.warning),
              onPressed: () => showIssueSheet(context, current.orderId),
            ),
        ],
      ),
      body: ConnectivityBanner(child: body),
    );
  }
}

class _DeliveryBody extends ConsumerWidget {
  const _DeliveryBody({required this.delivery, required this.state});

  final Delivery delivery;
  final DeliveryState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final error = state.error;
    final step = delivery.step;
    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        _Destination(delivery: delivery),
        if (delivery.beforePickup) ...[
          const SizedBox(height: AdamaGoSpace.s12),
          _PrepStatus(delivery: delivery),
        ],
        const SizedBox(height: AdamaGoSpace.s16),
        _Steps(delivery: delivery, state: state),
        if (state.notReady && step != DeliveryStep.pickUp) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          AgBanner(message: s.orderNotReady, tone: StatusTone.warning),
        ],
        if (error != null) ...[
          const SizedBox(height: AdamaGoSpace.s8),
          AgBanner(
            key: const ValueKey('step-error'),
            message: error.message(l),
            tone: StatusTone.error,
          ),
        ],
        const SizedBox(height: AdamaGoSpace.s16),
        _Items(delivery: delivery),
        const SizedBox(height: AdamaGoSpace.s8),
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: const Icon(AgIcons.wallet),
          title: Text(s.earningLabel),
          trailing: AmountText(moneyText(ref, delivery.earning)),
        ),
        const SizedBox(height: AdamaGoSpace.s8),
        AgButton(
          label: s.issueOpen,
          variant: AgButtonVariant.tertiary,
          icon: AgIcons.warning,
          onPressed: () => showIssueSheet(context, delivery.orderId),
        ),
      ],
    );
  }
}

/// Where to go now: the merchant until pickup, then the customer.
class _Destination extends ConsumerWidget {
  const _Destination({required this.delivery});

  final Delivery delivery;

  Future<void> _navigate(BuildContext context, WidgetRef ref) async {
    final s = ref.read(courierStringsProvider);
    final messenger = ScaffoldMessenger.of(context);
    final toMerchant = delivery.beforePickup;
    final ok = await ref
        .read(mapLauncherProvider)
        .directionsTo(
          latitude: toMerchant
              ? delivery.merchant.latitude
              : delivery.dropOff.latitude,
          longitude: toMerchant
              ? delivery.merchant.longitude
              : delivery.dropOff.longitude,
          label: toMerchant ? delivery.merchant.name : s.dropOffLabel,
        );
    if (!ok) {
      messenger.showSnackBar(SnackBar(content: Text(s.navigateFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final theme = Theme.of(context).textTheme;
    final toMerchant = delivery.beforePickup;
    final drop = delivery.dropOff;
    final phone = toMerchant ? delivery.merchant.phone : delivery.customerPhone;
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            toMerchant ? s.pickupLabel : s.dropOffLabel,
            style: theme.bodySmall,
          ),
          Text(
            toMerchant ? delivery.merchant.name : drop.addressText,
            style: theme.titleMedium,
          ),
          if (toMerchant) Text(delivery.merchant.addressText),
          if (!toMerchant && drop.landmark != null)
            Text(s.landmarkLine(drop.landmark!)),
          if (!toMerchant && drop.instructions != null)
            Text(s.instructionsLine(drop.instructions!)),
          if (phone != null) Text(s.phoneLine(phone)),
          const SizedBox(height: AdamaGoSpace.s12),
          AgButton(
            key: const ValueKey('navigate'),
            label: s.navigate,
            icon: AgIcons.navigationArrow,
            variant: AgButtonVariant.secondary,
            expand: true,
            onPressed: () => _navigate(context, ref),
          ),
        ],
      ),
    );
  }
}

/// The merchant's progress, from the order status.
class _PrepStatus extends ConsumerWidget {
  const _PrepStatus({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final (message, tone) = switch (delivery.status) {
      _ when delivery.readyForPickup => (s.prepReady, StatusTone.success),
      OrderStatus.preparing => (
        s.prepPreparing(delivery.prepMinutes),
        StatusTone.info,
      ),
      _ => (s.prepAccepted, StatusTone.info),
    };
    return AgBanner(
      key: const ValueKey('prep-status'),
      message: message,
      tone: tone,
    );
  }
}

/// The four step buttons in order. Done steps show a check, the current one
/// is the only enabled button, later ones are shown but disabled.
class _Steps extends ConsumerWidget {
  const _Steps({required this.delivery, required this.state});

  final Delivery delivery;
  final DeliveryState state;

  static int _currentIndex(DeliveryStep step) => switch (step) {
    DeliveryStep.goToMerchant => 0,
    DeliveryStep.waitForOrder || DeliveryStep.pickUp => 1,
    DeliveryStep.goToCustomer => 2,
    DeliveryStep.handOver || DeliveryStep.contactSupport => 3,
    DeliveryStep.finished => 4,
    DeliveryStep.unknown => -1,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final c = AdamaGoColors.of(context);
    final controller = ref.read(deliveryControllerProvider.notifier);
    final step = delivery.step;
    final current = _currentIndex(step);
    final busy = state.inFlight != null;
    final labels = [
      s.stepArrivedAtMerchant,
      s.stepPickedUp,
      s.stepArrivedAtCustomer,
      s.stepEnterCode,
    ];
    final actions = <Future<void> Function()?>[
      controller.arrivedAtMerchant,
      step == DeliveryStep.pickUp ? controller.pickedUp : null,
      controller.arrivedAtCustomer,
      null,
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (var i = 0; i < labels.length; i++) ...[
          if (i < current)
            ListTile(
              key: ValueKey('step-$i-done'),
              contentPadding: EdgeInsets.zero,
              leading: Icon(AgIcons.checkCircle, color: c.success),
              title: Text(labels[i]),
              trailing: Text(s.stepDone),
            )
          else if (i == current && i < 3)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s8),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  AgButton(
                    key: ValueKey('step-$i'),
                    label: labels[i],
                    size: AgButtonSize.large,
                    loading: state.inFlight == StepAction.values[i],
                    onPressed: switch (actions[i]) {
                      final action? when !busy => () => unawaited(action()),
                      _ => null,
                    },
                  ),
                  if (i == 1 && step == DeliveryStep.waitForOrder)
                    Padding(
                      padding: const EdgeInsets.only(top: AdamaGoSpace.s4),
                      child: Text(
                        s.pickupLockedHint,
                        key: const ValueKey('pickup-locked'),
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                ],
              ),
            )
          else if (i == current && i == 3)
            step == DeliveryStep.contactSupport
                ? AgBanner(
                    key: const ValueKey('code-locked'),
                    message: s.codeLocked,
                    tone: StatusTone.error,
                  )
                : _CodeEntry(delivery: delivery, state: state)
          else
            ListTile(
              key: ValueKey('step-$i-later'),
              enabled: false,
              contentPadding: EdgeInsets.zero,
              leading: Icon(AgIcons.clock, color: c.textSecondary),
              title: Text(labels[i]),
            ),
        ],
      ],
    );
  }
}

/// The customer's 4-digit code and the confirm button.
class _CodeEntry extends ConsumerStatefulWidget {
  const _CodeEntry({required this.delivery, required this.state});

  final Delivery delivery;
  final DeliveryState state;

  @override
  ConsumerState<_CodeEntry> createState() => _CodeEntryState();
}

class _CodeEntryState extends ConsumerState<_CodeEntry> {
  final _code = TextEditingController();

  @override
  void dispose() {
    _code.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final code = _code.text;
    if (code.length != 4) {
      return;
    }
    await ref.read(deliveryControllerProvider.notifier).deliver(code);
    if (mounted && ref.read(deliveryControllerProvider).attemptsLeft != null) {
      _code.clear();
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final left = widget.state.attemptsLeft;
    final busy = widget.state.inFlight != null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(s.codeLabel, style: Theme.of(context).textTheme.titleMedium),
        Text(s.codeHint, style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: AdamaGoSpace.s8),
        AgOtpInput(
          key: const ValueKey('delivery-code'),
          controller: _code,
          length: 4,
          autofocus: false,
          enabled: !busy,
          error: left == null ? null : s.codeWrong(left),
          // No submit on the 4th digit: tries are limited, so a typo must
          // not cost one. The courier confirms.
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        ListenableBuilder(
          listenable: _code,
          builder: (context, _) => AgButton(
            key: const ValueKey('step-3'),
            label: s.codeConfirm,
            size: AgButtonSize.large,
            loading: widget.state.inFlight == StepAction.deliver,
            onPressed: busy || _code.text.length != 4 ? null : _submit,
          ),
        ),
      ],
    );
  }
}

class _Items extends ConsumerWidget {
  const _Items({required this.delivery});

  final Delivery delivery;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return ExpansionTile(
      tilePadding: EdgeInsets.zero,
      title: Text(s.itemsTitle),
      children: [
        for (final item in delivery.items)
          ListTile(
            dense: true,
            contentPadding: EdgeInsets.zero,
            title: Text(s.itemLine(item.quantity, item.productName)),
            subtitle: item.options.isEmpty && item.note == null
                ? null
                : Text([...item.options, ?item.note].join(' · ')),
          ),
      ],
    );
  }
}

class _Delivered extends ConsumerWidget {
  const _Delivered({required this.delivery, required this.onDone});

  final Delivery delivery;
  final VoidCallback onDone;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return AgEmptyState(
      key: const ValueKey('delivered'),
      icon: AgIcons.checkCircle,
      title: s.deliveredTitle,
      message: s.deliveredBody(moneyText(ref, delivery.earning)),
      actionLabel: s.backToHome,
      onAction: onDone,
    );
  }
}
