import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_controller.dart';
import '../delivery/part2_common.dart';
import '../offers/offer_screen.dart';
import '../parcels/parcel_controller.dart';
import '../parcels/parcel_screen.dart';

/// On home, while the courier has a delivery: a way back to it (the
/// delivery screen can be left with Back). Nothing otherwise, also while
/// loading or after an error (the delivery screen shows those).
class ActiveDeliveryBanner extends ConsumerWidget {
  const ActiveDeliveryBanner({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final delivery = ref.watch(
      deliveryControllerProvider.select((s) => s.delivery.value),
    );
    final parcel = ref.watch(
      parcelControllerProvider.select((s) => s.parcel.value),
    );
    final s = ref.watch(courierStringsProvider);
    if (delivery == null && parcel != null) {
      return Padding(
        padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
        child: AgBanner(
          key: const ValueKey('active-parcel'),
          message: s.homeActiveParcel(parcel.shortCode),
          actionLabel: s.homeOpenDelivery,
          onAction: () => context.push(parcelPath),
        ),
      );
    }
    if (delivery == null) {
      return const SizedBox.shrink();
    }
    return Padding(
      padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
      child: AgBanner(
        key: const ValueKey('active-delivery'),
        message: s.homeActiveDelivery(delivery.shortCode),
        actionLabel: s.homeOpenDelivery,
        onAction: () => context.push(deliveryPath),
      ),
    );
  }
}
