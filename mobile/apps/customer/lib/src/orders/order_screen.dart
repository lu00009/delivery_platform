import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';
import 'order_actions.dart';
import 'order_providers.dart';
import 'order_widgets.dart';
import 'tracking_map.dart';

String complaintPath(String orderId) => '${orderPath(orderId)}/complaint';

/// One order: live tracking while it is active (status, preparation
/// estimate, courier, map and delivery code), then its items, receipt and
/// timeline; cancel while the API allows it, rate after delivery, report a
/// problem at any time. Kept fresh by [orderTrackerProvider].
class OrderScreen extends ConsumerWidget {
  const OrderScreen({super.key, required this.orderId});

  final String orderId;

  /// Reviews are accepted for this long after delivery (API rule).
  static const reviewWindow = Duration(days: 7);

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final order = ref.watch(orderTrackerProvider(orderId));
    final shortCode = order.value?.shortCode;
    return Scaffold(
      appBar: AppBar(
        title: Text(
          shortCode == null
              ? context.l10n.ordersTitle
              : context.l10n.orderTitle(shortCode),
        ),
      ),
      body: ConnectivityBanner(
        child: AsyncValueView<OrderDetail>(
          value: order,
          onRetry: () => ref.invalidate(orderTrackerProvider(orderId)),
          data: (o) => RefreshIndicator(
            onRefresh: () =>
                ref.read(orderTrackerProvider(orderId).notifier).reload(),
            child: _OrderBody(order: o),
          ),
        ),
      ),
    );
  }
}

class _OrderBody extends ConsumerWidget {
  const _OrderBody({required this.order});

  final OrderDetail order;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final active = !order.status.isFinal;
    final live =
        ref.watch(realtimeStatusProvider).value == RealtimeStatus.connected;
    final delivering = OrderTracker.delivering.contains(order.status);
    final courier = order.courier;
    final otp = order.deliveryOtp;
    final cancelReason = order.cancelReason;
    const gap = SizedBox(height: AdamaGoSpace.s12);

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        _StatusHeader(order: order),
        if (active && !live) ...[
          gap,
          AgBanner(tone: StatusTone.neutral, message: l.orderLivePaused),
        ],
        if (cancelReason != null) ...[
          gap,
          AgBanner(
            tone: StatusTone.warning,
            message: l.orderCancelReasonShown(cancelReason),
          ),
        ],
        if (otp != null) ...[gap, DeliveryCodeCard(code: otp)],
        if (delivering) ...[
          gap,
          ClipRRect(
            borderRadius: AdamaGoRadius.cardAll,
            child: SizedBox(
              height: 220,
              child: TrackingMap(
                dropOff: GeoPoint(
                  order.deliveryAddress.latitude,
                  order.deliveryAddress.longitude,
                ),
                courier: courier?.position,
              ),
            ),
          ),
        ],
        if (courier != null) ...[
          gap,
          CourierCard(
            courier: courier,
            onCall: courier.phone == null
                ? null
                : () => unawaited(_call(context, ref, courier.phone!)),
          ),
        ],
        if (order.status == OrderStatus.delivered) ...[
          gap,
          _RatingCard(order: order),
        ],
        gap,
        OrderSection(
          title: l.orderProgress,
          child: OrderTimeline(history: order.history),
        ),
        gap,
        OrderItemsCard(items: order.items),
        gap,
        ReceiptCard(order: order),
        gap,
        OrderSection(
          title: l.checkoutDeliverTo,
          child: Text(
            [
              order.deliveryAddress.addressText,
              order.deliveryAddress.landmark,
            ].whereType<String>().join('\n'),
          ),
        ),
        const SizedBox(height: AdamaGoSpace.s24),
        if (order.canCancel) ...[
          AgButton(
            label: l.orderCancel,
            variant: AgButtonVariant.destructive,
            expand: true,
            onPressed: () => unawaited(_cancel(context, ref)),
          ),
          gap,
        ],
        AgButton(
          label: l.orderReportProblem,
          icon: AgIcons.chatCircleText,
          variant: AgButtonVariant.tertiary,
          expand: true,
          onPressed: () => unawaited(
            context.push(complaintPath(order.id), extra: order.shortCode),
          ),
        ),
      ],
    );
  }

  Future<void> _call(BuildContext context, WidgetRef ref, String phone) async {
    final messenger = ScaffoldMessenger.of(context);
    final failed = context.l10n.orderCallFailed;
    if (!await ref.read(phoneDialerProvider)(phone)) {
      messenger.showSnackBar(SnackBar(content: Text(failed)));
    }
  }

  Future<void> _cancel(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final done = context.l10n.orderCancelled;
    final cancelled = await showCancelOrderDialog(context, order.id);
    if (cancelled == null) {
      return;
    }
    ref.read(orderTrackerProvider(order.id).notifier).replace(cancelled);
    ref.invalidate(orderHistoryProvider);
    messenger.showSnackBar(SnackBar(content: Text(done)));
  }
}

