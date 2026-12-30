import 'package:core/core.dart';
import 'package:go_router/go_router.dart';

import 'earnings/earnings_screen.dart';
import 'orders/order_screen.dart';

/// Merchant routes on top of the shared ones (`/`, `/sign-in`):
///
/// - `/orders/:id`: one order (items, accept / reject, preparing, ready);
/// - `/earnings`: the owner's balances, withdrawals and payouts;
/// - `/payout-account`: where they are sent.
///
/// Everything else lives in the shell at `/` (orders, products, today,
/// settings).
final List<RouteBase> storeRoutes = [
  GoRoute(path: earningsPath, builder: (_, _) => const EarningsScreen()),
  GoRoute(
    path: payoutAccountPath,
    builder: (_, _) => const StorePayoutAccountScreen(),
  ),
  GoRoute(
    path: '/orders/:id',
    builder: (_, state) => OrderScreen(orderId: state.pathParameters['id']!),
  ),
];
