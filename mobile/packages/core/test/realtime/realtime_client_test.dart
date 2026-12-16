import 'dart:async';
import 'dart:convert';

import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:stream_channel/stream_channel.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// A [WebSocketChannel] whose "server" side the test drives.
class FakeSocket extends StreamChannelMixin<dynamic>
    implements WebSocketChannel {
  FakeSocket(this.uri);

  final Uri uri;
  final fromServer = StreamController<dynamic>();
  final sent = <Object?>[];
  int? _closeCode;

  void closeFromServer(int code) {
    _closeCode = code;
    unawaited(fromServer.close());
  }

  @override
  Stream<dynamic> get stream => fromServer.stream;

  @override
  WebSocketSink get sink => _Sink(this);

  @override
  Future<void> get ready => Future.value();

  @override
  int? get closeCode => _closeCode;

  @override
  String? get closeReason => null;

  @override
  String? get protocol => null;
}

class _Sink implements WebSocketSink {
  _Sink(this.socket);
  final FakeSocket socket;

  @override
  void add(Object? data) => socket.sent.add(data);

  @override
  Future<void> close([int? closeCode, String? closeReason]) async {}

  @override
  void addError(Object error, [StackTrace? stackTrace]) {}

  @override
  Future<void> addStream(Stream<Object?> stream) async {}

  @override
  Future<void> get done => Future.value();
}

void main() {
  test('backoff doubles up to 30 s', () {
    final client = RealtimeClient(
      url: Uri.parse('wss://api.test/ws'),
      accessToken: ({bool forceRefresh = false}) async => 't',
    );
    final seconds = [
      for (var i = 1; i <= 8; i++) client.backoff(i).inMilliseconds / 1000,
    ];
    expect(seconds[0], inInclusiveRange(0.8, 1.2));
    expect(seconds[1], inInclusiveRange(1.6, 2.4));
    expect(seconds[4], inInclusiveRange(12.8, 19.2));
    expect(seconds.last, lessThanOrEqualTo(30));
    expect(seconds.last, greaterThanOrEqualTo(24));
  });

  test('answers ping, emits events once, refreshes the token on 4401, refetches on reconnect', () async {
    final sockets = <FakeSocket>[];
    final refreshes = <bool>[];
    var reconnects = 0;
    final client = RealtimeClient(
      url: Uri.parse('wss://api.test/ws'),
      accessToken: ({bool forceRefresh = false}) async {
        refreshes.add(forceRefresh);
        return forceRefresh ? 'fresh' : 'stale';
      },
      connect: (uri) {
        final s = FakeSocket(uri);
        sockets.add(s);
        return s;
      },
      onReconnect: () => reconnects++,
    );
    final events = <RealtimeEvent>[];
    final sub = client.events.listen(events.add);
    client.start();
    await pumpEventQueue();

    expect(sockets.single.uri.queryParameters['token'], 'stale');
    expect(client.status, RealtimeStatus.connected);

    final first = sockets.single
      ..fromServer.add(
        jsonEncode({
          'type': 'ping',
          'data': <String, Object?>{},
          'event_id': null,
          'ts': '2026-12-14T00:00:00Z',
        }),
      );
    final update = jsonEncode({
      'type': 'order.updated',
      'data': {'order_id': 'o1'},
      'event_id': 'e1',
      'ts': '2026-12-14T00:00:00Z',
    });
    first.fromServer
      ..add(update)
      ..add(update); // duplicate delivery
    await pumpEventQueue();

    expect(first.sent, [
      jsonEncode({'type': 'pong'}),
    ]);
    expect(events.map((e) => e.eventId), ['e1']);
    expect(events.single.data['order_id'], 'o1');
    expect(reconnects, 0);

    first.closeFromServer(4401);
    await pumpEventQueue();

    expect(sockets, hasLength(2));
    expect(sockets.last.uri.queryParameters['token'], 'fresh');
    expect(refreshes, [false, true]);
    expect(reconnects, 1);

    await sub.cancel();
    await client.dispose();
  });

  test('4403 (suspended) stops the client', () async {
    final sockets = <FakeSocket>[];
    final client = RealtimeClient(
      url: Uri.parse('wss://api.test/ws'),
      accessToken: ({bool forceRefresh = false}) async => 't',
      connect: (uri) {
        final s = FakeSocket(uri);
        sockets.add(s);
        return s;
      },
    )..start();
    await pumpEventQueue();
    sockets.single.closeFromServer(4403);
    await pumpEventQueue();
    expect(client.status, RealtimeStatus.stopped);
    expect(sockets, hasLength(1));
    await client.dispose();
  });
}
