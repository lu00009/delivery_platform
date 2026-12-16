import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../alarm/order_alarm.dart';
import '../home/home_screen.dart';
import '../store/store_providers.dart';
import 'order_providers.dart';
import 'order_sheets.dart';
import 'order_widgets.dart';

/// One order: its items with options and notes, totals, and the next move
/// (accept with a prep time or reject with a reason; start preparing; ready
/// for pickup). Opening it silences the new-order alarm.
class OrderScreen extends ConsumerStatefulWidget {
  const OrderScreen({super.key, required this.orderId});

  final String orderId;

  @override
  ConsumerState<OrderScreen> createState() => _OrderScreenState();
}

class _OrderScreenState extends ConsumerState<OrderScreen> {
  bool _busy = false;

  /// Kept for [dispose], where `ref` is no longer usable.
  late final NewOrderAlarm _alarm;

  @override
  void initState() {
    super.initState();
    _alarm = ref.read(newOrderAlarmProvider.notifier);
    unawaited(_alarm.viewing(widget.orderId));
  }

  @override
  void dispose() {
    _alarm.leftView(widget.orderId);
    super.dispose();
  }

  Future<void> _move(Future<MerchantOrderDetail> Function() move) async {
    final l = context.l10n;
    setState(() => _busy = true);
    try {
      await move();
    } on AppFailure catch (f) {
      if (f is! CancelledFailure) {
        rootScaffoldMessengerKey.currentState?.showSnackBar(
          SnackBar(
            content: Text(
              OrderActions.isConflict(f) ? l.storeOrderChanged : f.message(l),
            ),
          ),
        );
      }
    } finally {
      if (mounted) {
        setState(() => _busy = false);
      }
    }
  }

  Future<void> _accept() async {
    final store = ref.read(currentStoreProvider);
    final minutes = await showAcceptSheet(
      context,
      initial: defaultPrepChoice(store?.prepTimeDefaultMin ?? 15),
    );
    if (minutes == null || !mounted) {
      return;
    }
    await _move(
      () => ref
          .read(orderActionsProvider)
          .accept(widget.orderId, prepMinutes: minutes),
    );
  }

  Future<void> _reject() async {
    final choice = await showRejectSheet(context);
    if (choice == null || !mounted) {
      return;
    }
    await _move(
      () => ref
          .read(orderActionsProvider)
          .reject(widget.orderId, reason: choice.reason, note: choice.note),
    );
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(orderDetailProvider(widget.orderId));
    final order = value.value;
    return AlarmScope(child: _scaffold(context, value, order));
  }

  Widget _scaffold(
    BuildContext context,
    AsyncValue<MerchantOrderDetail> value,
    MerchantOrderDetail? order,
  ) {
    return Scaffold(
      appBar: AppBar(
        title: Text(
          order == null ? '' : context.l10n.orderTitle(order.shortCode),
        ),
      ),
      body: ConnectivityBanner(
        child: AsyncValueView<MerchantOrderDetail>(
          value: value,
          onRetry: () => ref.invalidate(orderDetailProvider(widget.orderId)),
          data: (o) => RefreshIndicator(
            onRefresh: () =>
                ref.refresh(orderDetailProvider(widget.orderId).future),
            child: _OrderBody(order: o),
          ),
        ),
      ),
      bottomNavigationBar: order == null
          ? null
          : _ActionBar(
              order: order,
              busy: _busy,
              onAccept: _accept,
              onReject: _reject,
              onPreparing: () => _move(
                () => ref
                    .read(orderActionsProvider)
                    .markPreparing(widget.orderId),
              ),
              onReady: () => _move(
                () => ref.read(orderActionsProvider).markReady(widget.orderId),
              ),
            ),
    );
  }
}

class _OrderBody extends StatelessWidget {
  const _OrderBody({required this.order});

