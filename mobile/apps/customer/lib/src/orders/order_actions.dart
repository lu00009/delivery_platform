import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Same limits as the API (`CANCEL_REASON_MAX_LENGTH`, `COMMENT_MAX_LENGTH`).
const cancelReasonMaxLength = 500;
const reviewCommentMaxLength = 500;

/// Asks why, then cancels. Returns the cancelled order, or null if the
/// customer kept it.
Future<OrderDetail?> showCancelOrderDialog(
  BuildContext context,
  String orderId,
) => showDialog<OrderDetail>(
  context: context,
  builder: (_) => _CancelDialog(orderId: orderId),
);

class _CancelDialog extends ConsumerStatefulWidget {
  const _CancelDialog({required this.orderId});

  final String orderId;

  @override
  ConsumerState<_CancelDialog> createState() => _CancelDialogState();
}

class _CancelDialogState extends ConsumerState<_CancelDialog> {
  final _reason = TextEditingController();
  bool _busy = false;
  bool _showRequired = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final reason = _reason.text.trim();
    if (reason.isEmpty) {
      setState(() => _showRequired = true);
      return;
    }
    setState(() {
      _busy = true;
      _failure = null;
    });
    try {
      final order = await ref
          .read(orderApiProvider)
          .cancel(widget.orderId, reason: reason);
      if (mounted) {
        Navigator.of(context).pop(order);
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
    final failure = _failure;
    return AlertDialog(
      title: Text(l.orderCancelTitle),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(l.orderCancelBody),
            const SizedBox(height: AdamaGoSpace.s16),
            AgTextField(
              controller: _reason,
              label: l.orderCancelReasonLabel,
              maxLength: cancelReasonMaxLength,
              maxLines: 3,
              error: _showRequired ? l.orderCancelReasonRequired : null,
              onChanged: (_) {
                if (_showRequired) {
                  setState(() => _showRequired = false);
                }
              },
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
          label: l.orderCancelKeep,
          variant: AgButtonVariant.tertiary,
          onPressed: _busy ? null : () => Navigator.of(context).pop(),
        ),
        AgButton(
          label: l.orderCancel,
          variant: AgButtonVariant.destructive,
          loading: _busy,
          onPressed: () => unawaited(_submit()),
        ),
      ],
    );
  }
}

/// Stars (1 to 5) and an optional comment for the order's merchant or
/// courier. Returns true once sent.
Future<bool?> showRatingSheet(
  BuildContext context, {
  required String orderId,
  required ReviewTarget target,
  required String title,
}) => showModalBottomSheet<bool>(
  context: context,
  isScrollControlled: true,
  showDragHandle: true,
  builder: (_) => _RatingSheet(orderId: orderId, target: target, title: title),
);

class _RatingSheet extends ConsumerStatefulWidget {
  const _RatingSheet({
    required this.orderId,
    required this.target,
    required this.title,
  });

  final String orderId;
  final ReviewTarget target;
  final String title;

  @override
  ConsumerState<_RatingSheet> createState() => _RatingSheetState();
}

class _RatingSheetState extends ConsumerState<_RatingSheet> {
  final _comment = TextEditingController();
  int _stars = 0;
  bool _busy = false;
  bool _showRequired = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_stars == 0) {
      setState(() => _showRequired = true);
      return;
    }
    setState(() {
      _busy = true;
      _failure = null;
    });
    final comment = _comment.text.trim();
    try {
      await ref
          .read(orderApiProvider)
          .review(
            widget.orderId,
            target: widget.target,
            rating: _stars,
            comment: comment.isEmpty ? null : comment,
          );
      if (mounted) {
        Navigator.of(context).pop(true);
      }
    } on AppFailure catch (f) {
      if (!mounted) {
        return;
      }
      // Already rated (e.g. from another phone): nothing more to do here.
      if (f is ServerFailure && f.code == 'REVIEW_ALREADY_EXISTS') {
        Navigator.of(context).pop(true);
        return;
      }
      setState(() {
        _busy = false;
        _failure = f;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final failure = _failure;
    return Padding(
      padding: EdgeInsets.only(
        left: AdamaGoSpace.s16,
        right: AdamaGoSpace.s16,
        bottom: MediaQuery.viewInsetsOf(context).bottom + AdamaGoSpace.s16,
      ),
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(widget.title, style: text.titleLarge),
            const SizedBox(height: AdamaGoSpace.s16),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 1; i <= 5; i++)
                  IconButton(
                    key: ValueKey('star-$i'),
                    tooltip: l.orderRateStar(i),
                    iconSize: 40,
                    isSelected: i <= _stars,
                    onPressed: _busy
                        ? null
                        : () => setState(() {
                            _stars = i;
                            _showRequired = false;
                          }),
                    icon: Icon(AgIcons.star, color: c.textSecondary),
                    selectedIcon: Icon(AgIconsFill.star, color: c.warning),
                  ),
              ],
            ),
            if (_showRequired)
              Text(
                l.orderRateChooseStars,
                textAlign: TextAlign.center,
                style: text.bodySmall!.copyWith(color: c.error),
              ),
            const SizedBox(height: AdamaGoSpace.s12),
            AgTextField(
              controller: _comment,
              label: l.orderRateComment,
              maxLength: reviewCommentMaxLength,
              maxLines: 3,
            ),
            if (failure != null) ...[
              const SizedBox(height: AdamaGoSpace.s8),
              AgBanner(tone: StatusTone.error, message: failure.message(l)),
            ],
            const SizedBox(height: AdamaGoSpace.s16),
            AgButton(
              label: l.orderRateSubmit,
              expand: true,
              loading: _busy,
              onPressed: () => unawaited(_submit()),
            ),
          ],
        ),
      ),
    );
  }
}
