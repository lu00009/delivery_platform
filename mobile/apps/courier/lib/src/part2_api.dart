import 'package:core/core.dart';
import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'delivery/delivery_models.dart';

/// The courier's offers, deliveries, issues, delivery history and payouts
/// (`/courier/offers`, `/courier/orders`, `/courier/deliveries`,
/// `/courier/earnings`, `/courier/payouts`). Every method throws
/// [AppFailure] on error.
///
/// Step calls are POSTs without an `Idempotency-Key`, so the client never
/// retries them on its own: the screen offers the retry, and the server
/// treats a repeated step as a no-op or answers 409 `INVALID_DELIVERY_STEP`,
/// after which the screen reloads the delivery.
class DeliveryApi {
  DeliveryApi(this._dio);

  final Dio _dio;

  /// `GET /courier/offers/current`; null when no offer is waiting.
  Future<Offer?> currentOffer() => _call(
    () => _dio.get<Map<String, Object?>>('courier/offers/current'),
    (json) => switch (json['offer']) {
      final Map<String, Object?> offer => Offer.fromJson(offer),
      _ => null,
    },
  );

  /// `POST /courier/offers/{id}/accept`. 409 `OFFER_EXPIRED`,
  /// `ALREADY_ASSIGNED`, `COURIER_BUSY`, `COURIER_NOT_AVAILABLE`; 404
  /// `OFFER_NOT_FOUND`.
  Future<Delivery> acceptOffer(String offerId) => _call(
    () => _dio.post<Map<String, Object?>>('courier/offers/$offerId/accept'),
    Delivery.fromJson,
  );

  /// `POST /courier/offers/{id}/decline` with a short [reason].
  Future<void> declineOffer(String offerId, String reason) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/offers/$offerId/decline',
      data: {'reason': reason},
    ),
    (_) {},
  );

  /// `GET /courier/deliveries/current`; null when there is none (204).
  Future<Delivery?> currentDelivery() async {
    try {
      final r = await _dio.get<Map<String, Object?>>(
        'courier/deliveries/current',
      );
      final data = r.data;
      return r.statusCode == 204 || data == null
          ? null
          : Delivery.fromJson(data);
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }

  Future<Delivery> _step(String orderId, String step, [Object? body]) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/orders/$orderId/$step',
      data: body,
    ),
    Delivery.fromJson,
  );

  /// `POST /courier/orders/{id}/arrived-at-merchant`.
  Future<Delivery> arrivedAtMerchant(String orderId) =>
      _step(orderId, 'arrived-at-merchant');

  /// `POST /courier/orders/{id}/picked-up`. 409 `ORDER_NOT_READY`.
  Future<Delivery> pickedUp(String orderId) => _step(orderId, 'picked-up');

  /// `POST /courier/orders/{id}/arrived-at-customer`.
  Future<Delivery> arrivedAtCustomer(String orderId) =>
      _step(orderId, 'arrived-at-customer');

  /// `POST /courier/orders/{id}/deliver`. 422 `INVALID_DELIVERY_OTP`
  /// (`details.attempts_left`); 409 `DELIVERY_OTP_LOCKED`.
  Future<Delivery> deliver(String orderId, String code) =>
      _step(orderId, 'deliver', {'otp': code});

  /// `POST /courier/orders/{id}/issue`. [note] is required with
  /// [IssueType.other]; [photoKey] is a confirmed `delivery_issue_photo`.
  Future<void> reportIssue(
    String orderId, {
    required IssueType type,
    String? note,
    String? photoKey,
  }) => _call(
    () => _dio.post<Map<String, Object?>>(
      'courier/orders/$orderId/issue',
      data: {'type': type.apiValue, 'note': ?note, 'photo_key': ?photoKey},
    ),
    (_) {},
  );

  /// `GET /courier/earnings` from [from] to [to] (local days, inclusive).
  Future<EarningsRange> earnings(DateTime from, DateTime to) => _call(
    () => _dio.get<Map<String, Object?>>(
      'courier/earnings',
      queryParameters: {'from': apiDate(from), 'to': apiDate(to)},
    ),
    EarningsRange.fromJson,
  );

  /// `GET /courier/deliveries`: delivered orders, newest first.
  Future<ListPage<PastDelivery>> deliveries({int page = 1}) => _call(
    () => _dio.get<Map<String, Object?>>(
      'courier/deliveries',
      queryParameters: {'page': page},
    ),
    (json) => ListPage.parse(json, PastDelivery.fromJson),
  );

  /// `GET /courier/payouts`: newest first.
  Future<ListPage<Payout>> payouts({int page = 1}) => _call(
    () => _dio.get<Map<String, Object?>>(
      'courier/payouts',
      queryParameters: {'page': page},
    ),
    (json) => ListPage.parse(json, Payout.fromJson),
  );

  /// `GET /couriers/me/payout-account`; null until the courier enters one
  /// (404 `PAYOUT_ACCOUNT_NOT_FOUND`).
  Future<PayoutAccount?> payoutAccount() async {
    try {
      return await _call(
        () => _dio.get<Map<String, Object?>>('couriers/me/payout-account'),
        PayoutAccount.fromJson,
      );
    } on ServerFailure catch (f) {
      if (f.code == 'PAYOUT_ACCOUNT_NOT_FOUND') {
        return null;
      }
      rethrow;
    }
  }

  /// `PUT /couriers/me/payout-account`: enters or replaces it. A bank
  /// account sends [bankName] and [accountNumber], Telebirr
  /// [telebirrPhone]. 422 `INVALID_PHONE`.
  Future<PayoutAccount> putPayoutAccount({
    required PayoutMethod method,
    required String accountHolderName,
    String? bankName,
    String? accountNumber,
    String? telebirrPhone,
  }) => _call(
    () => _dio.put<Map<String, Object?>>(
      'couriers/me/payout-account',
      data: {
        'account_holder_name': accountHolderName,
        if (method == PayoutMethod.telebirr) ...{
          'method': 'telebirr',
          'telebirr_phone': telebirrPhone,
        } else ...{
          'method': 'bank_transfer',
          'bank_name': bankName,
          'account_number': accountNumber,
        },
      },
    ),
    PayoutAccount.fromJson,
  );

  /// `YYYY-MM-DD` of a day at midnight UTC.
  static String apiDate(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-'
      '${d.month.toString().padLeft(2, '0')}-'
      '${d.day.toString().padLeft(2, '0')}';
}

/// Sends a request and parses its JSON object body; any error becomes an
/// [AppFailure] (core's `callApi`, which core does not export).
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

final deliveryApiProvider = Provider<DeliveryApi>(
  (ref) => DeliveryApi(ref.watch(dioProvider)),
);
