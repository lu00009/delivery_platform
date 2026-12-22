import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/delivery_models.dart' show ListPage;
import 'parcel_models.dart';

/// The courier's parcels (AdamaGo Send): offers, the parcel in progress and
/// its steps, issues and earnings. Every method throws [AppFailure].
///
/// As with orders, steps are POSTs without an `Idempotency-Key`, so the
/// client never retries them on its own. The server ignores a repeated
/// arrival, and a step the parcel has already passed answers 409, after
/// which the screen reloads the parcel.
class CourierParcelApi {
  CourierParcelApi(this._dio);

  final Dio _dio;

  /// `GET /courier/parcel-offers/current`; null when none is waiting.
  Future<ParcelOffer?> currentOffer() => _call(
    () => _dio.get<Map<String, Object?>>('courier/parcel-offers/current'),
    (json) => switch (json['offer']) {
      final Map<String, Object?> offer => ParcelOffer.fromJson(offer),
      _ => null,
    },
  );

  /// `POST /courier/parcel-offers/{id}/accept`. 409 `OFFER_EXPIRED`,
  /// `ALREADY_ASSIGNED`, `COURIER_BUSY`, `COURIER_NOT_AVAILABLE`.
  Future<CourierParcel> acceptOffer(String offerId) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/parcel-offers/$offerId/accept',
    ),
    CourierParcel.fromJson,
  );

  /// `POST /courier/parcel-offers/{id}/decline` with a short [reason].
  Future<void> declineOffer(String offerId, String reason) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/parcel-offers/$offerId/decline',
      data: {'reason': reason},
    ),
    (_) {},
  );

  /// `GET /courier/parcels/current`; null when there is none (204).
  Future<CourierParcel?> current() async {
    try {
      final r = await _dio.get<Map<String, Object?>>('courier/parcels/current');
      final data = r.data;
      return r.statusCode == 204 || data == null
          ? null
          : CourierParcel.fromJson(data);
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }

  Future<CourierParcel> _step(String id, String step, [Object? body]) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/parcels/$id/$step',
      data: body,
    ),
    CourierParcel.fromJson,
  );

  /// `POST /courier/parcels/{id}/arrived-at-pickup`: the wait starts.
  Future<CourierParcel> arrivedAtPickup(String id) =>
      _step(id, 'arrived-at-pickup');

  /// `POST /courier/parcels/{id}/picked-up` with the sender's code and the
  /// parcel's photo (a confirmed `parcel_courier_photo`). 422
  /// `INVALID_PARCEL_CODE` (`details.attempts_left`); 409
  /// `PARCEL_CODE_LOCKED`.
  Future<CourierParcel> pickedUp(
    String id, {
    required String code,
    required String photoKey,
  }) => _step(id, 'picked-up', {'pickup_code': code, 'photo_key': photoKey});

  /// `POST /courier/parcels/{id}/refuse`: the courier will not carry it.
  Future<CourierParcel> refuse(
    String id, {
    required RefusalReason reason,
    String? photoKey,
  }) => _step(id, 'refuse', {
    'reason': refusalApiValue(reason),
    'photo_key': ?photoKey,
  });

  /// `POST /courier/parcels/{id}/arrived-at-dropoff` (while returning:
  /// back at the sender): the wait starts.
  Future<CourierParcel> arrivedAtDropoff(String id) =>
      _step(id, 'arrived-at-dropoff');

  /// `POST /courier/parcels/{id}/deliver` with the recipient's code (the
  /// sender's return code while returning).
  Future<CourierParcel> deliver(String id, String code) =>
      _step(id, 'deliver', {'delivery_code': code});

  /// `POST /courier/parcels/{id}/issue`. [note] is required with
  /// [ParcelIssueType.other].
  Future<void> reportIssue(
    String id, {
    required ParcelIssueType type,
    String? note,
    String? photoKey,
  }) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/parcels/$id/issue',
      data: {'type': type.apiValue, 'note': ?note, 'photo_key': ?photoKey},
    ),
    (_) {},
  );

  /// `GET /courier/parcel-earnings`: parcel earnings and cancellation fees,
  /// newest first.
  Future<ListPage<ParcelEarning>> earnings({int page = 1}) => _call(
    () => _dio.get<Map<String, Object?>>(
      'courier/parcel-earnings',
      queryParameters: {'page': page},
    ),
    (json) => ListPage.parse(json, ParcelEarning.fromJson),
  );
}

Future<T> _call<T>(
  Future<Response<Map<String, Object?>>> Function() send,
  T Function(Map<String, Object?> json) parse,
) async {
  try {
    final response = await send();
    return parse(response.data ?? const {});
  } on Object catch (e) {
    throw AppFailure.from(e);
  }
}

final courierParcelApiProvider = Provider<CourierParcelApi>(
  (ref) => CourierParcelApi(ref.watch(dioProvider)),
);
