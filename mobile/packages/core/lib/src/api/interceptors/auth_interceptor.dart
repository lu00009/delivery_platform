import 'dart:async';

import 'package:dio/dio.dart';

import '../../auth/auth_tokens.dart';
import '../../auth/token_store.dart';
import '../../errors/app_failure.dart';

/// Exchanges a refresh token for a new pair (`POST /auth/refresh`). Must not
/// go through [AuthInterceptor] itself.
typedef RefreshTokens = Future<AuthTokens> Function(String refreshToken);

/// Request option `extra` keys.
abstract final class AuthExtra {
  /// Set to `false` on calls that must not carry the access token.
  static const String authenticate = 'auth.authenticate';

  /// Set on the replay of a request after a refresh, so it is replayed once.
  static const String replayed = 'auth.replayed';

  /// The access token the request was sent with.
  static const String sentToken = 'auth.sentToken';
}

/// Adds `Authorization: Bearer <access>` and refreshes the session on 401.
///
/// **Single flight.** At most one refresh runs at a time. Requests that start
/// while a refresh is running wait for it, then go out with the new token.
/// Requests that fail with 401 while it runs wait for the same refresh and are
/// replayed once. If the refresh fails with a 401 (refresh token expired,
/// revoked or reused), the tokens are cleared, [onSessionExpired] runs once,
/// and every waiting request fails with [SessionExpiredFailure]. A refresh
/// that fails for another reason (offline, 5xx) keeps the session and fails
/// the waiting requests with that error, so a flaky network does not log the
/// user out.
class AuthInterceptor extends Interceptor {
  AuthInterceptor({
    required TokenStore tokenStore,
    required this._refresh,
    required this._dio,
    required this._onSessionExpired,
  }) : _store = tokenStore;

  final TokenStore _store;
  final RefreshTokens _refresh;
  final Dio _dio;
  final void Function() _onSessionExpired;

  /// The refresh in progress, if any. Completes with the new access token.
  Future<String>? _refreshing;

  /// Number of refresh calls made (for tests and diagnostics).
  int refreshCount = 0;

  @override
  Future<void> onRequest(
    RequestOptions options,
    RequestInterceptorHandler handler,
  ) async {
    if (options.extra[AuthExtra.authenticate] == false) {
      return handler.next(options);
    }
    final pending = _refreshing;
    if (pending != null) {
      try {
        await pending;
      } on Object catch (e) {
        return handler.reject(_asDio(options, e), true);
      }
    }
    final tokens = await _store.read();
    if (tokens != null) {
      options.headers['Authorization'] = 'Bearer ${tokens.accessToken}';
      options.extra[AuthExtra.sentToken] = tokens.accessToken;
    }
    handler.next(options);
  }

  @override
  Future<void> onError(
    DioException err,
    ErrorInterceptorHandler handler,
  ) async {
    final options = err.requestOptions;
    if (err.response?.statusCode != 401 ||
        options.extra[AuthExtra.authenticate] == false ||
        options.extra[AuthExtra.replayed] == true) {
      return handler.next(err);
    }
    final sentToken = options.extra[AuthExtra.sentToken] as String?;
    if (sentToken == null) {
      // Not signed in: a 401 is the real answer.
      return handler.next(err);
    }

    try {
      final current = await _store.read();
      // Someone else refreshed after this request left: just replay it.
      final String token;
      if (current != null && current.accessToken != sentToken) {
        token = current.accessToken;
      } else {
        token = await _refreshOnce();
      }
      final replay = options.copyWith(
        headers: {...options.headers, 'Authorization': 'Bearer $token'},
        extra: {
          ...options.extra,
          AuthExtra.replayed: true,
          AuthExtra.sentToken: token,
        },
      );
      final response = await _dio.fetch<Object?>(replay);
      return handler.resolve(response);
    } on DioException catch (e) {
      return handler.next(e);
    } on Object catch (e) {
      return handler.next(_asDio(options, e));
    }
  }

  /// Starts a refresh, or joins the one in progress.
  Future<String> _refreshOnce() {
    return _refreshing ??= _doRefresh().whenComplete(() => _refreshing = null);
  }

  Future<String> _doRefresh() async {
    final tokens = await _store.read();
    if (tokens == null) {
      throw const SessionExpiredFailure();
    }
    refreshCount++;
    try {
      final fresh = await _refresh(tokens.refreshToken);
      await _store.write(fresh);
      return fresh.accessToken;
    } on Object catch (e) {
      final failure = AppFailure.from(e);
      final expired =
          failure is SessionExpiredFailure ||
          (failure is ServerFailure &&
              (failure.statusCode == 401 || failure.statusCode == 403));
      if (!expired) {
        throw failure;
      }
      await _store.clear();
      _onSessionExpired();
      throw const SessionExpiredFailure();
    }
  }

  static DioException _asDio(RequestOptions options, Object error) {
    return DioException(
      requestOptions: options,
      error: AppFailure.from(error),
      type: DioExceptionType.unknown,
    );
  }
}
