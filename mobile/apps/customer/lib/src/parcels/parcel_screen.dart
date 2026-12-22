import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:uuid/uuid.dart';

import '../orders/order_widgets.dart';
import '../orders/tracking_map.dart';
import '../payment/payment_screen.dart';
import '../payment/pending_payment.dart';
import '../providers.dart';
import 'device_services.dart';
import 'parcel_providers.dart';
import 'parcel_widgets.dart';
import 'send/review_step.dart' show CancellationPolicy;

/// One package: live tracking while active (status, what to do next, the
/// pickup or return code, the wait timer, map and courier), then the
/// receipt, photos, addresses and timeline. Share the tracking link while
/// active; cancel while the API allows it, after seeing the fee. Kept fresh
/// by [parcelTrackerProvider].
class ParcelScreen extends ConsumerWidget {
  const ParcelScreen({super.key, required this.parcelId});

  final String parcelId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final parcel = ref.watch(parcelTrackerProvider(parcelId));
    final code = parcel.value?.shortCode;
    final l = context.l10n;
    return Scaffold(
      appBar: AppBar(
        title: Text(code == null ? l.parcelDetails : l.parcelTitle(code)),
      ),
      body: ConnectivityBanner(
        child: AsyncValueView<ParcelDetail>(
          value: parcel,
          onRetry: () => ref.invalidate(parcelTrackerProvider(parcelId)),
          data: (p) => RefreshIndicator(
            onRefresh: () =>
                ref.read(parcelTrackerProvider(parcelId).notifier).reload(),
            child: _ParcelBody(parcel: p),
          ),
        ),
      ),
    );
  }
}

class _ParcelBody extends ConsumerStatefulWidget {
  const _ParcelBody({required this.parcel});

  final ParcelDetail parcel;

  @override
  ConsumerState<_ParcelBody> createState() => _ParcelBodyState();
}

class _ParcelBodyState extends ConsumerState<_ParcelBody> {
  /// Searching longer than this shows "no courier yet".
  static const noCourierAfter = Duration(minutes: 10);

  bool _paying = false;
  AppFailure? _payFailure;

  /// One key per "Pay now" attempt, reused when it is retried.
  String? _payKey;

  ParcelDetail get parcel => widget.parcel;

