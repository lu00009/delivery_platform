import 'package:dio/dio.dart';

import '../models/enums.dart';
import '../models/merchant_console.dart';
import '../models/page.dart';
import 'api_call.dart';

/// What the merchant app calls: `/merchants/me`, `/merchant/store/*`,
/// `/merchant/orders*`, `/merchants/{id}/catalog/products`,
/// `/merchants/{id}/products/availability` and `/merchant/earnings`.
///
/// [merchantId] may be omitted by someone who works for one merchant only;
/// someone who works for several gets 422 `MERCHANT_ID_REQUIRED` (with
/// `details.merchant_ids`) until they send one. Every method throws
/// `AppFailure` on error.
class MerchantApi {
  MerchantApi(this._dio);

  final Dio _dio;

  /// Largest page the API serves.
  static const maxPageSize = 50;

  /// `GET /merchants/me`. 404 `MERCHANT_NOT_FOUND` when the caller has no
  /// store yet (it is registered in the web portal).
  Future<MerchantMe> me({String? merchantId}) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'merchants/me',
      queryParameters: _merchant(merchantId),
    ),
    MerchantMe.fromJson,
  );

  /// `POST /merchant/store/open` or `/close`. Opening needs an approved
  /// merchant (409 `INVALID_MERCHANT_STATUS`).
  Future<StoreStatus> setStoreOpen({required bool open, String? merchantId}) =>
      callApi(
        () => _dio.post<Map<String, Object?>>(
          open ? 'merchant/store/open' : 'merchant/store/close',
          queryParameters: _merchant(merchantId),
        ),
        StoreStatus.fromJson,
      );

  /// `GET /merchant/orders`: paid orders, newest first, filtered by [status]
  /// and by the Addis Ababa day they were placed on ([day], date part only).
  Future<Paged<MerchantOrderSummary>> orders({
    String? merchantId,
    OrderStatus? status,
    DateTime? day,
    int page = 1,
    int pageSize = maxPageSize,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'merchant/orders',
      queryParameters: {
        ..._merchant(merchantId),
        'status': ?(status == null ? null : orderStatusValue(status)),
        'date': ?(day == null ? null : isoDate(day)),
        'page': page,
        'page_size': pageSize,
      },
    ),
    (json) => Paged.fromJson(
      json,
      (j) => MerchantOrderSummary.fromJson(j! as Map<String, Object?>),
    ),
  );

  /// `GET /merchant/orders/{id}`.
  Future<MerchantOrderDetail> order(String orderId) => callApi(
    () => _dio.get<Map<String, Object?>>('merchant/orders/${_seg(orderId)}'),
    MerchantOrderDetail.fromJson,
  );

  /// `POST /merchant/orders/{id}/accept`, prep time 5 to 120 minutes.
  /// 409 `INVALID_TRANSITION` once it was answered (or timed out).
  Future<MerchantOrderDetail> accept(
    String orderId, {
    required int prepMinutes,
  }) => _move(orderId, 'accept', {'prep_minutes': prepMinutes});

  /// `POST /merchant/orders/{id}/reject`: the customer is refunded. [note]
  /// is required with [RejectReason.other].
  Future<MerchantOrderDetail> reject(
    String orderId, {
    required RejectReason reason,
    String? note,
  }) => _move(orderId, 'reject', {
    'reason_code': rejectReasonValue(reason),
    'note': ?note,
  });

  /// `POST /merchant/orders/{id}/preparing` (from accepted).
  Future<MerchantOrderDetail> markPreparing(String orderId) =>
      _move(orderId, 'preparing', null);

  /// `POST /merchant/orders/{id}/ready` (from preparing).
  Future<MerchantOrderDetail> markReady(String orderId) =>
      _move(orderId, 'ready', null);

  /// `GET /merchants/{id}/catalog/products`: every product, unavailable and
  /// inactive ones included, by section.
  Future<Paged<CatalogProduct>> products(
    String merchantId, {
    int page = 1,
    int pageSize = maxPageSize,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'merchants/${_seg(merchantId)}/catalog/products',
      queryParameters: {'page': page, 'page_size': pageSize},
    ),
    (json) => Paged.fromJson(
      json,
      (j) => CatalogProduct.fromJson(j! as Map<String, Object?>),
    ),
  );

  /// `POST /merchants/{id}/products/availability`: all or nothing.
  Future<void> setAvailability(
    String merchantId, {
    required List<String> productIds,
    required bool available,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'merchants/${_seg(merchantId)}/products/availability',
      data: {'product_ids': productIds, 'is_available': available},
    ),
    (_) {},
  );

  /// `GET /merchant/earnings` for [from] to [to] (Addis Ababa days,
  /// inclusive). Owners only: staff get 403 `FORBIDDEN`.
  Future<MerchantEarnings> earnings({
    required DateTime from,
    required DateTime to,
    String? merchantId,
  }) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'merchant/earnings',
      queryParameters: {
        ..._merchant(merchantId),
        'from': isoDate(from),
        'to': isoDate(to),
      },
    ),
    MerchantEarnings.fromJson,
  );

  Future<MerchantOrderDetail> _move(
    String orderId,
    String action,
    Map<String, Object?>? body,
  ) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'merchant/orders/${_seg(orderId)}/$action',
      data: body,
    ),
    MerchantOrderDetail.fromJson,
  );

  static Map<String, Object?> _merchant(String? merchantId) => {
    'merchant_id': ?merchantId,
  };

  static String _seg(String id) => Uri.encodeComponent(id);

  /// `YYYY-MM-DD` of [day]'s date part.
  static String isoDate(DateTime day) =>
      '${day.year.toString().padLeft(4, '0')}-'
      '${day.month.toString().padLeft(2, '0')}-'
      '${day.day.toString().padLeft(2, '0')}';

  static String orderStatusValue(OrderStatus status) => switch (status) {
    OrderStatus.pendingPayment => 'pending_payment',
    OrderStatus.paymentConfirmed => 'payment_confirmed',
    OrderStatus.accepted => 'accepted',
    OrderStatus.preparing => 'preparing',
    OrderStatus.readyForPickup => 'ready_for_pickup',
    OrderStatus.courierAssigned => 'courier_assigned',
    OrderStatus.pickedUp => 'picked_up',
    OrderStatus.onTheWay => 'on_the_way',
    OrderStatus.delivered => 'delivered',
    OrderStatus.cancelled => 'cancelled',
    OrderStatus.rejected => 'rejected',
    OrderStatus.failed => 'failed',
    OrderStatus.unknown => throw ArgumentError.value(status),
  };

  static String rejectReasonValue(RejectReason reason) => switch (reason) {
    RejectReason.outOfStock => 'OUT_OF_STOCK',
    RejectReason.closing => 'CLOSING',
    RejectReason.tooBusy => 'TOO_BUSY',
    RejectReason.other => 'OTHER',
    RejectReason.unknown => throw ArgumentError.value(reason),
  };
}
