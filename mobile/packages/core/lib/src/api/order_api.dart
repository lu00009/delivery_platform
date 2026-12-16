import 'package:dio/dio.dart';

import '../models/enums.dart';
import '../models/order.dart';
import '../models/page.dart';
import 'api_call.dart';

/// `/orders` (customer). Every method throws `AppFailure` on error.
class OrderApi {
  OrderApi(this._dio);

  final Dio _dio;

  /// `GET /orders`: the customer's orders, newest first.
  Future<OrderHistoryPage> list({int page = 1, int pageSize = 20}) => callApi(
    () => _dio.get<Map<String, Object?>>(
      'orders',
      queryParameters: {'page': page, 'page_size': pageSize},
    ),
    orderHistoryFromJson,
  );

  /// `GET /orders/{id}`: the source of truth after any realtime signal.
  Future<OrderDetail> get(String orderId) => callApi(
    () => _dio.get<Map<String, Object?>>('orders/${_seg(orderId)}'),
    OrderDetail.fromJson,
  );

  /// `POST /orders/{id}/cancel`. 409 `INVALID_TRANSITION` once the merchant
  /// has accepted.
  Future<OrderDetail> cancel(String orderId, {required String reason}) =>
      callApi(
        () => _dio.post<Map<String, Object?>>(
          'orders/${_seg(orderId)}/cancel',
          data: {'reason': reason},
        ),
        OrderDetail.fromJson,
      );

  /// `POST /orders/{id}/reviews`: 1 to 5 stars, once per target, within 7
  /// days of delivery. 409 `REVIEW_ALREADY_EXISTS`, `REVIEW_WINDOW_CLOSED`,
  /// `ORDER_NOT_DELIVERED`, `NO_COURIER_TO_REVIEW`.
  Future<void> review(
    String orderId, {
    required ReviewTarget target,
    required int rating,
    String? comment,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'orders/${_seg(orderId)}/reviews',
      data: {'target': target.name, 'rating': rating, 'comment': ?comment},
    ),
    (_) {},
  );

  static String _seg(String id) => Uri.encodeComponent(id);
}

/// `/complaints` (customer, merchant, courier).
class ComplaintApi {
  ComplaintApi(this._dio);

  final Dio _dio;

  /// `POST /complaints`, optionally about one of the caller's orders.
  /// Returns the new complaint's id.
  Future<String> create({
    required ComplaintCategory category,
    required String description,
    String? orderId,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'complaints',
      data: {
        'category': complaintCategoryValue(category),
        'description': description,
        'order_id': ?orderId,
      },
    ),
    (json) => json['id']! as String,
  );

  static String complaintCategoryValue(ComplaintCategory c) => switch (c) {
    ComplaintCategory.lateDelivery => 'late_delivery',
    ComplaintCategory.missingOrWrongItems => 'missing_or_wrong_items',
    ComplaintCategory.quality => 'quality',
    ComplaintCategory.payment => 'payment',
    ComplaintCategory.payout => 'payout',
    ComplaintCategory.behaviour => 'behaviour',
    ComplaintCategory.appProblem => 'app_problem',
    ComplaintCategory.other || ComplaintCategory.unknown => 'other',
  };
}

/// Which app a push token belongs to (`app` of `POST /devices`).
enum DeviceApp { customer, courier, merchant }

/// `platform` of `POST /devices`.
enum DevicePlatform { android, ios, web }

/// `/devices`: this install's FCM push token.
class DeviceApi {
  DeviceApi(this._dio);

  final Dio _dio;

  /// `POST /devices`: after sign-in and whenever the token changes. Upserts
  /// by token, so repeating it is safe.
  Future<void> register({
    required String fcmToken,
    required DevicePlatform platform,
    required DeviceApp app,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'devices',
      data: {'fcm_token': fcmToken, 'platform': platform.name, 'app': app.name},
    ),
    (_) {},
  );

  /// `DELETE /devices`: on sign-out, before `/auth/logout` (it needs the
  /// session). Always 204.
  Future<void> unregister(String fcmToken) => callApiNoContent(
    () => _dio.delete<Object?>('devices', data: {'fcm_token': fcmToken}),
  );
}
