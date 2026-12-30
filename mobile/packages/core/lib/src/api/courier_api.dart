import 'package:dio/dio.dart';

import '../errors/app_failure.dart';
import '../models/courier.dart';
import '../models/enums.dart';
import 'api_call.dart';

/// `/couriers/me` and `/courier/*` for the signed-in courier. Every method
/// throws `AppFailure` on error.
class CourierApi {
  CourierApi(this._dio);

  final Dio _dio;

  /// `GET /couriers/me`; null before the profile exists (404
  /// `COURIER_NOT_FOUND`).
  Future<CourierProfile?> me() async {
    try {
      return await callApi(
        () => _dio.get<Map<String, Object?>>('couriers/me'),
        CourierProfile.fromJson,
      );
    } on ServerFailure catch (f) {
      if (f.code == 'COURIER_NOT_FOUND') {
        return null;
      }
      rethrow;
    }
  }

  /// `POST /couriers/me`: creates the profile in `draft`. 409
  /// `COURIER_ALREADY_EXISTS`; 422 `PLATE_NUMBER_NOT_ALLOWED` /
  /// `INSURANCE_NOT_ALLOWED`.
  Future<CourierProfile> create({
    required String fullName,
    required VehicleType vehicleType,
    String? nationalIdNumber,
    String? plateNumber,
    String? insurancePolicyNumber,
    DateTime? insuranceExpiresOn,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'couriers/me',
      data: {
        'full_name': fullName,
        'vehicle_type': vehicleValue(vehicleType),
        'national_id_number': ?nationalIdNumber,
        'plate_number': ?plateNumber,
        'insurance_policy_number': ?insurancePolicyNumber,
        'insurance_expires_on': ?dateValue(insuranceExpiresOn),
      },
    ),
    CourierProfile.fromJson,
  );

  /// `PATCH /couriers/me` (draft or rejected only). A null
  /// [nationalIdNumber], [plateNumber] or insurance field removes it.
  Future<CourierProfile> update({
    required String fullName,
    required VehicleType vehicleType,
    required String? nationalIdNumber,
    required String? plateNumber,
    String? insurancePolicyNumber,
    DateTime? insuranceExpiresOn,
  }) => callApi(
    () => _dio.patch<Map<String, Object?>>(
      'couriers/me',
      data: {
        'full_name': fullName,
        'vehicle_type': vehicleValue(vehicleType),
        'national_id_number': nationalIdNumber,
        // The server refuses a plate or insurance without a motor vehicle,
        // even null.
        if (vehicleType.isMotor) ...{
          'plate_number': plateNumber,
          'insurance_policy_number': insurancePolicyNumber,
          'insurance_expires_on': dateValue(insuranceExpiresOn),
        },
      },
    ),
    CourierProfile.fromJson,
  );

  /// `POST /couriers/me/documents`: attaches a confirmed `courier_doc`.
  Future<CourierDocument> addDocument({
    required CourierDocumentType type,
    required String objectKey,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'couriers/me/documents',
      data: {'type': documentValue(type), 'object_key': objectKey},
    ),
    CourierDocument.fromJson,
  );

  /// `POST /couriers/me/submit`. 403 `PHONE_REQUIRED`; 422
  /// `COURIER_INCOMPLETE` / `COURIER_DOCUMENTS_REQUIRED` (`details.missing`).
  Future<CourierProfile> submit() => callApi(
    () => _dio.post<Map<String, Object?>>('couriers/me/submit'),
    CourierProfile.fromJson,
  );

  /// `POST /courier/online`. 409 `INVALID_COURIER_STATUS` unless approved.
  Future<CourierShift> goOnline() => callApi(
    () => _dio.post<Map<String, Object?>>('courier/online'),
    CourierShift.fromJson,
  );

  /// `POST /courier/offline`. 409 `ACTIVE_DELIVERY_IN_PROGRESS`.
  Future<CourierShift> goOffline() => callApi(
    () => _dio.post<Map<String, Object?>>('courier/offline'),
    CourierShift.fromJson,
  );

  /// `POST /courier/location`: at most one every 3 s (429 `RATE_LIMITED`).
  /// Never retried by the client: a newer point replaces a failed one.
  Future<LocationReceipt> sendLocation({
    required double latitude,
    required double longitude,
    required double accuracyM,
    required DateTime recordedAt,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'courier/location',
      data: {
        'lat': latitude,
        'lng': longitude,
        'accuracy_m': accuracyM,
        'recorded_at': recordedAt.toUtc().toIso8601String(),
      },
    ),
    LocationReceipt.fromJson,
  );

