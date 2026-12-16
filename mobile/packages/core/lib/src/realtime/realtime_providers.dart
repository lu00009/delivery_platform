import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/session.dart';
import '../connectivity/connectivity.dart';
import '../errors/app_failure.dart';
import '../providers.dart';
import 'realtime_client.dart';

/// Counts reconnects. Screens that show live data listen to it and reload:
///
/// ```dart
/// ref.listen(realtimeReconnectsProvider, (_, _) => ref.invalidate(orderProvider));
/// ```
final realtimeReconnectsProvider = NotifierProvider<_Counter, int>(
  _Counter.new,
);

class _Counter extends Notifier<int> {
  @override
  int build() => 0;

  void bump() => state++;
}

/// The realtime connection while signed in; null when signed out. Started
/// and stopped with the session; reconnects at once when back online.
final realtimeClientProvider = Provider<RealtimeClient?>((ref) {
  if (ref.watch(sessionProvider) is! SignedIn) {
    return null;
  }
  final config = ref.watch(appConfigProvider);
  final tokens = ref.watch(tokenStoreProvider);
  final client = RealtimeClient(
    url: Uri.parse(config.wsUrl),
    accessToken: ({bool forceRefresh = false}) async {
      if (forceRefresh) {
        try {
          // Any authenticated call refreshes an expired access token.
          await ref.read(authApiProvider).me();
        } on AppFailure {
          // Offline: retried with backoff; session end signs the user out.
        }
      }
      return (await tokens.read())?.accessToken;
    },
    onReconnect: () => ref.read(realtimeReconnectsProvider.notifier).bump(),
  )..start();
  ref.listen(isOnlineProvider, (wasOnline, online) {
    if (online && wasOnline == false) {
      client.reconnectNow();
    }
  });
  ref.onDispose(client.dispose);
  return client;
});

/// Events from the realtime connection (empty while signed out).
final realtimeEventsProvider = StreamProvider<RealtimeEvent>((ref) {
  final client = ref.watch(realtimeClientProvider);
  return client?.events ?? const Stream.empty();
});

/// The realtime connection's status ([RealtimeStatus.stopped] while signed
/// out). Screens poll instead while it is not connected.
final realtimeStatusProvider = StreamProvider<RealtimeStatus>((ref) async* {
  final client = ref.watch(realtimeClientProvider);
  if (client == null) {
    yield RealtimeStatus.stopped;
    return;
  }
  yield client.status;
  yield* client.statusChanges;
});
