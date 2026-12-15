import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:web_socket_channel/web_socket_channel.dart';

/// One server message (`backend/app/modules/realtime/schemas.py`):
/// `{"type": "order.updated", "data": {...}, "event_id": "...", "ts": "..."}`.
///
/// Messages only signal: reload the resource (e.g. `GET /orders/{id}`), which
/// is the source of truth.
@immutable
class RealtimeEvent {
  const RealtimeEvent({
    required this.type,
    required this.data,
    required this.eventId,
    required this.timestamp,
  });

  final String type;
  final Map<String, Object?> data;
  final String? eventId;
  final DateTime? timestamp;

  static const orderUpdated = 'order.updated';
  static const offerNew = 'offer.new';
  static const offerRevoked = 'offer.revoked';
  static const courierLocation = 'courier.location';

  @override
  String toString() => 'RealtimeEvent($type, $eventId)';
}

enum RealtimeStatus { disconnected, connecting, connected, stopped }

/// Returns the current access token, refreshing it first if [forceRefresh]
/// (after a 4401 close). Null means signed out: the client stops.
typedef AccessTokenProvider = Future<String?> Function({bool forceRefresh});

typedef ChannelFactory = WebSocketChannel Function(Uri uri);

/// WebSocket client for `/ws`.
///
/// - **Auto-reconnect** with exponential backoff (1 s, 2 s, 4 s … capped at
///   [maxBackoff], ±20 % jitter), reset after a connection that worked.
/// - **Heartbeat:** answers the server's `ping` with `pong`; if nothing
///   arrives for [silenceTimeout] (server pings every 25 s), the socket is
///   presumed dead and replaced.
/// - **Resubscribe:** the server derives subscriptions (user, merchant,
///   courier topics) from the token, so a reconnect with a fresh token
///   resubscribes. Listeners of [events] keep one stream across reconnects.
/// - **Refetch:** [onReconnect] runs after every reconnect (not the first
///   connect), since events may have been missed while offline.
/// - Close codes: 4401 refreshes the token, then reconnects; 4403 (account
///   suspended) stops; 4429 (too many connections) and others back off.
class RealtimeClient {
  RealtimeClient({
    required this.url,
    required this._accessToken,
    this.onReconnect,
    ChannelFactory? connect,
    this.maxBackoff = const Duration(seconds: 30),
    this.silenceTimeout = const Duration(seconds: 60),
    Random? random,
  }) : _connect = connect ?? WebSocketChannel.connect,
       _random = random ?? Random();

  final Uri url;
  final AccessTokenProvider _accessToken;
  final ChannelFactory _connect;
  final Duration maxBackoff;
  final Duration silenceTimeout;
  final Random _random;

  /// Called after a reconnect; reload what the screen shows.
  final void Function()? onReconnect;

  final _events = StreamController<RealtimeEvent>.broadcast();
  final _status = StreamController<RealtimeStatus>.broadcast();
  final _seen = <String>{};

  WebSocketChannel? _channel;
  StreamSubscription<Object?>? _subscription;
  Timer? _retryTimer;
  Timer? _watchdog;
  int _failures = 0;
  bool _hasConnectedBefore = false;
  bool _forceRefresh = false;
  bool _running = false;
  RealtimeStatus _current = RealtimeStatus.disconnected;

  Stream<RealtimeEvent> get events => _events.stream;

  /// Events of one [type], e.g. [RealtimeEvent.orderUpdated].
  Stream<RealtimeEvent> on(String type) =>
      events.where((event) => event.type == type);

  Stream<RealtimeStatus> get statusChanges => _status.stream;
  RealtimeStatus get status => _current;

  /// Connects and keeps the connection up until [stop].
  void start() {
    if (_running) {
      return;
    }
    _running = true;
    unawaited(_open());
  }

  /// Reconnect now instead of waiting for the backoff (e.g. back online).
  void reconnectNow() {
    if (!_running || _current == RealtimeStatus.connected) {
      return;
    }
    _retryTimer?.cancel();
    unawaited(_open());
  }

