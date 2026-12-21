import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:uuid/uuid.dart';

import '../../location/delivery_location.dart';
import '../../payment/pending_payment.dart';
import '../../providers.dart';
import '../device_services.dart';
import '../parcel_providers.dart';

/// The four steps of the sender flow.
enum SendStep { pickup, dropoff, item, review }

/// Same limits as the API (`parcels/models.py`).
abstract final class ParcelLimits {
  static const addressText = 500;
  static const landmark = 200;
  static const instructions = 500;
  static const name = 100;
  static const description = 200;
  static const photos = 3;
}

/// What a field is missing. The screen turns these into words.
enum FieldError {
  required,
  invalidPhone,
  recipientIsSender,
  tooHigh,
  uploading,
}

/// Where the pickup point comes from.
sealed class PickupPoint {
  const PickupPoint(this.point);
  final GeoPoint point;
}

/// The app's delivery location (GPS, a map pin or a saved address).
final class CurrentPickup extends PickupPoint {
  const CurrentPickup(super.point);
}

final class SavedPickup extends PickupPoint {
  SavedPickup(this.address)
    : super(GeoPoint(address.latitude, address.longitude));

  final Address address;
}

final class MapPickup extends PickupPoint {
  const MapPickup(super.point);
}

/// One photo of the parcel: uploaded as soon as it is chosen.
@immutable
class PhotoSlot {
  const PhotoSlot({
    required this.id,
    required this.bytes,
    this.objectKey,
    this.failed = false,
  });

  final int id;
  final Uint8List bytes;

  /// Set once uploaded and confirmed.
  final String? objectKey;
  final bool failed;

  bool get uploading => objectKey == null && !failed;
}

@immutable
class SendState {
  const SendState({
    this.step = SendStep.pickup,
    this.pickupPoint,
    this.pickupAddress = '',
    this.pickupLandmark = '',
    this.pickupInstructions = '',
    this.pickupName = '',
    this.pickupPhone = '',
    this.dropoffPoint,
    this.dropoffAddress = '',
    this.dropoffLandmark = '',
    this.dropoffInstructions = '',
    this.recipientName = '',
    this.recipientPhone = '',
    this.size,
    this.description = '',
    this.photos = const [],
    this.declaredValue = '',
    this.prohibitedConfirmed = false,
    this.attempted = const {},
    this.quote,
    this.quoting = false,
    this.quoteFailure,
    this.paying = false,
    this.payFailure,
    this.priceChanged = false,
    this.created,
  });

  final SendStep step;

  final PickupPoint? pickupPoint;
  final String pickupAddress;
  final String pickupLandmark;
  final String pickupInstructions;
  final String pickupName;
  final String pickupPhone;

  final GeoPoint? dropoffPoint;
  final String dropoffAddress;
  final String dropoffLandmark;
  final String dropoffInstructions;
  final String recipientName;
  final String recipientPhone;

  final ParcelSize? size;
  final String description;
  final List<PhotoSlot> photos;

  /// Birr, as typed.
  final String declaredValue;
  final bool prohibitedConfirmed;

  /// Steps whose Next was tapped: their errors show from then on.
  final Set<SendStep> attempted;

  final ParcelQuote? quote;
  final bool quoting;
  final AppFailure? quoteFailure;
  final bool paying;
  final AppFailure? payFailure;

  /// A new quote has another total: the sender looks at it before paying.
  final bool priceChanged;

  /// The parcel exists (unpaid): nothing can change any more.
  final ParcelDetail? created;

  bool get locked => created != null;

