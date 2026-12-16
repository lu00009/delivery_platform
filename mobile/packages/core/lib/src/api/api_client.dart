import 'package:dio/dio.dart';

import '../auth/auth_tokens.dart';
import '../auth/token_store.dart';
import 'interceptors/auth_interceptor.dart';
import 'interceptors/header_interceptors.dart';
import 'interceptors/retry_interceptor.dart';

/// Timeouts of every API call.
const Duration kConnectTimeout = Duration(seconds: 15);
const Duration kReceiveTimeout = Duration(seconds: 30);

BaseOptions _options(String baseUrl) => BaseOptions(
  baseUrl: baseUrl.endsWith('/') ? baseUrl : '$baseUrl/',
  connectTimeout: kConnectTimeout,
  receiveTimeout: kReceiveTimeout,
  sendTimeout: kReceiveTimeout,
  contentType: Headers.jsonContentType,
  responseType: ResponseType.json,
);

/// The app's API client: base URL from the flavor, the timeouts above, and
/// these interceptors, in order:
///
/// 1. [RequestIdInterceptor]: `X-Request-ID`;
/// 2. [AcceptLanguageInterceptor]: `Accept-Language` from the current locale;
/// 3. [AuthInterceptor]: bearer token, single-flight refresh on 401;
/// 4. [RetryInterceptor]: GET and idempotent POST on network errors/502/503/504.
///
/// Paths are relative (`'me'`, not `'/me'`) so they keep the `/api/v1/` prefix.
Dio createApiClient({
  required String baseUrl,
  required TokenStore tokenStore,
  required String Function() languageCode,
  required void Function() onSessionExpired,
  HttpClientAdapter? adapter,
  Sleep? retrySleep,
}) {
  final dio = Dio(_options(baseUrl));
  if (adapter != null) {
    dio.httpClientAdapter = adapter;
  }
  // Refresh goes through its own client: no auth interceptor (no recursion),
  // but the same headers and adapter.
  final refreshDio = Dio(_options(baseUrl));
  if (adapter != null) {
    refreshDio.httpClientAdapter = adapter;
  }
  refreshDio.interceptors.addAll([
    RequestIdInterceptor(),
    AcceptLanguageInterceptor(languageCode),
  ]);

  Future<AuthTokens> refresh(String refreshToken) async {
    final response = await refreshDio.post<Map<String, Object?>>(
      'auth/refresh',
      data: {'refresh_token': refreshToken},
    );
    return AuthTokens.fromJson(response.data!);
  }

  dio.interceptors.addAll([
    RequestIdInterceptor(),
    AcceptLanguageInterceptor(languageCode),
    AuthInterceptor(
      tokenStore: tokenStore,
      refresh: refresh,
      dio: dio,
      onSessionExpired: onSessionExpired,
    ),
    RetryInterceptor(dio: dio, sleep: retrySleep ?? Future<void>.delayed),
  ]);
  return dio;
}
