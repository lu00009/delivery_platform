import 'dart:async';
import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../onboarding/image_pipeline.dart';
import '../part2_api.dart';

/// The server's limit on the note (`ISSUE_NOTE_MAX_LENGTH`).
const issueNoteMaxLength = 500;

/// Opens the "Report a problem" sheet for [orderId]. Shows a confirmation
/// when the report was sent.
Future<void> showIssueSheet(BuildContext context, String orderId) async {
  final messenger = ScaffoldMessenger.of(context);
  final sent = await showAgBottomSheet<String>(
    context: context,
    full: true,
    body: IssueForm(orderId: orderId),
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

/// The photo attached to a report.
sealed class _Photo {
  const _Photo(this.bytes);
  final Uint8List bytes;
}

final class _Uploading extends _Photo {
  const _Uploading(super.bytes);
}

final class _Uploaded extends _Photo {
  const _Uploaded(super.bytes, this.objectKey);
  final String objectKey;
}

final class _UploadFailed extends _Photo {
  const _UploadFailed(super.bytes, this.failure);
  final AppFailure failure;
}

/// One of the 5 issue types, an optional note (required with "Something
/// else") and an optional photo. The photo is compressed (EXIF dropped),
/// then uploaded as soon as it is chosen (`delivery_issue_photo`: presign,
/// PUT, confirm); the report sends its object key.
class IssueForm extends ConsumerStatefulWidget {
  const IssueForm({super.key, required this.orderId});

  final String orderId;

  @override
  ConsumerState<IssueForm> createState() => _IssueFormState();
}

class _IssueFormState extends ConsumerState<IssueForm> {
  final _note = TextEditingController();
  IssueType? _type;
  _Photo? _photo;
  String? _photoError;
  bool _sending = false;
  AppFailure? _sendError;
  bool _tried = false;

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  Future<void> _pick(PhotoSource source) async {
    final s = ref.read(courierStringsProvider);
    final picked = await ref.read(photoPickerProvider).pick(source);
    if (picked == null || !mounted) {
      return;
    }
    final Uint8List bytes;
    try {
      bytes = await compressUnder(picked.bytes, ref.read(imageEncoderProvider));
    } on ImageTooLarge {
      setState(() => _photoError = s.issuePhotoTooLarge);
      return;
    } on ImageUnreadable {
      setState(() => _photoError = s.issuePhotoUnreadable);
      return;
    }
    await _upload(bytes);
  }

  Future<void> _upload(Uint8List bytes) async {
    if (!mounted) {
      return;
    }
    setState(() {
      _photoError = null;
      _photo = _Uploading(bytes);
    });
    final uploads = ref.read(uploadApiProvider);
    try {
      final target = await uploads.presign(
        purpose: UploadPurpose.deliveryIssuePhoto,
        contentType: 'image/jpeg',
        size: bytes.length,
      );
      await uploads.put(target, bytes);
      await uploads.confirm(target.objectKey);
      if (mounted && identical(_photo?.bytes, bytes)) {
        setState(() => _photo = _Uploaded(bytes, target.objectKey));
      }
    } on AppFailure catch (f) {
      if (mounted && identical(_photo?.bytes, bytes)) {
        setState(() => _photo = _UploadFailed(bytes, f));
      }
    }
  }

  String? get _noteText {
    final t = _note.text.trim();
    return t.isEmpty ? null : t;
  }

  Future<void> _send() async {
    final s = ref.read(courierStringsProvider);
    setState(() => _tried = true);
    final type = _type;
    if (type == null || (type.needsNote && _noteText == null)) {
      return;
    }
    final photo = _photo;
    setState(() {
      _sending = true;
      _sendError = null;
    });
    try {
      await ref
          .read(deliveryApiProvider)
          .reportIssue(
            widget.orderId,
            type: type,
            note: _noteText,
            photoKey: photo is _Uploaded ? photo.objectKey : null,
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
    final photo = _photo;
    final sendError = _sendError;
    final noteRequired = type?.needsNote ?? false;
    final uploading = photo is _Uploading;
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
          RadioGroup<IssueType>(
            groupValue: type,
            onChanged: (t) => setState(() => _type = t),
            child: Column(
              children: [
                for (final t in IssueType.values)
                  RadioListTile<IssueType>(
                    key: ValueKey('issue-${t.name}'),
                    contentPadding: EdgeInsets.zero,
                    value: t,
                    title: Text(issueLabel(s, t)),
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
          _PhotoPart(
            photo: photo,
            error: _photoError,
            onPick: (source) => unawaited(_pick(source)),
            onRetry: photo is _UploadFailed
                ? () => unawaited(_upload(photo.bytes))
                : null,
            onRemove: () => setState(() {
              _photo = null;
              _photoError = null;
            }),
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
            onPressed: _sending || uploading ? null : _send,
          ),
        ],
      ),
    );
  }
}

class _PhotoPart extends ConsumerWidget {
  const _PhotoPart({
    required this.photo,
    required this.error,
    required this.onPick,
    required this.onRetry,
    required this.onRemove,
  });

  final _Photo? photo;
  final String? error;
  final void Function(PhotoSource source) onPick;
  final VoidCallback? onRetry;
  final VoidCallback onRemove;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final c = AdamaGoColors.of(context);
    final p = photo;
    final message = error;
    if (p == null) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(s.issueAddPhoto, style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: AdamaGoSpace.s8),
          Row(
            children: [
              Expanded(
                child: AgButton(
                  key: const ValueKey('issue-camera'),
                  label: s.issueTakePhoto,
                  icon: AgIcons.camera,
                  variant: AgButtonVariant.secondary,
                  onPressed: () => onPick(PhotoSource.camera),
                ),
              ),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: AgButton(
                  label: s.issueChoosePhoto,
                  icon: AgIcons.image,
                  variant: AgButtonVariant.secondary,
                  onPressed: () => onPick(PhotoSource.gallery),
                ),
              ),
            ],
          ),
          if (message != null)
            Padding(
              padding: const EdgeInsets.only(top: AdamaGoSpace.s4),
              child: Text(message, style: TextStyle(color: c.error)),
            ),
        ],
      );
    }
    return Row(
      children: [
        ClipRRect(
          borderRadius: AdamaGoRadius.cardAll,
          child: Image.memory(
            p.bytes,
            width: 72,
            height: 72,
            fit: BoxFit.cover,
          ),
        ),
        const SizedBox(width: AdamaGoSpace.s12),
        Expanded(
          child: switch (p) {
            _Uploading() => Text(s.issuePhotoUploading),
            _Uploaded() => Text(s.stepDone),
            _UploadFailed() => Text(
              s.issuePhotoFailed,
              style: TextStyle(color: c.error),
            ),
          },
        ),
        if (onRetry != null)
          IconButton(
            tooltip: context.l10n.commonRetry,
            icon: const Icon(AgIcons.arrowClockwise),
            onPressed: onRetry,
          ),
        IconButton(
          key: const ValueKey('issue-remove-photo'),
          tooltip: s.issueRemovePhoto,
          icon: const Icon(AgIcons.trash),
          onPressed: onRemove,
        ),
      ],
    );
  }
}
