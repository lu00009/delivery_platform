import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

/// Same limit as the API (`complaints.DESCRIPTION_MAX_LENGTH`).
const complaintDescriptionMaxLength = 2000;

/// The categories a customer can choose (payouts are for merchants and
/// couriers).
const customerComplaintCategories = [
  ComplaintCategory.lateDelivery,
  ComplaintCategory.missingOrWrongItems,
  ComplaintCategory.quality,
  ComplaintCategory.payment,
  ComplaintCategory.behaviour,
  ComplaintCategory.appProblem,
  ComplaintCategory.other,
];

String complaintCategoryLabel(CoreLocalizations l, ComplaintCategory c) =>
    switch (c) {
      ComplaintCategory.lateDelivery => l.complaintCategoryLateDelivery,
      ComplaintCategory.missingOrWrongItems =>
        l.complaintCategoryMissingOrWrongItems,
      ComplaintCategory.quality => l.complaintCategoryQuality,
      ComplaintCategory.payment => l.complaintCategoryPayment,
      ComplaintCategory.behaviour => l.complaintCategoryBehaviour,
      ComplaintCategory.appProblem => l.complaintCategoryAppProblem,
      ComplaintCategory.other ||
      ComplaintCategory.payout ||
      ComplaintCategory.unknown => l.complaintCategoryOther,
    };

/// "Report a problem" (`POST /complaints`), about one order or, without an
/// [orderId], in general.
class ComplaintScreen extends ConsumerStatefulWidget {
  const ComplaintScreen({super.key, this.orderId, this.shortCode});

  final String? orderId;
  final String? shortCode;

  @override
  ConsumerState<ComplaintScreen> createState() => _ComplaintScreenState();
}

class _ComplaintScreenState extends ConsumerState<ComplaintScreen> {
  final _description = TextEditingController();
  ComplaintCategory? _category;
  bool _busy = false;
  bool _submitted = false;
  AppFailure? _failure;

  @override
  void dispose() {
    _description.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    final category = _category;
    final description = _description.text.trim();
    setState(() => _submitted = true);
    if (category == null || description.isEmpty) {
      return;
    }
    setState(() {
      _busy = true;
      _failure = null;
    });
    final messenger = ScaffoldMessenger.of(context);
    final sent = context.l10n.complaintSent;
    try {
      await ref
          .read(complaintApiProvider)
          .create(
            category: category,
            description: description,
            orderId: widget.orderId,
          );
      if (!mounted) {
        return;
      }
      messenger.showSnackBar(SnackBar(content: Text(sent)));
      context.pop();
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
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final code = widget.shortCode;
    final failure = _failure;
    final missingCategory = _submitted && _category == null;
    final missingDescription = _submitted && _description.text.trim().isEmpty;
    return Scaffold(
      appBar: AppBar(title: Text(l.orderReportProblem)),
      body: ConnectivityBanner(
        child: ListView(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          children: [
            if (code != null) ...[
              Text(l.complaintAboutOrder(code), style: text.titleMedium),
              const SizedBox(height: AdamaGoSpace.s16),
            ],
            Text(l.complaintCategoryLabel, style: text.titleSmall),
            if (missingCategory)
              Text(
                l.complaintChooseCategory,
                style: text.bodySmall!.copyWith(color: c.error),
              ),
            RadioGroup<ComplaintCategory>(
              groupValue: _category,
              onChanged: (v) {
                if (!_busy) {
                  setState(() => _category = v);
                }
              },
              child: Column(
                children: [
                  for (final category in customerComplaintCategories)
                    RadioListTile<ComplaintCategory>(
                      value: category,
                      contentPadding: EdgeInsets.zero,
                      title: Text(complaintCategoryLabel(l, category)),
                    ),
                ],
              ),
            ),
            const SizedBox(height: AdamaGoSpace.s12),
            AgTextField(
              controller: _description,
              label: l.complaintDescriptionLabel,
              maxLines: 5,
              maxLength: complaintDescriptionMaxLength,
              enabled: !_busy,
              error: missingDescription ? l.complaintDescriptionRequired : null,
              onChanged: (_) {
                if (_submitted) {
                  setState(() {});
                }
              },
            ),
            if (failure != null) ...[
              const SizedBox(height: AdamaGoSpace.s12),
              AgBanner(tone: StatusTone.error, message: failure.message(l)),
            ],
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: AgButton(
            label: l.complaintSend,
            expand: true,
            loading: _busy,
            onPressed: () => unawaited(_send()),
          ),
        ),
      ),
    );
  }
}