  SendState copyWith({
    SendStep? step,
    ValueGetter<PickupPoint?>? pickupPoint,
    String? pickupAddress,
    String? pickupLandmark,
    String? pickupInstructions,
    String? pickupName,
    String? pickupPhone,
    ValueGetter<GeoPoint?>? dropoffPoint,
    String? dropoffAddress,
    String? dropoffLandmark,
    String? dropoffInstructions,
    String? recipientName,
    String? recipientPhone,
    ValueGetter<ParcelSize?>? size,
    String? description,
    List<PhotoSlot>? photos,
    String? declaredValue,
    bool? prohibitedConfirmed,
    Set<SendStep>? attempted,
    ValueGetter<ParcelQuote?>? quote,
    bool? quoting,
    ValueGetter<AppFailure?>? quoteFailure,
    bool? paying,
    ValueGetter<AppFailure?>? payFailure,
    bool? priceChanged,
    ValueGetter<ParcelDetail?>? created,
  }) => SendState(
    step: step ?? this.step,
    pickupPoint: pickupPoint == null ? this.pickupPoint : pickupPoint(),
    pickupAddress: pickupAddress ?? this.pickupAddress,
    pickupLandmark: pickupLandmark ?? this.pickupLandmark,
    pickupInstructions: pickupInstructions ?? this.pickupInstructions,
    pickupName: pickupName ?? this.pickupName,
    pickupPhone: pickupPhone ?? this.pickupPhone,
    dropoffPoint: dropoffPoint == null ? this.dropoffPoint : dropoffPoint(),
    dropoffAddress: dropoffAddress ?? this.dropoffAddress,
    dropoffLandmark: dropoffLandmark ?? this.dropoffLandmark,
    dropoffInstructions: dropoffInstructions ?? this.dropoffInstructions,
    recipientName: recipientName ?? this.recipientName,
    recipientPhone: recipientPhone ?? this.recipientPhone,
    size: size == null ? this.size : size(),
    description: description ?? this.description,
    photos: photos ?? this.photos,
    declaredValue: declaredValue ?? this.declaredValue,
    prohibitedConfirmed: prohibitedConfirmed ?? this.prohibitedConfirmed,
    attempted: attempted ?? this.attempted,
    quote: quote == null ? this.quote : quote(),
    quoting: quoting ?? this.quoting,
    quoteFailure: quoteFailure == null ? this.quoteFailure : quoteFailure(),
    paying: paying ?? this.paying,
    payFailure: payFailure == null ? this.payFailure : payFailure(),
    priceChanged: priceChanged ?? this.priceChanged,
    created: created == null ? this.created : created(),
  );
}

// ---------------------------------------------------------------------------
// Validation (pure, so the screen and tests share it)

/// The pickup step's errors by field: `point`, `address`, `name`, `phone`.
Map<String, FieldError> pickupErrors(SendState s) => {
  if (s.pickupPoint == null) 'point': FieldError.required,
  if (s.pickupAddress.trim().isEmpty) 'address': FieldError.required,
  if (s.pickupName.trim().isEmpty) 'name': FieldError.required,
  ...?_phoneError('phone', s.pickupPhone),
};

/// The drop-off step's errors: `point`, `address`, `landmark`, `name`,
/// `phone`. [senderPhone] is the signed-in sender's own number.
Map<String, FieldError> dropoffErrors(SendState s, {String? senderPhone}) {
  final phone = _phoneError('phone', s.recipientPhone);
  final own =
      senderPhone != null &&
      phone == null &&
      EthiopianPhone.normalize(s.recipientPhone) ==
          EthiopianPhone.normalize(senderPhone);
  return {
    if (s.dropoffPoint == null) 'point': FieldError.required,
    if (s.dropoffAddress.trim().isEmpty) 'address': FieldError.required,
    if (s.dropoffLandmark.trim().isEmpty) 'landmark': FieldError.required,
    if (s.recipientName.trim().isEmpty) 'name': FieldError.required,
    ...?phone,
    if (own) 'phone': FieldError.recipientIsSender,
  };
}

/// The item step's errors: `size`, `description`, `photos`, `value`,
/// `prohibited`. [maxDeclared] is the API's limit, if known.
Map<String, FieldError> itemErrors(SendState s, {Money? maxDeclared}) {
  final value = parseBirr(s.declaredValue);
  return {
    if (s.size == null) 'size': FieldError.required,
    if (s.description.trim().isEmpty) 'description': FieldError.required,
    if (s.photos.any((p) => p.uploading)) 'photos': FieldError.uploading,
    if (value == null)
      'value': FieldError.required
    else if (maxDeclared != null && value.santim > maxDeclared.santim)
      'value': FieldError.tooHigh,
    if (!s.prohibitedConfirmed) 'prohibited': FieldError.required,
  };
}

Map<String, FieldError>? _phoneError(String field, String raw) =>
    switch (validatePhone(raw)) {
      PhoneError.empty => {field: FieldError.required},
      PhoneError.invalid => {field: FieldError.invalidPhone},
      null => null,
    };

/// Birr as typed ("1500", "1,500", "12.50") in santim; null if not a
/// non-negative amount with at most 2 decimals.
Money? parseBirr(String raw) {
  final compact = raw.replaceAll(RegExp(r'[\s,]'), '');
  final match = RegExp(r'^(\d{1,9})(?:\.(\d{1,2}))?$').firstMatch(compact);
  if (match == null) {
    return null;
  }
  final birr = int.parse(match.group(1)!);
  final cents = (match.group(2) ?? '').padRight(2, '0');
  return Money(birr * 100 + int.parse(cents));
}

