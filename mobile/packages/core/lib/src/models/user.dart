import 'package:freezed_annotation/freezed_annotation.dart';

import 'enums.dart';

part 'user.freezed.dart';
part 'user.g.dart';

/// `AuthUserOut`: the user in sign-in and refresh responses.
@freezed
abstract class AuthUser with _$AuthUser {
  const factory AuthUser({
    required String id,

    /// E.164 (`+2519…`), or null until a Google sign-up verifies a phone.
    required String? phone,

    /// False blocks checkout and courier/merchant submission (`PHONE_REQUIRED`).
    required bool phoneVerified,
    @JsonKey(unknownEnumValue: UserRole.unknown) required UserRole role,
    @JsonKey(unknownEnumValue: UserStatus.unknown) required UserStatus status,
    required String? fullName,
  }) = _AuthUser;

  factory AuthUser.fromJson(Map<String, Object?> json) =>
      _$AuthUserFromJson(json);
}

/// `ProfileOut`: `GET /me` and `PATCH /me`.
@freezed
abstract class UserProfile with _$UserProfile {
  const factory UserProfile({
    required String id,
    required String? phone,
    required bool phoneVerified,
    @JsonKey(unknownEnumValue: UserRole.unknown) required UserRole role,
    @JsonKey(unknownEnumValue: UserStatus.unknown) required UserStatus status,
    required String? fullName,
    required String? email,
    required AppLanguage preferredLanguage,
    required DateTime createdAt,
    required DateTime updatedAt,
  }) = _UserProfile;

  factory UserProfile.fromJson(Map<String, Object?> json) =>
      _$UserProfileFromJson(json);
}

/// `TokenPairOut` / `OtpVerifyOut` / `GoogleLoginOut`.
@freezed
abstract class SignInResult with _$SignInResult {
  const factory SignInResult({
    required String accessToken,
    required int accessTokenExpiresIn,
    required String refreshToken,
    required int refreshTokenExpiresIn,
    required AuthUser user,

    /// Absent on `/auth/refresh`.
    @Default(false) bool isNewUser,
  }) = _SignInResult;

  const SignInResult._();

  factory SignInResult.fromJson(Map<String, Object?> json) =>
      _$SignInResultFromJson(json);

  /// Tokens are never printed, so they can't reach logs or crash reports.
  @override
  String toString() => 'SignInResult(user: ${user.id}, isNewUser: $isNewUser)';
}

/// `OtpRequestOut`.
@freezed
abstract class OtpRequestResult with _$OtpRequestResult {
  const factory OtpRequestResult({
    /// Seconds until the code expires.
    required int expiresIn,

    /// Seconds before another code can be requested.
    required int resendAfter,

    /// The code itself, only from a testing server (`OTP_SHOW_CODE=true`).
    String? testCode,
  }) = _OtpRequestResult;

  factory OtpRequestResult.fromJson(Map<String, Object?> json) =>
      _$OtpRequestResultFromJson(json);
}
