import 'package:dio/dio.dart';

import '../models/checkout.dart';
import '../models/enums.dart';
import 'api_call.dart';

/// `/checkout` (customer with a verified phone). Every method throws
/// `AppFailure` on error.
class CheckoutApi {
  CheckoutApi(this._dio);

  final Dio _dio;

  /// `POST /checkout/quote`: prices the cart for a saved address, valid for
  /// 10 minutes. [promoCode] is matched case-insensitively.
  Future<Quote> quote({required String addressId, String? promoCode}) =>
      callApi(
        () => _dio.post<Map<String, Object?>>(
          'checkout/quote',
          data: {'address_id': addressId, 'promo_code': ?promoCode},
        ),
        Quote.fromJson,
      );

  /// `POST /checkout/place`: one order per merchant, all `pending_payment`.
  /// Send one [idempotencyKey] per attempt (quote and method) and the same
  /// one when retrying it, so an order is never placed twice.
  Future<PlacedCheckout> place({
    required String quoteId,
    required PaymentMethod method,
    required String idempotencyKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'checkout/place',
      data: {'quote_id': quoteId, 'payment_method': paymentMethodValue(method)},
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    PlacedCheckout.fromJson,
  );

  static String paymentMethodValue(PaymentMethod method) => switch (method) {
    PaymentMethod.telebirr => 'telebirr',
    PaymentMethod.cbeBirr => 'cbe_birr',
    PaymentMethod.chapa || PaymentMethod.unknown => 'chapa',
  };
}

/// `/payments` (customer).
class PaymentApi {
  PaymentApi(this._dio);

  final Dio _dio;

  /// After paying, the customer closes the provider's receipt themselves.
  static const _returnTo = 'app';

  /// `POST /payments/initiate`: the provider's checkout URL. An open attempt
  /// is returned again; after a failed one a new attempt starts. Use one
  /// [idempotencyKey] per attempt, the same one when retrying it.
  Future<PaymentSession> initiate({
    required String checkoutGroupId,
    required String idempotencyKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'payments/initiate',
      data: {'checkout_group_id': checkoutGroupId, 'return_to': _returnTo},
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    PaymentSession.fromJson,
  );

  /// `POST /payments/initiate` for a parcel of the caller's in
  /// `pending_payment` (AdamaGo Send). Same rules as [initiate].
  Future<PaymentSession> initiateParcel({
    required String parcelId,
    required String idempotencyKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'payments/initiate',
      data: {'parcel_id': parcelId, 'return_to': _returnTo},
      options: Options(headers: {'Idempotency-Key': idempotencyKey}),
    ),
    PaymentSession.fromJson,
  );

  /// `GET /payments/{id}/status`: the only proof that a payment succeeded.
  Future<PaymentState> status(String paymentId) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'payments/${Uri.encodeComponent(paymentId)}/status',
    ),
    PaymentState.fromJson,
  );
}

/// `/zones` (public).
class ZoneApi {
  ZoneApi(this._dio);

  final Dio _dio;

  /// `GET /zones/check`: whether the platform delivers to this point.
  Future<bool> isServed({
    required double latitude,
    required double longitude,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'zones/check',
      queryParameters: {'lat': latitude, 'lng': longitude},
    ),
    (json) => json['inside'] == true,
  );
}
