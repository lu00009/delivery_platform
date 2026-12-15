import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../providers.dart';
import 'image_pipeline.dart';

/// Where one document's upload is.
enum UploadPhase { idle, compressing, uploading, attaching, done, failed }

/// Why an upload failed.
sealed class UploadError {
  const UploadError();
}

/// A request failed; [failure] says why. Retry sends the same photo again.
final class UploadRequestError extends UploadError {
  const UploadRequestError(this.failure);
  final AppFailure failure;
}

/// The photo could not be read or made small enough: choose another.
final class UploadPhotoError extends UploadError {
  const UploadPhotoError({required this.tooLarge});
  final bool tooLarge;
}

@immutable
class DocumentUploadState {
  const DocumentUploadState({
    this.phase = UploadPhase.idle,
    this.progress = 0,
    this.error,
    this.bytes,
  });

  final UploadPhase phase;

  /// 0..1 while [UploadPhase.uploading].
  final double progress;
  final UploadError? error;

  /// The compressed photo, kept so Retry does not ask for it again.
  final Uint8List? bytes;

  bool get busy =>
      phase == UploadPhase.compressing ||
      phase == UploadPhase.uploading ||
      phase == UploadPhase.attaching;

  bool get canRetry =>
      phase == UploadPhase.failed && error is UploadRequestError;
}

/// Uploads one document type: pick → compress (< 1.5 MB, no EXIF) →
/// `POST /uploads/presign` → PUT with progress → `POST /uploads/confirm` →
/// `POST /couriers/me/documents`. A failed request can be retried with the
/// same photo; a new presigned URL is fetched each time, so an expired one
/// never blocks a retry.
final documentUploadProvider = NotifierProvider.autoDispose
    .family<DocumentUploadController, DocumentUploadState, CourierDocumentType>(
      DocumentUploadController.new,
    );

class DocumentUploadController extends Notifier<DocumentUploadState> {
  DocumentUploadController(this.type);

  final CourierDocumentType type;

  /// The type whose camera was open, in case Android kills the app meanwhile.
  static const pendingTypeKey = 'courier.pending_document_type';

  CancelToken? _cancel;

  @override
  DocumentUploadState build() {
    ref.onDispose(() => _cancel?.cancel());
    return const DocumentUploadState();
  }

  SharedPreferences get _prefs => ref.read(sharedPreferencesProvider);

  /// Opens the camera or gallery, then uploads the photo.
  Future<void> pickAndUpload(PhotoSource source) async {
    if (state.busy) {
      return;
    }
    await _prefs.setString(pendingTypeKey, type.name);
    final PickedPhoto? photo;
    try {
      photo = await ref.read(photoPickerProvider).pick(source);
    } on Object {
      // Camera unavailable or access refused.
      state = const DocumentUploadState(
        phase: UploadPhase.failed,
        error: UploadPhotoError(tooLarge: false),
      );
      return;
    } finally {
      await _prefs.remove(pendingTypeKey);
    }
    if (photo != null && ref.mounted) {
      await uploadPhoto(photo);
    }
  }

  /// Compresses and uploads [photo].
  Future<void> uploadPhoto(PickedPhoto photo) async {
    state = const DocumentUploadState(phase: UploadPhase.compressing);
    final Uint8List bytes;
    try {
      bytes = await compressUnder(photo.bytes, ref.read(imageEncoderProvider));
    } on ImageTooLarge {
      _fail(const UploadPhotoError(tooLarge: true));
      return;
    } on ImageUnreadable {
      _fail(const UploadPhotoError(tooLarge: false));
      return;
    }
    await _upload(bytes);
  }

  /// Sends the same compressed photo again.
  Future<void> retry() async {
    final bytes = state.bytes;
    if (bytes != null && state.canRetry) {
      await _upload(bytes);
    }
  }

  Future<void> _upload(Uint8List bytes) async {
    final uploads = ref.read(uploadApiProvider);
    final cancel = _cancel = CancelToken();
    state = DocumentUploadState(phase: UploadPhase.uploading, bytes: bytes);
    try {
      final target = await uploads.presign(
        purpose: UploadPurpose.courierDoc,
        contentType: 'image/jpeg',
        size: bytes.lengthInBytes,
      );
      await uploads.put(
        target,
        bytes,
        cancelToken: cancel,
        onProgress: (p) {
          if (ref.mounted && state.phase == UploadPhase.uploading) {
            state = DocumentUploadState(
              phase: UploadPhase.uploading,
              progress: p,
              bytes: bytes,
            );
          }
        },
      );
      if (!ref.mounted) {
        return;
      }
      state = DocumentUploadState(phase: UploadPhase.attaching, bytes: bytes);
      await uploads.confirm(target.objectKey);
      await ref
          .read(courierApiProvider)
          .addDocument(type: type, objectKey: target.objectKey);
      if (!ref.mounted) {
        return;
      }
      state = const DocumentUploadState(phase: UploadPhase.done, progress: 1);
      await ref.read(courierProfileProvider.notifier).refresh();
    } on CancelledFailure {
      return;
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = DocumentUploadState(
          phase: UploadPhase.failed,
          error: UploadRequestError(f),
          bytes: bytes,
        );
      }
    }
  }

  void _fail(UploadError error) {
    if (ref.mounted) {
      state = DocumentUploadState(phase: UploadPhase.failed, error: error);
    }
  }
}

/// After a restart: the photo Android kept when it killed the app while the
/// camera was open, and the document type it was for.
Future<(CourierDocumentType, PickedPhoto)?> recoverLostPhoto(
  PhotoPicker picker,
  SharedPreferences prefs,
) async {
  final name = prefs.getString(DocumentUploadController.pendingTypeKey);
  if (name == null) {
    return null;
  }
  await prefs.remove(DocumentUploadController.pendingTypeKey);
  final type = CourierDocumentType.values.asNameMap()[name];
  final photo = await picker.retrieveLost();
  return type == null || photo == null ? null : (type, photo);
}
