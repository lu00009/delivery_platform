import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'location/permission_screen.dart';
import 'onboarding/application_screen.dart';
import 'onboarding/registration_screen.dart';
import 'providers.dart';

/// Courier routes on top of the shared ones (`/` is the courier gate,
/// `/sign-in`, `/add-phone`):
///
/// - `/register`: edit the details (`extra` is the [CourierProfile]);
/// - `/application`: documents and submit, after a rejection;
/// - `/payout-account`: where payouts are sent (application and earnings);
/// - `/permissions`: location, background and notification permissions
///   before going online; pops `true` when the courier can go online.
///
/// The offer, delivery and earnings routes are in `part2_routes.dart`.
final List<RouteBase> courierRoutes = [
  GoRoute(
    path: '/register',
    builder: (_, state) =>
        RegistrationScreen(profile: state.extra as CourierProfile?),
  ),
  GoRoute(path: '/application', builder: (_, _) => const ApplicationScreen()),
  GoRoute(path: '/permissions', builder: (_, _) => const PermissionScreen()),
  GoRoute(
    path: payoutAccountPath,
    builder: (_, _) => Consumer(
      builder: (_, ref, _) => PayoutAccountScreen(
        merchantId: null,
        payeeName: ref.watch(courierProfileProvider).value?.fullName ?? '',
      ),
    ),
  ),
];

/// The route guard. The courier's own steps (registration, approval) are
/// screens of the gate at `/`, so the shared session guard is enough for now.
String? courierRedirect(WidgetRef ref, String location) =>
    sessionRedirect(ref.read(sessionProvider), location);