  Future<void> _payNow() async {
    if (_paying) {
      return;
    }
    setState(() {
      _paying = true;
      _payFailure = null;
    });
    try {
      final session = await ref
          .read(paymentApiProvider)
          .initiateParcel(
            parcelId: parcel.id,
            idempotencyKey: _payKey ??= const Uuid().v4(),
          );
      await ref
          .read(pendingPaymentProvider.notifier)
          .save(session, ref.read(clockProvider)());
      _payKey = null;
      if (mounted) {
        unawaited(context.push(paymentPath(session.paymentId), extra: session));
      }
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _payFailure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _paying = false);
      }
    }
  }

  Future<void> _share() async {
    final url = parcel.trackingUrl;
    if (url == null) {
      return;
    }
    final l = context.l10n;
    final messenger = ScaffoldMessenger.of(context);
    final ok = await ref
        .read(sharerProvider)
        .share(l.parcelShareText(parcel.shortCode, url));
    if (!ok) {
      messenger.showSnackBar(SnackBar(content: Text(l.parcelShareFailed)));
    }
  }

  Future<void> _cancel() async {
    final messenger = ScaffoldMessenger.of(context);
    final done = context.l10n.parcelCancelled;
    final cancelled = await showCancelParcelDialog(
      context,
      parcel: parcel,
      config: ref.read(parcelConfigProvider).value,
    );
    if (cancelled == null) {
      return;
    }
    ref.read(parcelTrackerProvider(parcel.id).notifier).replace(cancelled);
    ref.invalidate(parcelHistoryProvider);
    messenger.showSnackBar(SnackBar(content: Text(done)));
  }

  Future<void> _call(String phone) async {
    final messenger = ScaffoldMessenger.of(context);
    final failed = context.l10n.orderCallFailed;
    if (!await ref.read(phoneDialerProvider)(phone)) {
      messenger.showSnackBar(SnackBar(content: Text(failed)));
    }
  }

  /// When the parcel started searching, from its history.
  DateTime? get _searchingSince {
    for (final c in parcel.history.reversed) {
      if (c.toStatus == ParcelStatus.searchingCourier) {
        return c.createdAt;
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final config = ref.watch(parcelConfigProvider).value;
    final now = ref.watch(clockProvider)();
    final status = parcel.status;
    final courier = parcel.courier;
    final waitingSince = parcel.waitingSince;
    final pickupCode = parcel.pickupCode;
    final returnCode = parcel.returnCode;
    final testDeliveryCode = parcel.testDeliveryCode;
    final searchingSince = _searchingSince;
    final payFailure = _payFailure;
    const gap = SizedBox(height: AdamaGoSpace.s12);

    final banner = _stateBanner(context, now, searchingSince);
    // Before pickup and while coming back the courier heads to the pickup
    // point; otherwise to the drop-off.
    final target = status.isBeforePickup || status == ParcelStatus.returning
        ? parcel.pickup.point
        : parcel.dropoff.point;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      children: [
        _StatusHeader(parcel: parcel),
        if (banner != null) ...[gap, banner],
        if (status == ParcelStatus.pendingPayment) ...[
          gap,
          if (payFailure != null) ...[
            AgBanner(tone: StatusTone.error, message: payFailure.message(l)),
            gap,
          ],
          AgButton(
            key: const ValueKey('parcel-pay-now'),
            label: l.parcelPayNow,
            icon: AgIcons.creditCard,
            size: AgButtonSize.pay,
            expand: true,
            loading: _paying,
            onPressed: () => unawaited(_payNow()),
          ),
        ],
        if (pickupCode != null && status.isBeforePickup) ...[
          gap,
          DeliveryCodeCard(
            code: pickupCode,
            codeKey: const ValueKey('pickup-code'),
            title: l.parcelPickupCodeTitle,
            body: l.parcelPickupCodeBody,
            semantics: l.parcelPickupCodeSemantics,
          ),
        ],
        if (returnCode != null && status == ParcelStatus.returning) ...[
          gap,
          DeliveryCodeCard(
            code: returnCode,
            codeKey: const ValueKey('return-code'),
            title: l.parcelReturnCodeTitle,
            body: l.parcelReturnCodeBody,
            semantics: l.parcelReturnCodeSemantics,
          ),
        ],
        if (testDeliveryCode != null) ...[
          gap,
          DeliveryCodeCard(
            code: testDeliveryCode,
            codeKey: const ValueKey('test-delivery-code'),
            title: l.parcelTestDeliveryCodeTitle,
            body: l.parcelTestDeliveryCodeBody,
            semantics: l.parcelTestDeliveryCodeSemantics,
          ),
        ],
        if (waitingSince != null &&
            (status == ParcelStatus.courierAtPickup ||
                status == ParcelStatus.atDropoff)) ...[
          gap,
          WaitTimer(
            since: waitingSince,
            atDropoff: status == ParcelStatus.atDropoff,
            freeMinutes: config?.freeWaitMin,
          ),
        ],
        if (status.hasCourier) ...[
          gap,
          ClipRRect(
            borderRadius: AdamaGoRadius.cardAll,
            child: SizedBox(
              height: 220,
              child: TrackingMap(dropOff: target, courier: courier?.position),
            ),
          ),
        ],
        if (courier != null && status.hasCourier) ...[
          gap,
          CourierCard(
            courier: courier,
            onCall: courier.phone == null
                ? null
                : () => unawaited(_call(courier.phone!)),
          ),
        ],
        if (parcel.trackingUrl != null && !status.isFinal) ...[
          gap,
          AgButton(
            key: const ValueKey('share-tracking'),
            label: l.parcelShareTracking,
            icon: AgIcons.share,
            variant: AgButtonVariant.secondary,
            expand: true,
            onPressed: () => unawaited(_share()),
          ),
        ],
        gap,
        OrderSection(
          title: l.orderProgress,
          child: ParcelTimeline(history: parcel.history),
        ),
        gap,
        _Receipt(parcel: parcel),
        gap,
        _Details(parcel: parcel),
        if (parcel.photoUrls.isNotEmpty) ...[
          gap,
          OrderSection(
            title: l.parcelYourPhotos,
            child: ParcelPhotos(urls: parcel.photoUrls),
          ),
        ],
        if (parcel.pickupPhotoUrl case final url?) ...[
          gap,
          OrderSection(
            title: l.parcelPickupPhoto,
            child: ParcelPhotos(urls: [url]),
          ),
        ],
        if (status.isBeforePickup) ...[
          gap,
          OrderSection(
            title: l.parcelCancelPolicyTitle,
            child: CancellationPolicy(fee: config?.cancellationFee),
          ),
        ],
        const SizedBox(height: AdamaGoSpace.s24),
        if (parcel.canCancel) ...[
          AgButton(
            key: const ValueKey('parcel-cancel'),
            label: l.parcelCancel,
            variant: AgButtonVariant.destructive,
            expand: true,
            onPressed: () => unawaited(_cancel()),
          ),
          gap,
        ],
      ],
    );
  }

  /// The state's explanation: no courier yet, refused (reason and refund),
  /// returning, returned, failed, cancelled, unpaid.
  Widget? _stateBanner(
    BuildContext context,
    DateTime now,
    DateTime? searchingSince,
  ) {
    final l = context.l10n;
    final refund = parcel.refund;
    final fee = parcel.cancellationFeeSantim;
    String withRefund(String text) => [
      text,
      if (fee != null && fee > 0)
        l.parcelFeeKept(formatMoney(context, Money(fee))),
      if (refund != null && !refund.isZero)
        l.parcelRefundAmount(formatMoney(context, refund)),
    ].join('\n');
    return switch (parcel.status) {
      ParcelStatus.pendingPayment => AgBanner(
        tone: StatusTone.warning,
        message: l.parcelUnpaid,
      ),
      ParcelStatus.searchingCourier =>
        searchingSince != null &&
                now.difference(searchingSince) >= noCourierAfter
            ? AgBanner(
                key: const ValueKey('no-courier-yet'),
                tone: StatusTone.warning,
                message: l.parcelNoCourierYet,
              )
            : AgBanner(tone: StatusTone.info, message: l.parcelSearching),
      ParcelStatus.refusedAtPickup => AgBanner(
        key: const ValueKey('refused-banner'),
        tone: StatusTone.error,
        message: withRefund(
          l.parcelRefusedBody(
            refusalReasonLabel(
              l,
              parcel.refusalReason ?? RefusalReason.unknown,
            ),
          ),
        ),
      ),
      ParcelStatus.returning => AgBanner(
        tone: StatusTone.warning,
        message: l.parcelReturningBody,
      ),
      ParcelStatus.returned => AgBanner(
        tone: StatusTone.neutral,
        message: l.parcelReturnedBody,
      ),
      ParcelStatus.failed => AgBanner(
        key: const ValueKey('failed-banner'),
        tone: StatusTone.error,
        message: withRefund(l.parcelFailedBody),
      ),
      ParcelStatus.cancelled => AgBanner(
        tone: StatusTone.neutral,
        message: withRefund(
          [l.parcelCancelledBody, ?parcel.cancelReason].join('\n'),
        ),
      ),
      ParcelStatus.delivered => AgBanner(
        tone: StatusTone.success,
        message: l.parcelDeliveredBody(
          parcel.dropoff.recipientName ?? parcel.dropoff.contactName,
        ),
      ),
      _ => null,
    };
  }
}

