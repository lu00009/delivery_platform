import 'package:flutter/foundation.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';

/// Where a document photo comes from.
enum PhotoSource { camera, gallery }

/// A photo chosen by the courier.
@immutable
class PickedPhoto {
  const PickedPhoto(this.bytes);
  final Uint8List bytes;
}

/// The camera and the gallery, behind an interface so tests use a fake.
abstract interface class PhotoPicker {
  /// Null when the courier closed the camera or gallery.
  Future<PickedPhoto?> pick(PhotoSource source);

  /// A photo taken just before Android killed the app (common on phones with
  /// little memory while the camera app is open), or null.
  Future<PickedPhoto?> retrieveLost();
}

class ImagePickerPhotoPicker implements PhotoPicker {
  ImagePickerPhotoPicker([ImagePicker? picker])
    : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  @override
  Future<PickedPhoto?> pick(PhotoSource source) async {
    final file = await _picker.pickImage(
      source: switch (source) {
        PhotoSource.camera => ImageSource.camera,
        PhotoSource.gallery => ImageSource.gallery,
      },
      // The back camera, for documents.
      preferredCameraDevice: CameraDevice.rear,
    );
    return file == null ? null : PickedPhoto(await file.readAsBytes());
  }

  @override
  Future<PickedPhoto?> retrieveLost() async {
    if (defaultTargetPlatform != TargetPlatform.android) {
      return null;
    }
    final lost = await _picker.retrieveLostData();
    final file = lost.file;
    return lost.isEmpty || file == null
        ? null
        : PickedPhoto(await file.readAsBytes());
  }
}

/// Re-encodes an image as JPEG, behind an interface so tests use a fake.
abstract interface class ImageEncoder {
  /// Scales [input] down so its shorter side is at most [shortSide] pixels
  /// (never up), applies the EXIF rotation and drops all EXIF data.
  Future<Uint8List> jpeg(
    Uint8List input, {
    required int shortSide,
    required int quality,
  });
}

class NativeImageEncoder implements ImageEncoder {
  const NativeImageEncoder();

  @override
  Future<Uint8List> jpeg(
    Uint8List input, {
    required int shortSide,
    required int quality,
  }) => FlutterImageCompress.compressWithList(
    input,
    minWidth: shortSide,
    minHeight: shortSide,
    quality: quality,
    autoCorrectionAngle: true,
    // EXIF can hold the courier's GPS position and the phone model.
    keepExif: false,
  );
}

/// The photo could not be brought under the size limit.
class ImageTooLarge implements Exception {
  const ImageTooLarge();
}

/// The photo could not be decoded.
class ImageUnreadable implements Exception {
  const ImageUnreadable();
}

/// Uploads must be under 1.5 MB (the server allows 5 MB; slow networks
/// decide here).
const int maxUploadBytes = 1500 * 1000;

/// Tried in order until one result is under [limit]: text on an ID card stays
/// readable at a 1024 px short side.
const List<({int shortSide, int quality})> compressionSteps = [
  (shortSide: 1600, quality: 85),
  (shortSide: 1600, quality: 70),
  (shortSide: 1280, quality: 70),
  (shortSide: 1024, quality: 65),
  (shortSide: 800, quality: 60),
];

/// Re-encodes [input] as a JPEG under [limit] bytes. Always re-encodes, even
/// a small photo, so no EXIF (location, device) is uploaded.
Future<Uint8List> compressUnder(
  Uint8List input,
  ImageEncoder encoder, {
  int limit = maxUploadBytes,
}) async {
  for (final step in compressionSteps) {
    final Uint8List out;
    try {
      out = await encoder.jpeg(
        input,
        shortSide: step.shortSide,
        quality: step.quality,
      );
    } on Object {
      throw const ImageUnreadable();
    }
    if (out.isEmpty) {
      throw const ImageUnreadable();
    }
    if (out.lengthInBytes < limit) {
      return out;
    }
  }
  throw const ImageTooLarge();
}

final photoPickerProvider = Provider<PhotoPicker>(
  (ref) => ImagePickerPhotoPicker(),
);

final imageEncoderProvider = Provider<ImageEncoder>(
  (ref) => const NativeImageEncoder(),
);
