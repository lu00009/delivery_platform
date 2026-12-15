import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

typedef Handler = Future<ResponseBody> Function(RequestOptions options);

/// In-memory [HttpClientAdapter]: records requests, answers with [handler].
class FakeAdapter implements HttpClientAdapter {
  FakeAdapter(this.handler);

  Handler handler;
  final List<RequestOptions> requests = [];

  List<RequestOptions> to(String path) =>
      requests.where((r) => r.path == path).toList();

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) {
    requests.add(options);
    return handler(options);
  }

  @override
  void close({bool force = false}) {}
}

ResponseBody jsonBody(int status, Object body) => ResponseBody.fromString(
  jsonEncode(body),
  status,
  headers: {
    Headers.contentTypeHeader: [Headers.jsonContentType],
  },
);

ResponseBody envelope(
  int status,
  String code, {
  Map<String, Object?>? details,
}) => jsonBody(status, {
  'error': {
    'code': code,
    'message': 'server text that the UI must never show',
    'details': details ?? <String, Object?>{},
    'request_id': 'req-123',
  },
});

Map<String, Object?> tokenPair(String access, String refresh) => {
  'token_type': 'bearer',
  'access_token': access,
  'access_token_expires_in': 900,
  'refresh_token': refresh,
  'refresh_token_expires_in': 2592000,
  'user': {
    'id': 'u1',
    'phone': '+251911223344',
    'phone_verified': true,
    'role': 'customer',
    'status': 'active',
    'full_name': null,
  },
};
