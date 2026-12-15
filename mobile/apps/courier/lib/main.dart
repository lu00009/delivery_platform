import 'package:core/core.dart';

import 'src/courier_gate.dart';
import 'src/part2_routes.dart';
import 'src/routes.dart';
import 'src/shift/shift_controller.dart';

/// Run with a flavor config, e.g.
/// `flutter run --dart-define-from-file=config/dev.json`.
void main() => bootstrap(
  roleHint: RoleHint.courier,
  home: (_) => const CourierGate(),
  extraRoutes: [...courierRoutes, ...part2Routes],
  redirect: courierRedirect,
  // Online/offline and location tracking live as long as the app; so do
  // offers (WebSocket, push, poll), resuming a delivery, and push.
  services: [shiftProvider, ...part2Services],
  beforeRun: initCourierPush,
);
