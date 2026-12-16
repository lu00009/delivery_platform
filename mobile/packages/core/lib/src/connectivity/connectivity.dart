import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

/// Network reachability from the OS (Wi-Fi / mobile / none). It cannot see
/// captive portals; request failures map to `NoConnectionFailure` anyway.
final connectivityProvider = StreamProvider<bool>((ref) async* {
  final connectivity = Connectivity();
  yield _online(await connectivity.checkConnectivity());
  yield* connectivity.onConnectivityChanged.map(_online);
});

/// True until the OS says otherwise.
final isOnlineProvider = Provider<bool>(
  (ref) => ref.watch(connectivityProvider).value ?? true,
);

bool _online(List<ConnectivityResult> results) =>
    results.any((r) => r != ConnectivityResult.none);
