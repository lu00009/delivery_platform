import 'dart:typed_data';

import 'package:core/core.dart';
import 'package:courier/src/onboarding/document_upload.dart';
import 'package:courier/src/onboarding/image_pipeline.dart';
import 'package:courier/src/providers.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'support/part1_fakes.dart';

void main() {
  group('compressUnder', () {
    final photo = Uint8List(6 * 1000 * 1000);

    test('returns the first result under 1.5 MB', () async {
      final encoder = FakeEncoder([2000000, 1600000, 1200000]);
      final out = await compressUnder(photo, encoder);
      expect(out.lengthInBytes, 1200000);
      expect(encoder.calls, hasLength(3));
      expect(out.lengthInBytes, lessThan(maxUploadBytes));
    });

    test('re-encodes even a small photo, so no EXIF is uploaded', () async {
      final encoder = FakeEncoder([300000]);
      await compressUnder(Uint8List(400000), encoder);
      expect(encoder.calls, hasLength(1));
    });

    test('gives up after the smallest step', () async {
      final encoder = FakeEncoder([2000000]);
      await expectLater(
        compressUnder(photo, encoder),
        throwsA(isA<ImageTooLarge>()),
      );
      expect(encoder.calls, hasLength(compressionSteps.length));
    });

    test('an encoder error means the photo is unreadable', () async {
      await expectLater(
        compressUnder(photo, FakeEncoder([0])),
        throwsA(isA<ImageUnreadable>()),
      );
    });
  });

  group('DocumentUploadController', () {
    late FakeCourierApi api;
    late FakeUploadApi uploads;
    late ProviderContainer container;
    const type = CourierDocumentType.idCard;

    setUp(() async {
      api = FakeCourierApi(courierProfile(status: CourierStatus.draft));
      uploads = FakeUploadApi();
      container = ProviderContainer(
        overrides: await courierOverrides(
          api: api,
          uploads: uploads,
          encoder: FakeEncoder([900000]),
        ),
      );
      addTearDown(container.dispose);
      // Keep the autoDispose providers alive.
      container
        ..listen(documentUploadProvider(type), (_, _) {})
        ..listen(courierProfileProvider, (_, _) {});
      await container.read(courierProfileProvider.future);
    });

    test('compresses, presigns, uploads, confirms and attaches', () async {
      final phases = <UploadPhase>[];
      container.listen(
        documentUploadProvider(type),
        (_, s) => phases.add(s.phase),
      );
      await container
          .read(documentUploadProvider(type).notifier)
          .pickAndUpload(PhotoSource.camera);

      expect(uploads.putSizes, [900000]);
      expect(uploads.confirmed, ['courier_doc/key1.jpg']);
      expect(api.calls, contains('addDocument:idCard:courier_doc/key1.jpg'));
      expect(
        container.read(documentUploadProvider(type)).phase,
        UploadPhase.done,
      );
      expect(
        phases,
        containsAllInOrder([
          UploadPhase.compressing,
          UploadPhase.uploading,
          UploadPhase.attaching,
          UploadPhase.done,
        ]),
      );
      expect(
        container.read(courierProfileProvider).value!.uploadedTypes,
        contains(type),
      );
    });

    test('a failed upload can be retried with the same photo and a new '
        'presigned URL', () async {
      uploads.failPutTimes = 1;
      final controller = container.read(documentUploadProvider(type).notifier);
      await controller.pickAndUpload(PhotoSource.gallery);

      final failed = container.read(documentUploadProvider(type));
      expect(failed.phase, UploadPhase.failed);
      expect(failed.canRetry, isTrue);
      expect(
        (failed.error! as UploadRequestError).failure,
        isA<NoConnectionFailure>(),
      );

      await controller.retry();
      expect(
        container.read(documentUploadProvider(type)).phase,
        UploadPhase.done,
      );
      expect(uploads.presigns, 2);
      expect(uploads.putSizes, [900000, 900000]);
    });

    test(
      'a photo that cannot get under the limit asks for another one',
      () async {
        container.dispose();
        container = ProviderContainer(
          overrides: await courierOverrides(
            api: api,
            uploads: uploads,
            encoder: FakeEncoder([3000000]),
          ),
        );
        container.listen(documentUploadProvider(type), (_, _) {});
        await container
            .read(documentUploadProvider(type).notifier)
            .pickAndUpload(PhotoSource.camera);
        final s = container.read(documentUploadProvider(type));
        expect(s.phase, UploadPhase.failed);
        expect(s.canRetry, isFalse);
        expect((s.error! as UploadPhotoError).tooLarge, isTrue);
        expect(uploads.presigns, 0);
      },
    );

    test('closing the camera uploads nothing', () async {
      final picker = FakePhotoPicker()..photo = null;
      container.dispose();
      container = ProviderContainer(
        overrides: await courierOverrides(
          api: api,
          uploads: uploads,
          picker: picker,
        ),
      );
      container.listen(documentUploadProvider(type), (_, _) {});
      await container
          .read(documentUploadProvider(type).notifier)
          .pickAndUpload(PhotoSource.camera);
      expect(
        container.read(documentUploadProvider(type)).phase,
        UploadPhase.idle,
      );
      expect(uploads.presigns, 0);
    });
  });

  test('addisToday is the Addis Ababa date (UTC+3)', () {
    expect(
      addisToday(DateTime.utc(2026, 12, 15, 21, 30)),
      DateTime.utc(2026, 12, 16),
    );
    expect(
      addisToday(DateTime.utc(2026, 12, 15, 20, 59)),
      DateTime.utc(2026, 12, 15),
    );
  });
}
