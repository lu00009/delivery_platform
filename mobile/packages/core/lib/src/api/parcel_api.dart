import 'package:dio/dio.dart';

import '../models/page.dart';
import '../models/parcel.dart';
import 'api_call.dart';

/// `/parcels` (customer): AdamaGo Send. Every method throws `AppFailure` on
/// error.
class ParcelApi {
  ParcelApi(this._dio);

  final Dio _dio;

  /// `GET /parcels/config`: whether parcels are on, and the fees and limits
  /// to show before sending.
  Future<ParcelConfig> config() => callApi(
    () => _dio.get<Map<String, Object?>>('parcels/config'),
    ParcelConfig.fromJson,
  );

  /// `POST /parcels/quote`: the price of [size] from [pickup] to [dropoff],
  /// valid for 10 minutes. 403 `PARCELS_DISABLED`; 422 `PICKUP_NOT_SERVED`,
  /// `DROPOFF_NOT_SERVED`, `PARCEL_TOO_FAR`.
  Future<ParcelQuote> quote({
    required ({double latitude, double longitude}) pickup,
    required ({double latitude, double longitude}) dropoff,
    required ParcelSize size,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'parcels/quote',
      data: {
        'pickup': {'latitude': pickup.latitude, 'longitude': pickup.longitude},
        'dropoff': {
          'latitude': dropoff.latitude,
          'longitude': dropoff.longitude,
        },
        'size': size.name,
      },
    ),
    ParcelQuote.fromJson,
  );

  /// `POST /parcels`: the quoted parcel in `pending_payment`. Send one
  /// [idempotencyKey] per attempt and the same one when retrying it, so the
  /// parcel is created once. 409 `QUOTE_EXPIRED` (quote again); 422
  /// `INVALID_PHONE`, `RECIPIENT_IS_SENDER`, `DECLARED_VALUE_TOO_HIGH`,
  /// `PROHIBITED_ITEMS_NOT_CONFIRMED`.
  Future<ParcelDetail> create({
    required String quoteId,
    required ParcelPickupIn pickup,
    required ParcelDropoffIn dropoff,
    required String description,
    required int declaredValueSantim,
    required List<String> photoKeys,
    required bool prohibitedItemsConfirmed,
    required String idempotencyKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'parcels',
      data: {
        'quote_id': quoteId,
        'pickup': pickup.toJson(),
        'dropoff': dropoff.toJson(),
        'description': description,
        'declared_value_santim': declaredValueSantim,
        'photo_keys': photoKeys,
        'prohibited_items_confirmed': prohibitedItemsConfirmed,
      },
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    ParcelDetail.fromJson,
  );

  /// `GET /parcels`: the sender's parcels, newest first.
  Future<Paged<ParcelSummary>> list({int page = 1, int pageSize = 20}) =>
      callApi(
        () => _dio.get<Map<String, Object?>>(
          'parcels',
          queryParameters: {'page': page, 'page_size': pageSize},
        ),
        parcelPageFromJson,
      );

  /// `GET /parcels/{id}`. 404 `PARCEL_NOT_FOUND`.
  Future<ParcelDetail> get(String parcelId) => callApi(
    () => _dio.get<Map<String, Object?>>('parcels/${_seg(parcelId)}'),
    ParcelDetail.fromJson,
  );

  /// `POST /parcels/{id}/cancel`: free while unpaid or searching; once a
  /// courier is assigned the cancellation fee is kept for them. 409
  /// `PARCEL_NOT_CANCELLABLE` once picked up.
  Future<ParcelDetail> cancel(String parcelId, {String? reason}) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'parcels/${_seg(parcelId)}/cancel',
      data: {'reason': ?reason},
    ),
    ParcelDetail.fromJson,
  );

  static String _seg(String id) => Uri.encodeComponent(id);
}

Paged<ParcelSummary> parcelPageFromJson(Map<String, Object?> json) =>
    Paged.fromJson(
      json,
      (j) => ParcelSummary.fromJson(j! as Map<String, Object?>),
    );
