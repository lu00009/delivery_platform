import 'package:dio/dio.dart';
import 'package:uuid/uuid.dart';

/// Adds an `X-Request-ID` (UUIDv7) unless the request has one. A retry keeps
/// the same ID, so the server logs of every try share it.
class RequestIdInterceptor extends Interceptor {
  RequestIdInterceptor({String Function()? newId})
    : _newId = newId ?? (() => const Uuid().v7());

  static const String header = 'X-Request-ID';
  final String Function() _newId;

  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    options.headers.putIfAbsent(header, _newId);
    handler.next(options);
  }
}

/// Adds `Accept-Language` from the app's current language (`en`, `am`, `om`),
/// read on every request so a language switch applies at once.
class AcceptLanguageInterceptor extends Interceptor {
  AcceptLanguageInterceptor(this._languageCode);

  final String Function() _languageCode;

  @override
  void onRequest(RequestOptions options, RequestInterceptorHandler handler) {
    options.headers['Accept-Language'] = _languageCode();
    handler.next(options);
  }
}