/// The current status, large, with what happens next.
class _StatusHeader extends StatelessWidget {
  const _StatusHeader({required this.order});

  final OrderDetail order;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final (label, icon, tone) = orderStatusStyle(l, order.status);
    final readyAt = order.prepReadyAt;
    final preparing =
        order.status == OrderStatus.accepted ||
        order.status == OrderStatus.preparing;
    final note = [
      if (order.status == OrderStatus.paymentConfirmed) l.orderWaitingForShop,
      if (preparing && readyAt != null)
        l.orderPrepReadyAt(formatAddisTime(context, readyAt)),
      if (!order.status.isFinal &&
          order.dispatchStatus == DispatchStatus.searching)
        l.orderSearchingCourier,
    ].join('\n');
    return AgCard(
      highlighted: !order.status.isFinal,
      child: Row(
        children: [
          Icon(icon, size: 40, color: toneColor(c, tone)),
          const SizedBox(width: AdamaGoSpace.s16),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Semantics(
                  liveRegion: true,
                  child: Text(label, style: text.titleLarge),
                ),
                Text(order.merchantName, style: text.bodyMedium),
                if (note.isNotEmpty) ...[
                  const SizedBox(height: AdamaGoSpace.s4),
                  Text(
                    note,
                    style: text.bodySmall!.copyWith(color: c.textSecondary),
                  ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// "Rate the shop" and "Rate your courier", until rated or 7 days after
/// delivery.
class _RatingCard extends ConsumerWidget {
  const _RatingCard({required this.order});

  final OrderDetail order;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final deliveredAt = order.deliveredAt;
    final now = ref.watch(clockProvider)();
    final open =
        deliveredAt == null ||
        now.difference(deliveredAt) < OrderScreen.reviewWindow;
    final targets = [
      (ReviewTarget.merchant, l.orderRateMerchant(order.merchantName)),
      if (order.courier != null) (ReviewTarget.courier, l.orderRateCourier),
    ];
    if (!open && targets.every((t) => !order.reviewedTargets.contains(t.$1))) {
      return const SizedBox.shrink();
    }
    return AgCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          for (final (target, title) in targets)
            if (order.reviewedTargets.contains(target))
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(AgIconsFill.star, color: c.warning),
                title: Text(title),
                subtitle: Text(l.orderRated),
              )
            else if (open)
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(AgIcons.star),
                title: Text(title),
                trailing: const Icon(AgIcons.caretRight),
                onTap: () => unawaited(_rate(context, ref, target, title)),
              ),
        ],
      ),
    );
  }

  Future<void> _rate(
    BuildContext context,
    WidgetRef ref,
    ReviewTarget target,
    String title,
  ) async {
    final messenger = ScaffoldMessenger.of(context);
    final thanks = context.l10n.orderRateThanks;
    final sent = await showRatingSheet(
      context,
      orderId: order.id,
      target: target,
      title: title,
    );
    if (sent ?? false) {
      unawaited(ref.read(orderTrackerProvider(order.id).notifier).reload());
      messenger.showSnackBar(SnackBar(content: Text(thanks)));
    }
  }
}
