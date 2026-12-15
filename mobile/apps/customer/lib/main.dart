import 'package:core/core.dart';

import 'src/home/home_screen.dart';
import 'src/push/push_service.dart';
import 'src/routes.dart';

/// Run with a flavor config, e.g.
/// `flutter run --dart-define-from-file=config/dev.json`.
void main() => bootstrap(
  roleHint: RoleHint.customer,
  home: (_) => const HomeScreen(),
  extraRoutes: customerRoutes,
  redirect: customerRedirect,
  refreshOn: customerRedirectInputs,
  services: [pushServiceProvider],
  canOpenDeepLink: customerCanOpenDeepLink,
  beforeRun: initPush,
);
