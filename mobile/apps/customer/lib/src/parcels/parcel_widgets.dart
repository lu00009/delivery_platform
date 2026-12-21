import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../orders/order_widgets.dart';
import '../providers.dart';

/// Same limit as the API (`CANCEL_REASON_MAX_LENGTH`).
const parcelCancelReasonMaxLength = 500;

/// A package in the orders list: the "Package" label, size, recipient,
/// status and price.
class ParcelCard extends StatelessWidget {
  const ParcelCard({super.key, required this.parcel, this.onTap});

  final ParcelSummary parcel;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    final (label, icon, tone) = parcelStatusStyle(l, parcel.status);
    final date = MaterialLocalizations.of(context)
        .formatShortDate(addisWallClock(parcel.createdAt));
    return AgCard(
      onTap: onTap,
      highlighted: !parcel.status.isFinal,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // A Wrap: with large text the name goes under the label.
          Wrap(
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              AgStatusPill(
                label: l.parcelPackageLabel,
                icon: parcelSizeIcon(parcel.size),
                tone: StatusTone.info,
              ),
              Text(
                l.parcelTo(parcel.recipientName),
                style: text.titleMedium,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: AgStatusPill(label: label, icon: icon, tone: tone),
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          Text(
            parcel.dropoffAddressText,
            style: meta,
            maxLines: 1,
            overflow: TextOverflow.ellipsis,
          ),
          Wrap(
            spacing: AdamaGoSpace.s12,
            runSpacing: AdamaGoSpace.s4,
            children: [
              Text('#${parcel.shortCode}', style: AdamaGoText.tabular(meta)),
              Text(parcelSizeLabel(l, parcel.size), style: meta),
              Text(date, style: meta),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          MoneyText(parcel.total, style: text.titleMedium),
        ],
      ),
    );
  }
}

/// "Send a package" entry: on Home and at the top of the orders list.
class SendPackageCard extends StatelessWidget {
  const SendPackageCard({super.key, required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    return Semantics(
      button: true,
      child: AgCard(
        key: const ValueKey('send-package-card'),
        onTap: onTap,
        child: Row(
          children: [
            CircleAvatar(
              radius: 24,
              backgroundColor: c.surface2,
              child: Icon(AgIcons.package, color: c.brand),
            ),
            const SizedBox(width: AdamaGoSpace.s12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l.parcelSendTitle, style: text.titleMedium),
                  Text(
                    l.parcelSendCardBody,
                    style: text.bodySmall!.copyWith(color: c.textSecondary),
                  ),
                ],
              ),
            ),
            Icon(AgIcons.caretRight, color: c.textSecondary),
          ],
        ),
      ),
    );
  }
}

/// Every status change, oldest first, with its time in Addis Ababa.
class ParcelTimeline extends StatelessWidget {
  const ParcelTimeline({super.key, required this.history});

