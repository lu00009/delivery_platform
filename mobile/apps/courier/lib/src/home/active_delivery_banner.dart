import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../delivery/delivery_controller.dart';
import '../delivery/part2_common.dart';
import '../offers/offer_screen.dart';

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
    if (delivery == null) {
      return const SizedBox.shrink();
    }
    final s = ref.watch(courierStringsProvider);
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
