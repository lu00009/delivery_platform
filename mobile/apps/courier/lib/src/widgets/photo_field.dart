import 'dart:async';
import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/part2_common.dart';
import '../onboarding/image_pipeline.dart';

/// What a [PhotoField] holds.
sealed class PhotoValue {
  const PhotoValue();
}

final class NoPhoto extends PhotoValue {
  const NoPhoto();
}

final class PhotoUploading extends PhotoValue {
  const PhotoUploading();
}

final class PhotoUploaded extends PhotoValue {
  const PhotoUploaded(this.objectKey);
  final String objectKey;
}

final class PhotoFailed extends PhotoValue {
  const PhotoFailed();
}

/// Take or choose one photo, compressed (EXIF dropped) and uploaded as soon
/// as it is chosen (presign, PUT, confirm for [purpose]). [onChanged] gets
/// every change; send the object key of a [PhotoUploaded].
///
/// Widget keys start with [keyPrefix]: `<prefix>-camera`,
/// `<prefix>-gallery`, `<prefix>-remove`, `<prefix>-retry`.
class PhotoField extends ConsumerStatefulWidget {
  const PhotoField({
    super.key,
    required this.purpose,
    required this.prompt,
    required this.onChanged,
    this.keyPrefix = 'photo',
    this.enabled = true,
  });

  final UploadPurpose purpose;

  /// Shown above the buttons while there is no photo.
  final String prompt;
  final ValueChanged<PhotoValue> onChanged;
  final String keyPrefix;
  final bool enabled;

  @override
  ConsumerState<PhotoField> createState() => _PhotoFieldState();
}

class _PhotoFieldState extends ConsumerState<PhotoField> {
  Uint8List? _bytes;
  PhotoValue _value = const NoPhoto();
  String? _error;

  void _set(PhotoValue value) {
    setState(() => _value = value);
    widget.onChanged(value);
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
      setState(() => _error = s.issuePhotoTooLarge);
      return;
    } on ImageUnreadable {
      setState(() => _error = s.issuePhotoUnreadable);
      return;
    }
    await _upload(bytes);
  }

  Future<void> _upload(Uint8List bytes) async {
    if (!mounted) {
      return;
    }
    setState(() {
      _error = null;
      _bytes = bytes;
    });
    _set(const PhotoUploading());
    final uploads = ref.read(uploadApiProvider);
    try {
      final target = await uploads.presign(
        purpose: widget.purpose,
        contentType: 'image/jpeg',
        size: bytes.length,
      );
      await uploads.put(target, bytes);
      await uploads.confirm(target.objectKey);
      if (mounted && identical(_bytes, bytes)) {
        _set(PhotoUploaded(target.objectKey));
      }
    } on AppFailure {
      if (mounted && identical(_bytes, bytes)) {
        _set(const PhotoFailed());
      }
    }
  }

  void _remove() {
    setState(() {
      _bytes = null;
      _error = null;
    });
    _set(const NoPhoto());
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final c = AdamaGoColors.of(context);
    final bytes = _bytes;
    final error = _error;
    final prefix = widget.keyPrefix;
    if (bytes == null) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(widget.prompt, style: Theme.of(context).textTheme.bodyMedium),
          const SizedBox(height: AdamaGoSpace.s8),
          Row(
            children: [
              Expanded(
                child: AgButton(
                  key: ValueKey('$prefix-camera'),
                  label: s.issueTakePhoto,
                  icon: AgIcons.camera,
                  variant: AgButtonVariant.secondary,
                  onPressed: widget.enabled
                      ? () => unawaited(_pick(PhotoSource.camera))
                      : null,
                ),
              ),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: AgButton(
                  key: ValueKey('$prefix-gallery'),
                  label: s.issueChoosePhoto,
                  icon: AgIcons.image,
                  variant: AgButtonVariant.secondary,
                  onPressed: widget.enabled
                      ? () => unawaited(_pick(PhotoSource.gallery))
                      : null,
                ),
              ),
            ],
          ),
          if (error != null)
            Padding(
              padding: const EdgeInsets.only(top: AdamaGoSpace.s4),
              child: Text(error, style: TextStyle(color: c.error)),
            ),
        ],
      );
    }
    return Row(
      children: [
        ClipRRect(
          borderRadius: AdamaGoRadius.cardAll,
          child: Image.memory(
            bytes,
            width: 72,
            height: 72,
            fit: BoxFit.cover,
            // A photo the device cannot show still uploads: keep the row's size.
            errorBuilder: (_, _, _) => const SizedBox(
              width: 72,
              height: 72,
              child: Icon(AgIcons.image),
            ),
          ),
        ),
        const SizedBox(width: AdamaGoSpace.s12),
        Expanded(
          child: switch (_value) {
            PhotoUploading() || NoPhoto() => Text(s.issuePhotoUploading),
            PhotoUploaded() => Text(s.stepDone),
            PhotoFailed() => Text(
              s.issuePhotoFailed,
              style: TextStyle(color: c.error),
            ),
          },
        ),
        if (_value is PhotoFailed)
          IconButton(
            key: ValueKey('$prefix-retry'),
            tooltip: context.l10n.commonRetry,
            icon: const Icon(AgIcons.arrowClockwise),
            onPressed: () => unawaited(_upload(bytes)),
          ),
        IconButton(
          key: ValueKey('$prefix-remove'),
          tooltip: s.issueRemovePhoto,
          icon: const Icon(AgIcons.trash),
          onPressed: widget.enabled ? _remove : null,
        ),
      ],
    );
  }
}