  Future<void> stop() async {
    _running = false;
    _retryTimer?.cancel();
    _watchdog?.cancel();
    await _subscription?.cancel();
    await _channel?.sink.close();
    _channel = null;
    _setStatus(RealtimeStatus.stopped);
  }

  Future<void> dispose() async {
    await stop();
    await _events.close();
    await _status.close();
  }

  /// Delay before reconnect attempt number [failures] (1-based).
  @visibleForTesting
  Duration backoff(int failures) {
    final seconds = min(
      pow(2, max(0, failures - 1)).toDouble(),
      maxBackoff.inSeconds.toDouble(),
    );
    final jitter = 0.8 + _random.nextDouble() * 0.4;
    return Duration(
      milliseconds: min(
        (seconds * 1000 * jitter).round(),
        maxBackoff.inMilliseconds,
      ),
    );
  }

  Future<void> _open() async {
    if (!_running) {
      return;
    }
    _setStatus(RealtimeStatus.connecting);
    final String? token;
    try {
      token = await _accessToken(forceRefresh: _forceRefresh);
    } on Object {
      _scheduleRetry();
      return;
    }
    _forceRefresh = false;
    if (token == null) {
      await stop();
      return;
    }
    await _subscription?.cancel();
    final channel = _connect(
      url.replace(queryParameters: {...url.queryParameters, 'token': token}),
    );
    _channel = channel;
    try {
      await channel.ready;
    } on Object {
      _scheduleRetry();
      return;
    }
    if (!_running || !identical(channel, _channel)) {
      return;
    }
    _subscription = channel.stream.listen(
      _onMessage,
      onError: (Object _) => _onClosed(channel, null),
      onDone: () => _onClosed(channel, channel.closeCode),
      cancelOnError: true,
    );
    _setStatus(RealtimeStatus.connected);
    _armWatchdog();
    if (_hasConnectedBefore) {
      onReconnect?.call();
    }
    _hasConnectedBefore = true;
  }

  void _onMessage(Object? raw) {
    _armWatchdog();
    _failures = 0; // the connection works
    if (raw is! String) {
      return;
    }
    final Object? decoded;
    try {
      decoded = jsonDecode(raw);
    } on FormatException {
      return;
    }
    if (decoded is! Map<String, Object?>) {
      return;
    }
    final type = decoded['type'];
    if (type == 'ping') {
      _channel?.sink.add(jsonEncode({'type': 'pong'}));
      return;
    }
    if (type is! String) {
      return;
    }
    final eventId = decoded['event_id'] as String?;
    if (eventId != null && !_seen.add(eventId)) {
      return; // duplicate delivery
    }
    if (_seen.length > 500) {
      _seen.remove(_seen.first);
    }
    final data = decoded['data'];
    _events.add(
      RealtimeEvent(
        type: type,
        data: data is Map<String, Object?> ? data : const {},
        eventId: eventId,
        timestamp: DateTime.tryParse(decoded['ts'] as String? ?? ''),
      ),
    );
  }

  void _onClosed(WebSocketChannel channel, int? code) {
    if (!identical(channel, _channel)) {
      return;
    }
    _watchdog?.cancel();
    _channel = null;
    if (!_running) {
      return;
    }
    switch (code) {
      case 4401: // token expired: refresh, then reconnect at once
        _forceRefresh = true;
        _setStatus(RealtimeStatus.disconnected);
        unawaited(_open());
      case 4403: // account suspended
        unawaited(stop());
      default:
        _scheduleRetry();
    }
  }

  void _armWatchdog() {
    _watchdog?.cancel();
    _watchdog = Timer(silenceTimeout, () {
      final channel = _channel;
      if (channel != null) {
        unawaited(channel.sink.close());
        _onClosed(channel, null);
      }
    });
  }

  void _scheduleRetry() {
    if (!_running) {
      return;
    }
    _setStatus(RealtimeStatus.disconnected);
    _failures++;
    _retryTimer?.cancel();
    _retryTimer = Timer(backoff(_failures), () => unawaited(_open()));
  }

  void _setStatus(RealtimeStatus status) {
    if (_current == status) {
      return;
    }
    _current = status;
    if (!_status.isClosed) {
      _status.add(status);
    }
  }
}
