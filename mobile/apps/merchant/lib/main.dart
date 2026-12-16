import 'package:core/core.dart';

import 'src/alarm/order_alarm.dart';
import 'src/home/home_screen.dart';
import 'src/providers.dart';
import 'src/push/push_service.dart';
import 'src/routes.dart';

/// Run with a flavor config, e.g.
/// `flutter run --dart-define-from-file=config/dev.json`.
void main() => bootstrap(
  roleHint: RoleHint.merchantOwner,
  home: (_) => const HomeScreen(),
  extraRoutes: storeRoutes,
  services: [
    storePushServiceProvider,
    newOrderAlarmProvider,
    keepAwakeProvider,
  ],
  beforeRun: (config) async {
    OrderAlarmHolder.player = await initPushAndAlarm(config);
  },
);
