import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../cart/cart_providers.dart';

/// The main screens, in the order of the bottom bar.
enum CustomerTab {
  home('/'),
  search('/search'),
  orders('/orders'),
  profile('/profile');

  const CustomerTab(this.path);
  final String path;
}

/// The bottom bar of the main screens. Home always stays underneath, so Back
/// from any other tab returns to it.
class CustomerNavBar extends StatelessWidget {
  const CustomerNavBar({super.key, required this.current});

  final CustomerTab current;

  void _open(BuildContext context, CustomerTab tab) {
    if (tab == current) {
      return;
    }
    final router = GoRouter.of(context);
    if (tab == CustomerTab.home) {
      router.go(tab.path);
    } else if (current == CustomerTab.home) {
      unawaited(router.push(tab.path));
    } else if (router.canPop()) {
      unawaited(router.pushReplacement(tab.path));
    } else {
      router.go(CustomerTab.home.path);
      unawaited(router.push(tab.path));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border(top: BorderSide(color: c.border)),
      ),
      child: NavigationBar(
        height: 64,
        selectedIndex: current.index,
        onDestinationSelected: (i) => _open(context, CustomerTab.values[i]),
        destinations: [
          NavigationDestination(
            icon: const Icon(AgIcons.house),
            selectedIcon: const Icon(AgIconsFill.house),
            label: l.navHome,
          ),
          NavigationDestination(
            icon: const Icon(AgIcons.magnifyingGlass),
            selectedIcon: const Icon(AgIconsFill.magnifyingGlass),
            label: l.navSearch,
          ),
          NavigationDestination(
            icon: const Icon(AgIcons.receipt),
            selectedIcon: const Icon(AgIconsFill.receipt),
            label: l.navOrders,
          ),
          NavigationDestination(
            icon: const Icon(AgIcons.user),
            selectedIcon: const Icon(AgIconsFill.user),
            label: l.profileTitle,
          ),
        ],
      ),
    );
  }
}

/// Opens the cart with fresh prices (the bar may have loaded it a while ago).
void openCart(BuildContext context, WidgetRef ref) {
  ref.invalidate(cartProvider);
  unawaited(context.push('/cart'));
}

/// Floats over a browse screen while the cart has something in it: how many
/// items, how much, and the way to the cart.
class CartBar extends ConsumerWidget {
  const CartBar({super.key});

  /// Room to leave at the end of a list the bar floats over.
  static const clearance = 96.0;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cart = ref.watch(cartProvider).value;
    if (cart == null || cart.isEmpty) {
      return const SizedBox.shrink();
    }
    final l = context.l10n;
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: AgActionBar(
        key: const ValueKey('cart-bar'),
        icon: AgIconsFill.handbagSimple,
        label:
            '${l.orderItemCount(cart.itemCount)} · '
            '${formatMoney(context, cart.subtotal)}',
        trailing: l.cartView,
        onPressed: () => openCart(context, ref),
      ),
    );
  }
}