  final MerchantOrderDetail order;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final deadline = order.acceptDeadlineAt;
    final readyBy = order.readyBy;
    final address = order.deliveryAddress;
    final reason = order.cancelReason;
    final secondary = AdamaGoText.body.copyWith(color: c.textSecondary);
    return ListView(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        Row(
          children: [
            AgStatusPill.order(context, order.status),
            const SizedBox(width: AdamaGoSpace.s12),
            Expanded(
              child: Text(
                l.storePlacedAt(addisTimeText(context, order.createdAt)),
                style: secondary,
              ),
            ),
          ],
        ),
        if (order.status == OrderStatus.paymentConfirmed &&
            deadline != null) ...[
          const SizedBox(height: AdamaGoSpace.s12),
          AutoRejectCountdown(deadline: deadline, large: true),
        ],
        if (order.status == OrderStatus.accepted ||
            order.status == OrderStatus.preparing)
          if (readyBy != null) ...[
            const SizedBox(height: AdamaGoSpace.s12),
            Text(
              l.storeReadyBy(addisTimeText(context, readyBy)),
              style: AdamaGoText.title.copyWith(color: c.text),
            ),
          ],
        if (reason != null) ...[
          const SizedBox(height: AdamaGoSpace.s12),
          AgBanner(
            message: l.storeReason(rejectCodeLabel(l, reason)),
            tone: StatusTone.warning,
          ),
        ],
        const SizedBox(height: AdamaGoSpace.s16),
        AgCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(l.orderItems, style: AdamaGoText.heading2),
              const SizedBox(height: AdamaGoSpace.s12),
              OrderItemsList(items: order.items),
            ],
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        AgCard(
          child: Column(
            children: [
              _AmountRow(label: l.storeSubtotal, amount: order.subtotal),
              _AmountRow(label: l.storeCommission, amount: -order.commission),
              Divider(color: c.border),
              _AmountRow(
                label: l.storeYouEarn,
                amount: order.storeEarning,
                bold: true,
              ),
            ],
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s12),
        AgCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                l.storeCustomerPhone(order.customerPhoneMasked),
                style: AdamaGoText.body,
              ),
              if (address != null) ...[
                const SizedBox(height: AdamaGoSpace.s12),
                Text(l.storeDeliverTo, style: AdamaGoText.title),
                const SizedBox(height: AdamaGoSpace.s4),
                Text(address.addressText, style: AdamaGoText.body),
                if (address.landmark case final String landmark)
                  Text(l.storeLandmark(landmark), style: secondary),
                if (address.instructions case final String instructions)
                  Text(instructions, style: secondary),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _AmountRow extends StatelessWidget {
  const _AmountRow({
    required this.label,
    required this.amount,
    this.bold = false,
  });

  final String label;
  final Money amount;
  final bool bold;

  @override
  Widget build(BuildContext context) {
    final style = bold ? AdamaGoText.title : AdamaGoText.body;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s4),
      child: Row(
        children: [
          Expanded(child: Text(label, style: style)),
          MoneyText(amount, style: style),
        ],
      ),
    );
  }
}

/// The next move for the order's status; nothing once it left the kitchen.
class _ActionBar extends StatelessWidget {
  const _ActionBar({
    required this.order,
    required this.busy,
    required this.onAccept,
    required this.onReject,
    required this.onPreparing,
    required this.onReady,
  });

  final MerchantOrderDetail order;
  final bool busy;
  final VoidCallback onAccept;
  final VoidCallback onReject;
  final VoidCallback onPreparing;
  final VoidCallback onReady;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final Widget? actions = switch (order.status) {
      OrderStatus.paymentConfirmed => Row(
        children: [
          Expanded(
            child: AgButton(
              label: l.storeReject,
              icon: AgIcons.xCircle,
              variant: AgButtonVariant.secondary,
              size: AgButtonSize.large,
              onPressed: busy ? null : onReject,
            ),
          ),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            flex: 2,
            child: AgButton(
              label: l.storeAccept,
              icon: AgIcons.check,
              size: AgButtonSize.large,
              loading: busy,
              onPressed: onAccept,
            ),
          ),
        ],
      ),
      OrderStatus.accepted => AgButton(
        label: l.storeMarkPreparing,
        icon: AgIcons.cookingPot,
        size: AgButtonSize.large,
        loading: busy,
        onPressed: onPreparing,
      ),
      OrderStatus.preparing => AgButton(
        label: l.storeMarkReady,
        icon: AgIcons.package,
        size: AgButtonSize.large,
        loading: busy,
        onPressed: onReady,
      ),
      _ => null,
    };
    if (actions == null) {
      return const SizedBox.shrink();
    }
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.all(AdamaGoSpace.s16),
        child: actions,
      ),
    );
  }
}
