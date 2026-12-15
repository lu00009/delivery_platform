import 'package:dio/dio.dart';

import '../api/interceptors/auth_interceptor.dart';
import '../config/app_config.dart';
import '../errors/app_failure.dart';
import '../models/enums.dart';
import '../models/user.dart';

/// `/auth/*` and `/me` calls. Every method throws [AppFailure] on error.
class AuthApi {
  AuthApi(this._dio);

  final Dio _dio;

  static final Options _anonymous = Options(
    extra: {AuthExtra.authenticate: false},
  );

  /// `POST /auth/otp/request`. Always 200 for a valid number (the server does
  /// not reveal whether it is registered).
  Future<OtpRequestResult> requestLoginOtp(String phoneE164) => _call(
    () => _dio.post<Map<String, Object?>>(
      'auth/otp/request',
      data: {'phone': phoneE164, 'purpose': 'login'},
      options: _anonymous,
    ),
    OtpRequestResult.fromJson,
  );

  /// `POST /auth/otp/verify`.
  Future<SignInResult> verifyLoginOtp({
    required String phoneE164,
    required String code,
    required RoleHint roleHint,
    required String deviceId,
  }) => _call(
    () => _dio.post<Map<String, Object?>>(
      'auth/otp/verify',
      data: {
        'phone': phoneE164,
        'code': code,
        'role_hint': roleHint.apiValue,
        'device_id': deviceId,
      },
      options: _anonymous,
    ),
    SignInResult.fromJson,
  );

  /// `POST /auth/google` with the Google ID token. A new Google user has
  /// `user.phone_verified == false` and must add a phone (`/me/phone/otp/*`).
  Future<SignInResult> googleSignIn({
    required String idToken,
    required RoleHint roleHint,
    required String deviceId,
  }) => _call(
    () => _dio.post<Map<String, Object?>>(
      'auth/google',
      data: {
        'id_token': idToken,
        'role_hint': roleHint.apiValue,
        'device_id': deviceId,
      },
      options: _anonymous,
    ),
    SignInResult.fromJson,
  );

  /// `POST /auth/logout`: revokes the refresh token on the server.
  Future<void> logout(String refreshToken) async {
    try {
      await _dio.post<void>(
        'auth/logout',
        data: {'refresh_token': refreshToken},
      );
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }

  /// `POST /me/phone/otp/request`: code for the phone to add to this account.
  Future<OtpRequestResult> requestAddPhoneOtp(String phoneE164) => _call(
    () => _dio.post<Map<String, Object?>>(
      'me/phone/otp/request',
      data: {'phone': phoneE164},
    ),
    OtpRequestResult.fromJson,
  );

  /// `POST /me/phone/otp/verify`: attaches the phone; returns the updated user.
  Future<AuthUser> verifyAddPhoneOtp({
    required String phoneE164,
    required String code,
  }) => _call(
    () => _dio.post<Map<String, Object?>>(
      'me/phone/otp/verify',
      data: {'phone': phoneE164, 'code': code},
    ),
    AuthUser.fromJson,
  );

  /// `GET /me`.
  Future<UserProfile> me() =>
      _call(() => _dio.get<Map<String, Object?>>('me'), UserProfile.fromJson);

  /// `PATCH /me {preferred_language}`.
  Future<UserProfile> setPreferredLanguage(AppLanguage language) => _call(
    () => _dio.patch<Map<String, Object?>>(
      'me',
      data: {'preferred_language': language.name},
    ),
    UserProfile.fromJson,
  );

  /// `PATCH /me {full_name}`.
  Future<UserProfile> setFullName(String fullName) => _call(
    () => _dio.patch<Map<String, Object?>>('me', data: {'full_name': fullName}),
    UserProfile.fromJson,
  );

  static Future<T> _call<T>(
    Future<Response<Map<String, Object?>>> Function() send,
    T Function(Map<String, Object?>) parse,
  ) async {
    try {
      final response = await send();
      return parse(response.data!);
    } on Object catch (e) {
      throw AppFailure.from(e);
    }
  }
}