// ---------------------------------------------------------------------------

final sendControllerProvider =
    NotifierProvider.autoDispose<SendController, SendState>(SendController.new);

/// The sender flow: draft → quote → `POST /parcels` → payment.
///
/// - `POST /parcels` gets one Idempotency-Key per attempt (quote and draft),
///   reused when Pay is tapped again after a failure, so the parcel is
///   created once. `QUOTE_EXPIRED` quotes again: the same total continues,
///   another one stops for the sender to look at.
/// - Once created, Pay only starts the payment again, with one key per
///   parcel reused on every retry (`POST /payments/initiate`).
class SendController extends Notifier<SendState> {
  static const _uuid = Uuid();

  int _quoteRun = 0;
  int _photoIds = 0;
  String? _createKey;
  Object? _createKeyFor;
  String? _payKey;
  final Map<int, CancelToken> _uploads = {};

  @override
  SendState build() {
    ref.onDispose(() {
      for (final t in _uploads.values) {
        t.cancel();
      }
    });
    // The session may still be restoring: fill the sender in when it is.
    ref.listen(sessionProvider, (_, next) {
      if (next is SignedIn) {
        _defaultContact(next.user);
      }
    });
    final session = ref.read(sessionProvider);
    final user = session is SignedIn ? session.user : null;
    final location = ref.read(deliveryLocationProvider);
    final phone = user?.phone;
    return SendState(
      pickupPoint: location == null ? null : CurrentPickup(location.point),
      pickupAddress: location?.addressText ?? '',
      pickupName: user?.fullName ?? '',
      pickupPhone: phone == null ? '' : EthiopianPhone.format(phone),
    );
  }

  /// The sender as the pickup contact, where nothing was typed yet.
  void _defaultContact(AuthUser user) {
    final phone = user.phone;
    state = state.copyWith(
      pickupName: state.pickupName.isEmpty ? user.fullName : null,
      pickupPhone: state.pickupPhone.isEmpty && phone != null
          ? EthiopianPhone.format(phone)
          : null,
    );
  }

  String? get senderPhone {
    final session = ref.read(sessionProvider);
    return session is SignedIn ? session.user.phone : null;
  }

  // -- Navigation ----------------------------------------------------------

  /// Errors of [step] (all of them, shown or not).
  Map<String, FieldError> errorsOf(SendStep step) => switch (step) {
    SendStep.pickup => pickupErrors(state),
    SendStep.dropoff => dropoffErrors(state, senderPhone: senderPhone),
    SendStep.item => itemErrors(
      state,
      maxDeclared: ref.read(parcelConfigMaxDeclaredProvider),
    ),
    SendStep.review => const {},
  };

  /// Goes to the next step if this one is complete; otherwise shows its
  /// errors. Returns whether it moved.
  bool next() {
    final step = state.step;
    state = state.copyWith(attempted: {...state.attempted, step});
    if (errorsOf(step).isNotEmpty || step == SendStep.review) {
      return false;
    }
    final to = SendStep.values[step.index + 1];
    state = state.copyWith(step: to);
    if (to == SendStep.review) {
      unawaited(quote());
    }
    return true;
  }

  /// One step back; false on the first step (the screen then leaves).
  bool back() {
    if (state.step == SendStep.pickup || state.locked) {
      return false;
    }
    state = state.copyWith(step: SendStep.values[state.step.index - 1]);
    return true;
  }

  /// From the review: edit an earlier step.
  void goTo(SendStep step) {
    if (!state.locked && step.index < state.step.index) {
      state = state.copyWith(step: step);
    }
  }

  // -- Pickup ----------------------------------------------------------------

  void choosePickup(PickupPoint point) {
    if (state.locked) {
      return;
    }
    state = switch (point) {
      SavedPickup(:final address) => state.copyWith(
        pickupPoint: () => point,
        pickupAddress: address.addressText,
        pickupLandmark: address.landmark ?? '',
        pickupInstructions: address.instructions ?? '',
      ),
      CurrentPickup() ||
      MapPickup() => state.copyWith(pickupPoint: () => point),
    };
    _invalidateQuote();
  }

  void setPickup({
    String? address,
    String? landmark,
    String? instructions,
    String? name,
    String? phone,
  }) {
    if (state.locked) {
      return;
    }
    state = state.copyWith(
      pickupAddress: address,
      pickupLandmark: landmark,
      pickupInstructions: instructions,
      pickupName: name,
      pickupPhone: phone,
    );
  }

  // -- Drop-off --------------------------------------------------------------

