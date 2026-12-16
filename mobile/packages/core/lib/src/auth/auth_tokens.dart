import 'package:flutter/foundation.dart';

/// Access and refresh token pair. Never logged, never sent to crash reports.
@immutable
class AuthTokens {
  const AuthTokens({required this.accessToken, required this.refreshToken});

  /// From a `TokenPairOut` response body.
  factory AuthTokens.fromJson(Map<String, Object?> json) => AuthTokens(
    accessToken: json['access_token']! as String,
    refreshToken: json['refresh_token']! as String,
  );

  final String accessToken;
  final String refreshToken;

  @override
  bool operator ==(Object other) =>
      other is AuthTokens &&
      other.accessToken == accessToken &&
      other.refreshToken == refreshToken;

  @override
  int get hashCode => Object.hash(accessToken, refreshToken);

  @override
  String toString() => 'AuthTokens(<redacted>)';
}