  /// `GET /courier/deliveries/current`: the active order's id, or null (204).
  Future<String?> currentDeliveryOrderId() async {
    try {
      final r = await _dio.get<Map<String, Object?>>(
        'courier/deliveries/current',
      );
      return r.statusCode == 204 ? null : r.data?['order_id'] as String?;
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }

  /// `GET /courier/earnings` for one local (Addis Ababa) [day].
  Future<CourierEarnings> earningsForDay(DateTime day) {
    final d = _date(day);
    return callApi(
      () => _dio.get<Map<String, Object?>>(
        'courier/earnings',
        queryParameters: {'from': d, 'to': d},
      ),
      CourierEarnings.fromJson,
    );
  }

  static String _date(DateTime d) =>
      '${d.year.toString().padLeft(4, '0')}-'
      '${d.month.toString().padLeft(2, '0')}-'
      '${d.day.toString().padLeft(2, '0')}';

  /// A day as `YYYY-MM-DD`, or null.
  static String? dateValue(DateTime? d) => d == null ? null : _date(d);

  static String vehicleValue(VehicleType v) => switch (v) {
    VehicleType.bicycle => 'bicycle',
    VehicleType.motorbike => 'motorbike',
    VehicleType.car => 'car',
    VehicleType.bajaj => 'bajaj',
    VehicleType.unknown => throw ArgumentError.value(v, 'vehicle type'),
  };

  static String documentValue(CourierDocumentType t) => switch (t) {
    CourierDocumentType.idCard => 'id_card',
    CourierDocumentType.drivingLicense => 'driving_license',
    CourierDocumentType.vehicleRegistration => 'vehicle_registration',
    CourierDocumentType.insurance => 'insurance',
    CourierDocumentType.vehiclePhoto => 'vehicle_photo',
    CourierDocumentType.photo || CourierDocumentType.unknown => 'photo',
  };
}

/// What an upload is for (`purpose` of `POST /uploads/presign`).
enum UploadPurpose {
  courierDoc('courier_doc'),
  deliveryIssuePhoto('delivery_issue_photo'),

  /// A sender's photo of their parcel (AdamaGo Send).
  parcelPhoto('parcel_photo'),

  /// The courier's photo of a parcel at pickup, refusal or an issue.
  parcelCourierPhoto('parcel_courier_photo');

  const UploadPurpose(this.apiValue);
  final String apiValue;
}

/// `/uploads`: presign, PUT to storage, confirm.
class UploadApi {
  /// [storage] sends the PUT to the presigned URL: a plain client, without
  /// the API's base URL, token or retries.
  UploadApi(this._dio, {Dio? storage})
    : _storage =
          storage ??
          Dio(
            BaseOptions(
              connectTimeout: const Duration(seconds: 15),
              // 1.5 MB on a slow 3G link.
              sendTimeout: const Duration(seconds: 90),
              receiveTimeout: const Duration(seconds: 30),
            ),
          );

  final Dio _dio;
  final Dio _storage;

  /// `POST /uploads/presign`. 422 `UNSUPPORTED_FILE_TYPE` / `FILE_TOO_LARGE`.
  Future<PresignedUpload> presign({
    required UploadPurpose purpose,
    required String contentType,
    required int size,
  }) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'uploads/presign',
      data: {
        'purpose': purpose.apiValue,
        'content_type': contentType,
        'size': size,
      },
    ),
    PresignedUpload.fromJson,
  );

  /// PUTs [bytes] to [target]. [onProgress] gets 0..1. Cancel with
  /// [cancelToken].
  Future<void> put(
    PresignedUpload target,
    List<int> bytes, {
    void Function(double progress)? onProgress,
    CancelToken? cancelToken,
  }) async {
    const chunk = 64 * 1024;
    final chunks = [
      for (var i = 0; i < bytes.length; i += chunk)
        bytes.sublist(i, i + chunk > bytes.length ? bytes.length : i + chunk),
    ];
    try {
      await _storage.request<void>(
        target.uploadUrl,
        data: Stream.fromIterable(chunks),
        cancelToken: cancelToken,
        options: Options(
          method: target.method,
          headers: {
            ...target.headers,
            Headers.contentLengthHeader: bytes.length,
          },
        ),
        onSendProgress: onProgress == null
            ? null
            : (sent, total) {
                if (total > 0) {
                  onProgress(sent / total);
                }
              },
      );
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }

  /// `POST /uploads/confirm`. 409 `UPLOAD_NOT_RECEIVED`; 422
  /// `UPLOAD_MISMATCH`.
  Future<void> confirm(String objectKey) => callApi(
    () => _dio.post<Map<String, Object?>>(
      'uploads/confirm',
      data: {'object_key': objectKey},
    ),
    (_) {},
  );
}
