import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart';
import 'package:go_router/go_router.dart';

import 'delivery/delivery_controller.dart';
import 'delivery/delivery_screen.dart';
import 'earnings/earnings_screen.dart';
import 'offers/offer_controller.dart';
import 'offers/offer_screen.dart';
import 'parcels/parcel_controller.dart';
import 'parcels/parcel_screen.dart';
import 'push/courier_push.dart';

export 'offers/offer_screen.dart' show deliveryPath;
export 'parcels/parcel_screen.dart' show parcelPath;
export 'push/courier_push.dart' show initCourierPush;

const earningsPath = '/earnings';

/// The routes of courier part 2: append to the app's `extraRoutes`.
final List<RouteBase> part2Routes = [
  GoRoute(path: offerPath, builder: (_, _) => const OfferScreen()),
  GoRoute(path: deliveryPath, builder: (_, _) => const DeliveryScreen()),
  GoRoute(path: earningsPath, builder: (_, _) => const EarningsScreen()),
  GoRoute(path: parcelPath, builder: (_, _) => const ParcelScreen()),
];

/// Keeps [OfferController] running while signed in (WebSocket, push, poll).
/// Listens instead of watching, so offer changes do not rebuild the app.
final offerServiceProvider = Provider<void>((ref) {
  ref.listen(offerControllerProvider, (_, _) {});
});

/// Resume: when the app starts (or a courier signs in) mid-delivery, the
/// first answer of `GET /courier/deliveries/current` opens the delivery.
/// Only that first answer: later deliveries open from the offer screen.
final resumeDeliveryProvider = Provider<void>((ref) {
  ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
  var decided = false;
  ref.listen(deliveryControllerProvider.select((s) => s.delivery), (_, d) {
    if (decided || d.isLoading || d.hasError) {
      return;
    }
    decided = true;
    if (d.value != null) {
      ref.read(deepLinkProvider.notifier).open(deliveryPath);
    }
  }, fireImmediately: true);
});

/// [resumeDeliveryProvider] for parcels: the first answer of
/// `GET /courier/parcels/current` opens the parcel.
final resumeParcelProvider = Provider<void>((ref) {
  ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
  var decided = false;
  ref.listen(parcelControllerProvider.select((s) => s.parcel), (_, p) {
    if (decided || p.isLoading || p.hasError) {
      return;
    }
    decided = true;
    if (p.value != null) {
      ref.read(deepLinkProvider.notifier).open(parcelPath);
    }
  }, fireImmediately: true);
});

/// The `services` of courier part 2: append to the app's `services`.
final List<ProviderListenable<Object?>> part2Services = [
  offerServiceProvider,
  resumeDeliveryProvider,
  resumeParcelProvider,
  courierPushServiceProvider,
];