  void setDropoffPoint(GeoPoint point) {
    if (state.locked) {
      return;
    }
    state = state.copyWith(dropoffPoint: () => point);
    _invalidateQuote();
  }

  void setDropoff({
    String? address,
    String? landmark,
    String? instructions,
    String? name,
    String? phone,
  }) {
    if (state.locked) {
      return;
    }
    state = state.copyWith(
      dropoffAddress: address,
      dropoffLandmark: landmark,
      dropoffInstructions: instructions,
      recipientName: name,
      recipientPhone: phone,
    );
  }

  // -- Item ------------------------------------------------------------------

  void setSize(ParcelSize size) {
    if (state.locked) {
      return;
    }
    state = state.copyWith(size: () => size);
    _invalidateQuote();
  }

  void setItem({
    String? description,
    String? declaredValue,
    bool? prohibitedConfirmed,
  }) {
    if (state.locked) {
      return;
    }
    state = state.copyWith(
      description: description,
      declaredValue: declaredValue,
      prohibitedConfirmed: prohibitedConfirmed,
    );
  }

  /// Compresses and uploads a photo. Throws [PhotoUnusable] if it cannot be
  /// used (nothing is added then).
  Future<void> addPhoto(Uint8List picked) async {
    if (state.locked || state.photos.length >= ParcelLimits.photos) {
      return;
    }
    final bytes = await compressPhoto(picked, ref.read(imageEncoderProvider));
    if (!ref.mounted) {
      return;
    }
    final slot = PhotoSlot(id: ++_photoIds, bytes: bytes);
    state = state.copyWith(photos: [...state.photos, slot]);
    await _upload(slot);
  }

  Future<void> retryPhoto(int id) async {
    final slot = state.photos.where((p) => p.id == id).firstOrNull;
    if (slot == null || !slot.failed) {
      return;
    }
    _replacePhoto(PhotoSlot(id: slot.id, bytes: slot.bytes));
    await _upload(slot);
  }

  void removePhoto(int id) {
    if (state.locked) {
      return;
    }
    _uploads.remove(id)?.cancel();
    state = state.copyWith(
      photos: state.photos.where((p) => p.id != id).toList(),
    );
  }

  Future<void> _upload(PhotoSlot slot) async {
    final api = ref.read(uploadApiProvider);
    final cancel = _uploads[slot.id] = CancelToken();
    try {
      final target = await api.presign(
        purpose: UploadPurpose.parcelPhoto,
        contentType: 'image/jpeg',
        size: slot.bytes.lengthInBytes,
      );
      await api.put(target, slot.bytes, cancelToken: cancel);
      await api.confirm(target.objectKey);
      if (ref.mounted) {
        _replacePhoto(
          PhotoSlot(
            id: slot.id,
            bytes: slot.bytes,
            objectKey: target.objectKey,
          ),
        );
      }
    } on AppFailure catch (f) {
      if (ref.mounted && f is! CancelledFailure) {
        _replacePhoto(PhotoSlot(id: slot.id, bytes: slot.bytes, failed: true));
      }
    } finally {
      _uploads.remove(slot.id);
    }
  }

  void _replacePhoto(PhotoSlot slot) {
    state = state.copyWith(
      photos: [for (final p in state.photos) p.id == slot.id ? slot : p],
    );
  }

  // -- Quote and pay ---------------------------------------------------------

  void _invalidateQuote() {
    if (state.quote != null || state.quoteFailure != null) {
      state = state.copyWith(quote: () => null, quoteFailure: () => null);
    }
  }

  /// `POST /parcels/quote` for the draft. Returns the quote, or null when it
  /// failed (shown) or a newer request replaced it.
  Future<ParcelQuote?> quote() async {
    final pickup = state.pickupPoint?.point;
    final dropoff = state.dropoffPoint;
    final size = state.size;
    if (pickup == null || dropoff == null || size == null) {
      return null;
    }
    final run = ++_quoteRun;
    state = state.copyWith(quoting: true, quoteFailure: () => null);
    try {
      final quote = await ref
          .read(parcelApiProvider)
          .quote(
            pickup: (latitude: pickup.latitude, longitude: pickup.longitude),
            dropoff: (latitude: dropoff.latitude, longitude: dropoff.longitude),
            size: size,
          );
      if (!ref.mounted || run != _quoteRun) {
        return null;
      }
      state = state.copyWith(quoting: false, quote: () => quote);
      return quote;
    } on AppFailure catch (f) {
      if (ref.mounted && run == _quoteRun) {
        state = state.copyWith(
          quoting: false,
          quote: () => null,
          quoteFailure: () => f,
        );
      }
      return null;
    }
  }

