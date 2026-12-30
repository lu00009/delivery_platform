import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:go_router/go_router.dart';

import 'address/address_form_screen.dart';
import 'address/address_picker_screen.dart';
import 'cart/cart_screen.dart';
import 'checkout/checkout_screen.dart';
import 'complaints/complaint_screen.dart';
import 'location/delivery_location.dart';
import 'location/location_screen.dart';
import 'location/map_picker_screen.dart';
import 'merchant/merchant_screen.dart';
import 'onboarding/language_screen.dart';
import 'orders/order_screen.dart';
import 'orders/orders_screen.dart';
import 'parcels/parcel_paths.dart';
import 'parcels/parcel_screen.dart';
import 'parcels/send/send_screen.dart';
import 'payment/payment_screen.dart';
import 'payment/pending_payment.dart';
import 'profile/edit_profile_screen.dart';
import 'profile/language_settings_screen.dart';
import 'profile/profile_screen.dart';
import 'profile/saved_addresses_screen.dart';
import 'profile/theme_settings_screen.dart';
import 'providers.dart';
import 'search/search_screen.dart';

/// Customer routes on top of the shared ones (`/`, `/sign-in`, `/add-phone`):
///
/// - `/welcome`: language, the first step on a new install;
/// - `/location`: delivery location (GPS, map or saved address);
/// - `/location/map`: map picker, returns a [PickedPoint];
/// - `/search`;
/// - `/m/:idOrSlug`: a merchant and its menu;
/// - `/cart`;
/// - `/checkout`, `/checkout/address` (returns an [Address]) and
///   `/checkout/address/new` (saves one and returns it);
/// - `/payments/:id`: a payment's status; `extra` is the fresh
///   [PaymentSession] whose page it opens first;
/// - `/orders`: active and past orders; `/orders/:id`: one order (tracking,
///   receipt, cancel, rating); `/orders/:id/complaint`: report a problem
///   (`extra` is the order's short code, if known);
/// - `/send`: send a package (AdamaGo Send); `/send/map` picks a point and
///   returns a [PickedPoint];
/// - `/parcels/:id`: one package (tracking, receipt, photos, cancel);
/// - `/profile`: the account menu; `/profile/edit`, `/profile/addresses`,
///   `/profile/language`, `/profile/theme` and `/profile/help` (report a
///   problem that is not about one order).
final List<RouteBase> customerRoutes = [
  GoRoute(path: '/welcome', builder: (_, _) => const LanguageScreen()),
  GoRoute(
    path: '/location',
    builder: (_, _) => const LocationScreen(),
    routes: [
      GoRoute(
        path: 'map',
        builder: (_, state) =>
            MapPickerScreen(initial: state.extra as GeoPoint?),
      ),
    ],
  ),
  GoRoute(
    path: '/search',
    pageBuilder: (_, state) => _tab(state, const SearchScreen()),
  ),
  GoRoute(
    path: '/m/:idOrSlug',
    builder: (_, state) =>
        MerchantScreen(idOrSlug: state.pathParameters['idOrSlug']!),
  ),
  GoRoute(path: '/cart', builder: (_, _) => const CartScreen()),
  GoRoute(
    path: '/checkout',
    builder: (_, _) => const CheckoutScreen(),
    routes: [
      GoRoute(
        path: 'address',
        builder: (_, state) =>
            AddressPickerScreen(selectedId: state.extra as String?),
        routes: [
          GoRoute(path: 'new', builder: (_, _) => const AddressFormScreen()),
        ],
      ),
    ],
  ),
  GoRoute(
    path: '/payments/:id',
    builder: (_, state) => PaymentScreen(
      paymentId: state.pathParameters['id']!,
      session: state.extra as PaymentSession?,
    ),
  ),
  GoRoute(
    path: '/orders',
    pageBuilder: (_, state) => _tab(state, const OrdersScreen()),
    routes: [
      GoRoute(
        path: ':id',
        builder: (_, state) =>
            OrderScreen(orderId: state.pathParameters['id']!),
        routes: [
          GoRoute(
            path: 'complaint',
            builder: (_, state) => ComplaintScreen(
              orderId: state.pathParameters['id']!,
              shortCode: state.extra as String?,
            ),
          ),
        ],
      ),
    ],
  ),
  GoRoute(
    path: '/send',
    builder: (_, _) => const SendScreen(),
    routes: [
      GoRoute(
        path: 'map',
        builder: (_, state) {
          final request = state.extra as SendMapRequest?;
          return MapPickerScreen(
            initial: request?.initial,
            title: request?.title,
          );
        },
      ),
    ],
  ),
  GoRoute(
    path: '/parcels/:id',
    builder: (_, state) => ParcelScreen(parcelId: state.pathParameters['id']!),
  ),
  GoRoute(
    path: '/profile',
    pageBuilder: (_, state) => _tab(state, const ProfileScreen()),
    routes: [
      GoRoute(path: 'edit', builder: (_, _) => const EditProfileScreen()),
      GoRoute(
        path: 'addresses',
        builder: (_, _) => const SavedAddressesScreen(),
      ),
      GoRoute(
        path: 'language',
        builder: (_, _) => const LanguageSettingsScreen(),
      ),
      GoRoute(path: 'theme', builder: (_, _) => const ThemeSettingsScreen()),
      GoRoute(path: 'help', builder: (_, _) => const ComplaintScreen()),
    ],
  ),
];

/// Bottom bar screens change without a slide.
Page<void> _tab(GoRouterState state, Widget child) =>
    NoTransitionPage(key: state.pageKey, child: child);

/// A tapped notification opens its order once the customer is past the
/// onboarding steps (language, sign-in, delivery location).
bool customerCanOpenDeepLink(String location) =>
    defaultCanOpenDeepLink(location) &&
    !location.startsWith('/welcome') &&
    !location.startsWith('/location');

/// Providers whose changes re-run [customerRedirect].
final List<ProviderListenable<Object?>> customerRedirectInputs = [
  localeControllerProvider,
  deliveryLocationProvider,
];

String? customerRedirect(WidgetRef ref, String location) {
  final pending = ref.read(pendingPaymentProvider);
  final now = ref.read(clockProvider)();
  return customerRoute(
    session: ref.read(sessionProvider),
    languageChosen: ref.read(localeControllerProvider) != null,
    hasDeliveryLocation: ref.read(deliveryLocationProvider) != null,
    location: location,
    pendingPaymentId: pending != null && pending.isRecent(now)
        ? pending.paymentId
        : null,
  );
}

/// The customer onboarding order: language → sign-in (and add phone) →
/// delivery location → home. Returns where to go instead of [location], or
/// null to stay.
///
/// [pendingPaymentId] is a recent payment the app was killed during: a
/// start that would land on home shows its status instead.
String? customerRoute({
  required SessionState session,
  required bool languageChosen,
  required bool hasDeliveryLocation,
  required String location,
  String? pendingPaymentId,
}) {
  if (session is SessionLoading) {
    return sessionRedirect(session, location);
  }
  if (!languageChosen) {
    return location == '/welcome' ? null : '/welcome';
  }
  // Leaving the language step works like leaving the splash screen.
  final from = location == '/welcome' ? '/splash' : location;
  final next = sessionRedirect(session, from) ?? location;
  final needsLocation =
      session is SignedIn &&
      !hasDeliveryLocation &&
      !next.startsWith('/location') &&
      !next.startsWith('/add-phone');
  var target = needsLocation ? '/location' : next;
  if (pendingPaymentId != null && location == '/splash' && target == '/') {
    target = paymentPath(pendingPaymentId);
  }
  return target == location ? null : target;
}
