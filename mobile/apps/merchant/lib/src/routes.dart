import 'package:go_router/go_router.dart';

import 'orders/order_screen.dart';

/// Merchant routes on top of the shared ones (`/`, `/sign-in`):
///
/// - `/orders/:id`: one order (items, accept / reject, preparing, ready).
///
/// Everything else lives in the shell at `/` (orders, products, today,
/// settings).
final List<RouteBase> storeRoutes = [
  GoRoute(
    path: '/orders/:id',
    builder: (_, state) => OrderScreen(orderId: state.pathParameters['id']!),
  ),
];