  final List<ParcelStatusChange> history;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final l = context.l10n;
    final text = Theme.of(context).textTheme;
    return Column(
      children: [
        for (final (i, change) in history.indexed)
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  width: 24,
                  child: Column(
                    children: [
                      Icon(
                        parcelStatusStyle(l, change.toStatus).$2,
                        size: 20,
                        color: i == history.length - 1
                            ? toneColor(
                                c,
                                parcelStatusStyle(l, change.toStatus).$3,
                              )
                            : c.textSecondary,
                      ),
                      if (i < history.length - 1)
                        Expanded(child: Container(width: 2, color: c.border)),
                    ],
                  ),
                ),
                const SizedBox(width: AdamaGoSpace.s12),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Expanded(
                          child: Text(
                            parcelStatusStyle(l, change.toStatus).$1,
                            style: i == history.length - 1
                                ? text.titleSmall
                                : text.bodyMedium,
                          ),
                        ),
                        Text(
                          formatAddisTime(context, change.createdAt),
                          style: AdamaGoText.tabular(text.bodySmall!)
                              .copyWith(color: c.textSecondary),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

/// "The courier is waiting: 04:12", ticking every second, against the free
/// waiting time.
class WaitTimer extends ConsumerStatefulWidget {
  const WaitTimer({
    super.key,
    required this.since,
    required this.atDropoff,
    this.freeMinutes,
  });

  final DateTime since;
  final bool atDropoff;
  final int? freeMinutes;

  @override
  ConsumerState<WaitTimer> createState() => _WaitTimerState();
}

class _WaitTimerState extends ConsumerState<WaitTimer> {
  late final Timer _tick;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(seconds: 1), (_) => setState(() {}));
  }

  @override
  void dispose() {
    _tick.cancel();
    super.dispose();
  }

  static String _clock(Duration d) {
    final m = d.inMinutes.toString().padLeft(2, '0');
    final s = (d.inSeconds % 60).toString().padLeft(2, '0');
    return '$m:$s';
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final now = ref.watch(clockProvider)();
    var waited = now.difference(widget.since);
    if (waited.isNegative) {
      waited = Duration.zero;
    }
    final free = widget.freeMinutes;
    final over = free != null && waited.inMinutes >= free;
    final note = widget.atDropoff
        ? l.parcelWaitingDropoff
        : over
        ? l.parcelWaitingOver
        : free == null
        ? null
        : l.parcelWaitingFree(free);
    return AgCard(
      key: const ValueKey('wait-timer'),
      highlighted: true,
      child: Row(
        children: [
          Icon(
            AgIcons.timer,
            size: 32,
            color: over
                ? AdamaGoColors.of(context).warning
                : AdamaGoColors.of(context).brand,
          ),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  l.parcelWaiting(_clock(waited)),
                  style: AdamaGoText.tabular(
                    Theme.of(context).textTheme.titleMedium!,
                  ),
                ),
                if (note != null)
                  Text(note, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// Thumbnails of the package's photos; a tap shows one full screen.
class ParcelPhotos extends StatelessWidget {
  const ParcelPhotos({super.key, required this.urls});

  final List<String> urls;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Wrap(
      spacing: AdamaGoSpace.s8,
      runSpacing: AdamaGoSpace.s8,
      children: [
        for (final (i, url) in urls.indexed)
          Semantics(
            button: true,
            label: l.parcelPhotoSemantics(i + 1),
            child: GestureDetector(
              onTap: () => unawaited(
                showDialog<void>(
                  context: context,
                  builder: (context) => Dialog(
                    child: InteractiveViewer(
                      child: AgImage(
                        url: url,
                        placeholderIcon: AgIcons.package,
                        size: MediaQuery.sizeOf(context).shortestSide,
                      ),
                    ),
                  ),
                ),
              ),
              child: AgImage(
                url: url,
                placeholderIcon: AgIcons.package,
                size: 88,
              ),
            ),
          ),
      ],
    );
  }
}

/// What cancelling [parcel] now costs: the API's figure when it gives one,
/// else free while unpaid or searching, else the configured fee (null when
/// unknown).
Money? parcelCancelFee(ParcelDetail parcel, ParcelConfig? config) {
  final given = parcel.cancelFee;
  if (given != null) {
    return given;
  }
  if (parcel.status == ParcelStatus.pendingPayment ||
      parcel.status == ParcelStatus.searchingCourier) {
    return const Money.zero();
  }
  return config?.cancellationFee;
}

/// Shows what cancelling costs, then cancels. Returns the cancelled parcel,
/// or null if the sender kept it.
Future<ParcelDetail?> showCancelParcelDialog(
  BuildContext context, {
  required ParcelDetail parcel,
  ParcelConfig? config,
}) => showDialog<ParcelDetail>(
  context: context,
  builder: (_) => _CancelParcelDialog(parcel: parcel, config: config),
);

class _CancelParcelDialog extends ConsumerStatefulWidget {
  const _CancelParcelDialog({required this.parcel, this.config});

  final ParcelDetail parcel;
  final ParcelConfig? config;

  @override
  ConsumerState<_CancelParcelDialog> createState() =>
      _CancelParcelDialogState();
}

class _CancelParcelDialogState extends ConsumerState<_CancelParcelDialog> {
  final _reason = TextEditingController();
  bool _busy = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final reason = _reason.text.trim();
    setState(() {
      _busy = true;
      _failure = null;
    });
    try {
      final parcel = await ref
          .read(parcelApiProvider)
          .cancel(widget.parcel.id, reason: reason.isEmpty ? null : reason);
      if (mounted) {
        Navigator.of(context).pop(parcel);
      }
    } on AppFailure catch (f) {
      if (mounted) {
        setState(() {
          _busy = false;
          _failure = f;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final parcel = widget.parcel;
    final fee = parcelCancelFee(parcel, widget.config);
    final unpaid = parcel.status == ParcelStatus.pendingPayment;
    final String body;
    if (unpaid) {
      body = l.parcelCancelFreeUnpaid;
    } else if (fee == null) {
      body = l.parcelCancelFeeUnknown;
    } else if (fee.isZero) {
      body = l.parcelCancelFree(formatMoney(context, parcel.total));
    } else {
      final kept = fee.santim > parcel.totalSantim ? parcel.total : fee;
      body = l.parcelCancelFee(
        formatMoney(context, kept),
        formatMoney(context, parcel.total - kept),
      );
    }
    final charged = !unpaid && fee != null && !fee.isZero;
    final failure = _failure;
    return AlertDialog(
      title: Text(l.parcelCancelTitle),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(body, key: const ValueKey('cancel-fee-text')),
            const SizedBox(height: AdamaGoSpace.s16),
            AgTextField(
              controller: _reason,
              label: l.parcelCancelReason,
              maxLength: parcelCancelReasonMaxLength,
              maxLines: 3,
            ),
            if (failure != null) ...[
              const SizedBox(height: AdamaGoSpace.s8),
              AgBanner(tone: StatusTone.error, message: failure.message(l)),
            ],
          ],
        ),
      ),
      actions: [
        AgButton(
          label: l.parcelCancelKeep,
          variant: AgButtonVariant.tertiary,
          onPressed: _busy ? null : () => Navigator.of(context).pop(),
        ),
        AgButton(
          key: const ValueKey('cancel-confirm'),
          label: charged
              ? l.parcelCancelConfirmFee(formatMoney(context, fee))
              : l.parcelCancel,
          variant: AgButtonVariant.destructive,
          loading: _busy,
          onPressed: () => unawaited(_submit()),
        ),
      ],
    );
  }
}
