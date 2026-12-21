import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../parcels/parcel_api.dart';
import '../parcels/parcel_models.dart';
import '../part2_api.dart';
import '../widgets/photo_field.dart';

/// The server's limit on the note (`ISSUE_NOTE_MAX_LENGTH`).
const issueNoteMaxLength = 500;

/// Opens the "Report a problem" sheet for [orderId]. Shows a confirmation
/// when the report was sent.
Future<void> showIssueSheet(BuildContext context, String orderId) =>
    _showReportSheet(context, IssueForm(orderId: orderId));

/// Opens the "Report a problem" sheet for the parcel [parcelId].
Future<void> showParcelIssueSheet(BuildContext context, String parcelId) =>
    _showReportSheet(context, ParcelIssueForm(parcelId: parcelId));

Future<void> _showReportSheet(BuildContext context, Widget form) async {
  final messenger = ScaffoldMessenger.of(context);
  final sent = await showAgBottomSheet<String>(
    context: context,
    full: true,
    body: form,
  );
  if (sent != null) {
    messenger.showSnackBar(SnackBar(content: Text(sent)));
  }
}

String issueLabel(CourierLocalizations s, IssueType t) => switch (t) {
  IssueType.customerUnreachable => s.issueCustomerUnreachable,
  IssueType.wrongLocation => s.issueWrongLocation,
  IssueType.merchantNotReady => s.issueMerchantNotReady,
  IssueType.orderUnavailable => s.issueOrderUnavailable,
  IssueType.other => s.issueOther,
};

String parcelIssueLabel(CourierLocalizations s, ParcelIssueType t) =>
    switch (t) {
      ParcelIssueType.senderUnreachable => s.parcelIssueSenderUnreachable,
      ParcelIssueType.recipientUnreachable => s.parcelIssueRecipientUnreachable,
      ParcelIssueType.wrongLocation => s.parcelIssueWrongLocation,
      ParcelIssueType.parcelDamaged => s.parcelIssueDamaged,
      ParcelIssueType.other => s.issueOther,
    };

/// The order's report: one of the 5 issue types, an optional note (required
/// with "Something else") and an optional `delivery_issue_photo`.
class IssueForm extends ConsumerWidget {
  const IssueForm({super.key, required this.orderId});

  final String orderId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return ReportForm<IssueType>(
      types: IssueType.values,
      label: (t) => issueLabel(s, t),
      needsNote: (t) => t.needsNote,
      purpose: UploadPurpose.deliveryIssuePhoto,
      send: (type, note, photoKey) => ref
          .read(deliveryApiProvider)
          .reportIssue(orderId, type: type, note: note, photoKey: photoKey),
    );
  }
}

/// The parcel's report: the 5 parcel issue types, a note and a
/// `parcel_courier_photo`. The parcel is flagged for an admin.
class ParcelIssueForm extends ConsumerWidget {
  const ParcelIssueForm({super.key, required this.parcelId});

  final String parcelId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    return ReportForm<ParcelIssueType>(
      types: ParcelIssueType.values,
      label: (t) => parcelIssueLabel(s, t),
      needsNote: (t) => t.needsNote,
      purpose: UploadPurpose.parcelCourierPhoto,
      send: (type, note, photoKey) => ref
          .read(courierParcelApiProvider)
          .reportIssue(parcelId, type: type, note: note, photoKey: photoKey),
    );
  }
}

/// A report: one of [types], a note ([needsNote] makes it required) and an
/// optional photo uploaded as soon as it is chosen; [send] gets its object
/// key. Pops with the confirmation text once sent.
class ReportForm<T extends Enum> extends ConsumerStatefulWidget {
  const ReportForm({
    super.key,
    required this.types,
    required this.label,
    required this.needsNote,
    required this.purpose,
    required this.send,
  });

  final List<T> types;
  final String Function(T type) label;
  final bool Function(T type) needsNote;
  final UploadPurpose purpose;
  final Future<void> Function(T type, String? note, String? photoKey) send;

  @override
  ConsumerState<ReportForm<T>> createState() => _ReportFormState<T>();
}

class _ReportFormState<T extends Enum> extends ConsumerState<ReportForm<T>> {
  final _note = TextEditingController();
  T? _type;
  PhotoValue _photo = const NoPhoto();
  bool _sending = false;
  AppFailure? _sendError;
  bool _tried = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  String? get _noteText {
    final t = _note.text.trim();
    return t.isEmpty ? null : t;
  }

  Future<void> _send() async {
    final s = ref.read(courierStringsProvider);
    setState(() => _tried = true);
    final type = _type;
    if (type == null || (widget.needsNote(type) && _noteText == null)) {
      return;
    }
    final photo = _photo;
    setState(() {
      _sending = true;
      _sendError = null;
    });
    try {
      await widget.send(
        type,
        _noteText,
        photo is PhotoUploaded ? photo.objectKey : null,
      );
      if (mounted) {
        Navigator.of(context).pop(s.issueSent);
      }
    } on AppFailure catch (f) {
      if (mounted) {
        setState(() {
          _sending = false;
          _sendError = f;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final theme = Theme.of(context).textTheme;
    final type = _type;
    final sendError = _sendError;
    final noteRequired = type != null && widget.needsNote(type);
    return Padding(
      padding: EdgeInsets.fromLTRB(
        AdamaGoSpace.s16,
        0,
        AdamaGoSpace.s16,
        AdamaGoSpace.s16 + MediaQuery.viewInsetsOf(context).bottom,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(s.issueTitle, style: theme.titleLarge),
          const SizedBox(height: AdamaGoSpace.s8),
          RadioGroup<T>(
            groupValue: type,
            onChanged: (t) => setState(() => _type = t),
            child: Column(
              children: [
                for (final t in widget.types)
                  RadioListTile<T>(
                    key: ValueKey('issue-${t.name}'),
                    contentPadding: EdgeInsets.zero,
                    value: t,
                    title: Text(widget.label(t)),
                  ),
              ],
            ),
          ),
          if (_tried && type == null)
            Text(
              s.issueChooseType,
              style: theme.bodySmall?.copyWith(
                color: AdamaGoColors.of(context).error,
              ),
            ),
          const SizedBox(height: AdamaGoSpace.s8),
          AgTextField(
            key: const ValueKey('issue-note'),
            label: noteRequired ? s.issueNoteLabelRequired : s.issueNoteLabel,
            controller: _note,
            maxLines: 3,
            maxLength: issueNoteMaxLength,
            onChanged: _tried ? (_) => setState(() {}) : null,
            error: _tried && noteRequired && _noteText == null
                ? s.issueNoteRequired
                : null,
          ),
          const SizedBox(height: AdamaGoSpace.s8),
          PhotoField(
            keyPrefix: 'issue-photo',
            purpose: widget.purpose,
            prompt: s.issueAddPhoto,
            onChanged: (v) => setState(() => _photo = v),
          ),
          if (sendError != null) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            AgBanner(message: sendError.message(l), tone: StatusTone.error),
          ],
          const SizedBox(height: AdamaGoSpace.s16),
          AgButton(
            key: const ValueKey('issue-send'),
            label: s.issueSend,
            size: AgButtonSize.large,
            loading: _sending,
            // Wait for the photo: a report without it would lose it.
            onPressed: _sending || _photo is PhotoUploading ? null : _send,
          ),
        ],
      ),
    );
  }
}