class _StatusHeader extends StatelessWidget {
  const _StatusHeader({required this.parcel});

  final ParcelDetail parcel;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final (label, icon, tone) = parcelStatusStyle(l, parcel.status);
    return AgCard(
      highlighted: !parcel.status.isFinal,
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
                Text(
                  l.parcelTo(
                    parcel.dropoff.recipientName ?? parcel.dropoff.contactName,
                  ),
                  style: text.bodyMedium,
                ),
                // Under the text, not beside it, so large text has room.
                const SizedBox(height: AdamaGoSpace.s8),
                AgStatusPill(
                  label: l.parcelPackageLabel,
                  icon: parcelSizeIcon(parcel.size),
                  tone: StatusTone.info,
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Amounts and times, for the sender's records.
class _Receipt extends StatelessWidget {
  const _Receipt({required this.parcel});

  final ParcelDetail parcel;

  DateTime? _at(ParcelStatus status) {
    for (final c in parcel.history) {
      if (c.toStatus == status) {
        return c.createdAt;
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final km = (parcel.distanceM / 1000).toStringAsFixed(1);
    final paidAt = _at(ParcelStatus.searchingCourier);
    final pickedUpAt = parcel.pickedUpAt;
    final fee = parcel.cancellationFeeSantim;
    final refund = parcel.status.isFinal ? parcel.refund : null;
    return OrderSection(
      title: l.orderReceipt,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          AmountRow(
            label: l.parcelBaseFee(parcelSizeLabel(l, parcel.size)),
            amount: parcel.baseFee,
          ),
          AmountRow(label: l.parcelDistanceFee(km), amount: parcel.distanceFee),
          const Divider(),
          AmountRow(label: l.parcelTotal, amount: parcel.total, strong: true),
          if (fee != null && fee > 0)
            AmountRow(label: l.parcelCancelPolicyTitle, amount: -Money(fee)),
          if (refund != null && !refund.isZero)
            AmountRow(
              key: const ValueKey('receipt-refund'),
              label: l.paymentRefundedTitle,
              amount: refund,
            ),
          const SizedBox(height: AdamaGoSpace.s12),
          InfoRow(
            label: l.orderPlacedAt,
            value: formatAddisDateTime(context, parcel.createdAt),
          ),
          if (paidAt != null)
            InfoRow(
              label: l.parcelPaidAt,
              value: formatAddisDateTime(context, paidAt),
            ),
          if (pickedUpAt != null)
            InfoRow(
              label: l.parcelPickedUpAt,
              value: formatAddisDateTime(context, pickedUpAt),
            ),
          InfoRow(
            label: l.parcelDeclaredValueShown,
            value: formatMoney(context, parcel.declaredValue),
          ),
          InfoRow(
            label: l.parcelPackageLabel,
            value: parcel.shortCode,
            selectable: true,
          ),
        ],
      ),
    );
  }
}

/// What is sent, from where, to whom.
class _Details extends StatelessWidget {
  const _Details({required this.parcel});

  final ParcelDetail parcel;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    Widget place(String title, ParcelLocation p, String person, String phone) =>
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: text.titleSmall),
            Text(p.addressText, style: text.bodyMedium),
            if (p.landmark case final landmark?) Text(landmark, style: meta),
            Text('$person · ${EthiopianPhone.format(phone)}', style: meta),
          ],
        );
    return OrderSection(
      title: l.parcelDetails,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              Icon(parcelSizeIcon(parcel.size), color: c.brand),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: Text(
                  '${parcelSizeLabel(l, parcel.size)} · ${parcel.description}',
                  style: text.bodyMedium,
                ),
              ),
            ],
          ),
          const Divider(height: AdamaGoSpace.s24),
          place(
            l.parcelStepPickup,
            parcel.pickup,
            parcel.pickup.contactName,
            parcel.pickup.contactPhone,
          ),
          const SizedBox(height: AdamaGoSpace.s12),
          place(
            l.parcelStepDropoff,
            parcel.dropoff,
            parcel.dropoff.recipientName ?? parcel.dropoff.contactName,
            parcel.dropoff.recipientPhone ?? parcel.dropoff.contactPhone,
          ),
        ],
      ),
    );
  }
}
