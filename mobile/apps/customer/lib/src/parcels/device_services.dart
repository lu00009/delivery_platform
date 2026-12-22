import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:flutter_contacts/flutter_contacts.dart';
import 'package:flutter_image_compress/flutter_image_compress.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:share_plus/share_plus.dart';

// Phone features of the sender flow, behind interfaces so tests use fakes.

// ---------------------------------------------------------------------------
// Contacts

/// A person picked from the phone's contacts.
@immutable
class PickedContact {
  const PickedContact({required this.name, required this.phones});

  final String name;
  final List<String> phones;
}

sealed class ContactPick {
  const ContactPick();
}

final class ContactPicked extends ContactPick {
  const ContactPicked(this.contact);
  final PickedContact contact;
}

/// The sender closed the picker.
final class ContactPickCancelled extends ContactPick {
  const ContactPickCancelled();
}

/// Access to contacts was refused: type the number, or allow it in Settings.
final class ContactPickDenied extends ContactPick {
  const ContactPickDenied();
}

abstract interface class ContactPicker {
  /// Asks for access to contacts (once), then opens the system picker.
  Future<ContactPick> pick();

  Future<void> openSettings();
}

class DeviceContactPicker implements ContactPicker {
  const DeviceContactPicker();

  @override
  Future<ContactPick> pick() async {
    try {
      final status = await FlutterContacts.permissions.request(
        PermissionType.read,
      );
      if (status != PermissionStatus.granted &&
          status != PermissionStatus.limited) {
        return const ContactPickDenied();
      }
      final contact = await FlutterContacts.native.showPicker(
        properties: {ContactProperty.name, ContactProperty.phone},
      );
      if (contact == null) {
        return const ContactPickCancelled();
      }
      return ContactPicked(
        PickedContact(
          name: contact.displayName ?? '',
          phones: [for (final p in contact.phones) p.number],
        ),
      );
    } on PlatformException {
      return const ContactPickDenied();
    }
  }

  @override
  Future<void> openSettings() => FlutterContacts.permissions.openSettings();
}

final contactPickerProvider = Provider<ContactPicker>(
  (ref) => const DeviceContactPicker(),
);

// ---------------------------------------------------------------------------
// Photos

enum PhotoSource { camera, gallery }

abstract interface class PhotoPicker {
  /// The photo's bytes, or null when the sender closed the camera or gallery.
  Future<Uint8List?> pick(PhotoSource source);
}

class ImagePickerPhotoPicker implements PhotoPicker {
  ImagePickerPhotoPicker([ImagePicker? picker])
    : _picker = picker ?? ImagePicker();

  final ImagePicker _picker;

  @override
  Future<Uint8List?> pick(PhotoSource source) async {
    final file = await _picker.pickImage(
      source: switch (source) {
        PhotoSource.camera => ImageSource.camera,
        PhotoSource.gallery => ImageSource.gallery,
      },
    );
    return file?.readAsBytes();
  }
}

final photoPickerProvider = Provider<PhotoPicker>(
  (ref) => ImagePickerPhotoPicker(),
);

/// Re-encodes a photo as a JPEG at most [shortSide] px on its shorter side,
/// with the EXIF rotation applied and every EXIF tag (location, phone)
/// dropped.
abstract interface class ImageEncoder {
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
    keepExif: false,
  );
}

final imageEncoderProvider = Provider<ImageEncoder>(
  (ref) => const NativeImageEncoder(),
);

/// The photo could not be decoded or made small enough.
class PhotoUnusable implements Exception {
  const PhotoUnusable();
}

/// Uploads stay under 1.5 MB, for slow networks.
const int maxPhotoBytes = 1500 * 1000;

/// Re-encodes [input] as a JPEG under [limit] bytes, smaller each try. Always
/// re-encodes, so no EXIF is uploaded. Throws [PhotoUnusable].
Future<Uint8List> compressPhoto(
  Uint8List input,
  ImageEncoder encoder, {
  int limit = maxPhotoBytes,
}) async {
  const steps = [
    (shortSide: 1280, quality: 80),
    (shortSide: 1024, quality: 70),
    (shortSide: 800, quality: 60),
  ];
  for (final step in steps) {
    final Uint8List out;
    try {
      out = await encoder.jpeg(
        input,
        shortSide: step.shortSide,
        quality: step.quality,
      );
    } on Object {
      throw const PhotoUnusable();
    }
    if (out.isEmpty) {
      throw const PhotoUnusable();
    }
    if (out.lengthInBytes < limit) {
      return out;
    }
  }
  throw const PhotoUnusable();
}

// ---------------------------------------------------------------------------
// Share sheet

abstract interface class Sharer {
  /// Opens the system share sheet with [text]. False if it could not open.
  Future<bool> share(String text);
}

class SystemSharer implements Sharer {
  const SystemSharer();

  @override
  Future<bool> share(String text) async {
    try {
      await SharePlus.instance.share(ShareParams(text: text));
      return true;
    } on Object {
      return false;
    }
  }
}

final sharerProvider = Provider<Sharer>((ref) => const SystemSharer());