  /// Creates the parcel (once) and starts its payment. Returns the payment
  /// to open, or null when the sender must look at the screen again.
  Future<PaymentSession?> pay() async {
    if (state.paying || state.quoting) {
      return null;
    }
    state = state.copyWith(
      paying: true,
      payFailure: () => null,
      priceChanged: false,
    );
    try {
      var parcel = state.created;
      if (parcel == null) {
        final quote = await _freshQuote();
        if (quote == null) {
          return null;
        }
        parcel = await _create(quote, renewOnExpiry: true);
        if (parcel == null) {
          return null;
        }
      }
      final session = await ref
          .read(paymentApiProvider)
          .initiateParcel(
            parcelId: parcel.id,
            idempotencyKey: _payKey ??= _uuid.v4(),
          );
      await ref
          .read(pendingPaymentProvider.notifier)
          .save(session, ref.read(clockProvider)());
      return session;
    } on AppFailure catch (f) {
      if (ref.mounted && f is! CancelledFailure) {
        state = state.copyWith(payFailure: () => f);
      }
      return null;
    } finally {
      if (ref.mounted) {
        state = state.copyWith(paying: false);
      }
    }
  }

  /// The quote on screen if still valid, else a new one with the same total
  /// (another total stops for review).
  Future<ParcelQuote?> _freshQuote() async {
    final shown = state.quote;
    final now = ref.read(clockProvider)();
    if (shown != null && shown.expiresAt.isAfter(now)) {
      return shown;
    }
    final fresh = await quote();
    if (fresh == null) {
      return null;
    }
    if (shown != null && fresh.totalSantim != shown.totalSantim) {
      state = state.copyWith(priceChanged: true);
      return null;
    }
    return fresh;
  }

  Future<ParcelDetail?> _create(
    ParcelQuote q, {
    required bool renewOnExpiry,
  }) async {
    final s = state;
    final pickupIn = ParcelPickupIn(
      addressText: s.pickupAddress.trim(),
      landmark: _orNull(s.pickupLandmark),
      instructions: _orNull(s.pickupInstructions),
      contactName: s.pickupName.trim(),
      contactPhone: EthiopianPhone.normalize(s.pickupPhone) ?? s.pickupPhone,
    );
    final dropoffIn = ParcelDropoffIn(
      addressText: s.dropoffAddress.trim(),
      landmark: _orNull(s.dropoffLandmark),
      instructions: _orNull(s.dropoffInstructions),
      recipientName: s.recipientName.trim(),
      recipientPhone:
          EthiopianPhone.normalize(s.recipientPhone) ?? s.recipientPhone,
    );
    final photoKeys = [for (final p in s.photos) ?p.objectKey];
    final declared = parseBirr(s.declaredValue)?.santim ?? 0;
    final description = s.description.trim();
    // Same quote and same details: the same attempt, the same key.
    final attempt = Object.hashAll([
      q.quoteId,
      pickupIn.toJson().toString(),
      dropoffIn.toJson().toString(),
      description,
      declared,
      ...photoKeys,
    ]);
    if (attempt != _createKeyFor) {
      _createKey = _uuid.v4();
      _createKeyFor = attempt;
    }
    try {
      final parcel = await ref
          .read(parcelApiProvider)
          .create(
            quoteId: q.quoteId,
            pickup: pickupIn,
            dropoff: dropoffIn,
            description: description,
            declaredValueSantim: declared,
            photoKeys: photoKeys,
            prohibitedItemsConfirmed: s.prohibitedConfirmed,
            idempotencyKey: _createKey!,
          );
      if (ref.mounted) {
        state = state.copyWith(created: () => parcel);
      }
      return parcel;
    } on ServerFailure catch (f) {
      if (f.code != 'QUOTE_EXPIRED') {
        rethrow;
      }
      final fresh = await quote();
      if (fresh == null || !ref.mounted) {
        return null;
      }
      if (renewOnExpiry && fresh.totalSantim == q.totalSantim) {
        return _create(fresh, renewOnExpiry: false);
      }
      state = state.copyWith(priceChanged: true);
      return null;
    }
  }

  static String? _orNull(String s) => s.trim().isEmpty ? null : s.trim();
}

/// The declared-value limit from the parcel config, once loaded.
final parcelConfigMaxDeclaredProvider = Provider.autoDispose<Money?>((ref) {
  final config = ref.watch(parcelConfigProvider).value;
  return config == null || config.maxDeclaredValueSantim <= 0
      ? null
      : config.maxDeclaredValue;
});
