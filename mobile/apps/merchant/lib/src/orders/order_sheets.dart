import 'package:core/core.dart';
import 'package:flutter/material.dart';

/// The prep times offered when accepting, in minutes.
const prepTimeChoices = [10, 15, 20, 30, 45];

/// The choice closest to the store's usual prep time (the first on a tie).
int defaultPrepChoice(int storeDefaultMinutes) {
  var best = prepTimeChoices.first;
  for (final m in prepTimeChoices) {
    if ((m - storeDefaultMinutes).abs() < (best - storeDefaultMinutes).abs()) {
      best = m;
    }
  }
  return best;
}

/// Asks how long the order will take; the chosen minutes, or null.
Future<int?> showAcceptSheet(BuildContext context, {required int initial}) =>
    showAgBottomSheet<int>(
      context: context,
      title: context.l10n.storePrepTitle,
      body: _AcceptBody(initial: initial),
    );

class _AcceptBody extends StatefulWidget {
  const _AcceptBody({required this.initial});

  final int initial;

  @override
  State<_AcceptBody> createState() => _AcceptBodyState();
}

class _AcceptBodyState extends State<_AcceptBody> {
  late int _minutes = widget.initial;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: AdamaGoSpace.s8,
            runSpacing: AdamaGoSpace.s8,
            alignment: WrapAlignment.center,
            children: [
              for (final m in prepTimeChoices)
                ChoiceChip(
                  label: Padding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AdamaGoSpace.s8,
                      vertical: AdamaGoSpace.s8,
                    ),
                    child: Text(
                      l.storePrepMinutes(m),
                      style: AdamaGoText.title,
                    ),
                  ),
                  selected: m == _minutes,
                  onSelected: (_) => setState(() => _minutes = m),
                ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s24),
          AgButton(
            label: l.storeAcceptWithTime(_minutes),
            icon: AgIcons.check,
            size: AgButtonSize.large,
            onPressed: () => Navigator.of(context).pop(_minutes),
          ),
        ],
      ),
    );
  }
}

/// Why the order is rejected.
typedef RejectChoice = ({RejectReason reason, String? note});

/// Asks why the order is rejected; null when the sheet is closed.
Future<RejectChoice?> showRejectSheet(BuildContext context) =>
    showAgBottomSheet<RejectChoice>(
      context: context,
      title: context.l10n.storeRejectTitle,
      body: const _RejectBody(),
    );

/// The API's limit on the note.
const _noteMaxLength = 500;

String rejectReasonLabel(CoreLocalizations l, RejectReason r) => switch (r) {
  RejectReason.outOfStock => l.storeRejectOutOfStock,
  RejectReason.closing => l.storeRejectClosing,
  RejectReason.tooBusy => l.storeRejectTooBusy,
  RejectReason.other || RejectReason.unknown => l.storeRejectOther,
};

/// A rejected order's `cancel_reason` code in words; other text unchanged.
String rejectCodeLabel(CoreLocalizations l, String code) => switch (code) {
  'OUT_OF_STOCK' => l.storeRejectOutOfStock,
  'CLOSING' => l.storeRejectClosing,
  'TOO_BUSY' => l.storeRejectTooBusy,
  'OTHER' => l.storeRejectOther,
  'MERCHANT_TIMEOUT' => l.storeRejectTimeout,
  _ => code,
};

class _RejectBody extends StatefulWidget {
  const _RejectBody();

  @override
  State<_RejectBody> createState() => _RejectBodyState();
}

class _RejectBodyState extends State<_RejectBody> {
  RejectReason? _reason;
  final _note = TextEditingController();
  bool _showNoteError = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  void _submit() {
    final reason = _reason;
    if (reason == null) {
      return;
    }
    final note = _note.text.trim();
    if (reason == RejectReason.other && note.isEmpty) {
      setState(() => _showNoteError = true);
      return;
    }
    Navigator.of(context)
        .pop<RejectChoice>((reason: reason, note: note.isEmpty ? null : note));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            l.storeRejectBody,
            style: AdamaGoText.body.copyWith(color: c.textSecondary),
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          RadioGroup<RejectReason>(
            groupValue: _reason,
            onChanged: (r) => setState(() {
              _reason = r;
              _showNoteError = false;
            }),
            child: Column(
              children: [
                for (final r in const [
                  RejectReason.outOfStock,
                  RejectReason.tooBusy,
                  RejectReason.closing,
                  RejectReason.other,
                ])
                  RadioListTile<RejectReason>(
                    value: r,
                    contentPadding: EdgeInsets.zero,
                    title: Text(rejectReasonLabel(l, r)),
                  ),
              ],
            ),
          ),
          if (_reason == RejectReason.other) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            AgTextField(
              label: l.storeRejectNote,
              controller: _note,
              maxLines: 3,
              maxLength: _noteMaxLength,
              autofocus: true,
              error: _showNoteError ? l.storeRejectNoteRequired : null,
            ),
          ],
          const SizedBox(height: AdamaGoSpace.s16),
          AgButton(
            label: l.storeRejectConfirm,
            variant: AgButtonVariant.destructive,
            expand: true,
            onPressed: _reason == null ? null : _submit,
          ),
        ],
      ),
    );
  }
}
