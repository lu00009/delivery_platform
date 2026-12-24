import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../alarm/alarm_overlay.dart';
import '../alarm/order_alarm.dart';
import '../orders/inbox_screen.dart';
import '../orders/order_providers.dart';
import '../products/products_screen.dart';
import '../providers.dart';
import '../settings/settings_screen.dart';
import '../store/gate_screens.dart';
import '../store/store_providers.dart';
import '../today/today_screen.dart';

/// `/`: the order screens once the store is approved; before that, why not
/// (not a store account, no store yet, choose a store, not approved).
class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gate = ref.watch(storeGateProvider);
    // An error wins over an older value; a reload for another session (a
    // different user) must not show the previous user's screens meanwhile.
    if (gate.hasError && !gate.isLoading) {
      return Scaffold(
        body: SafeArea(
          child: AgErrorState(
            failure: AppFailure.from(gate.error!),
            onRetry: () => ref.invalidate(storeGateProvider),
          ),
        ),
      );
    }
    final value = gate.value;
    if (value == null || gate.isReloading) {
      return const Scaffold(body: AgLoadingState());
    }
    return switch (value) {
      NotAStoreAccount() => const NotAStoreAccountScreen(),
      NoStore() => const NoStoreScreen(),
      ChooseStore(:final stores) => ChooseStoreScreen(stores: stores),
      StoreNotApproved(:final store) => StoreStatusScreen(store: store),
      StoreReady() => const StoreShell(),
    };
  }
}

/// The shell's sections.
enum StoreSection { orders, products, today, settings }

/// Shows [AlarmOverlay] over [child] while new orders ring. "View" goes
/// back to the New tab, and opens the order when only one waits.
class AlarmScope extends ConsumerWidget {
  const AlarmScope({super.key, required this.child});

  final Widget child;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ringing = ref.watch(newOrderAlarmProvider).isRinging;
    void view(List<MerchantOrderSummary> orders) {
      ref.read(storeSectionProvider.notifier).select(StoreSection.orders);
      ref.read(inboxTabProvider.notifier).select(InboxTab.newOrders);
      final router = GoRouter.of(context)..go('/');
      if (orders.length == 1) {
        // After the inbox is back: a push right after go would race it.
        WidgetsBinding.instance.addPostFrameCallback(
          (_) => unawaited(router.push(orderPath(orders.single.id))),
        );
      }
    }

    return Stack(
      children: [
        child,
        if (ringing) Positioned.fill(child: AlarmOverlay(onView: view)),
      ],
    );
  }
}

final storeSectionProvider =
    NotifierProvider<StoreSectionController, StoreSection>(
      StoreSectionController.new,
    );

class StoreSectionController extends Notifier<StoreSection> {
  @override
  StoreSection build() => StoreSection.orders;

  void select(StoreSection section) => state = section;
}

/// Orders, Products, Today and Settings, with a bottom bar on phones and a
/// side rail on tablets. While new orders ring, [AlarmOverlay] covers it.
class StoreShell extends ConsumerStatefulWidget {
  const StoreShell({super.key});

  @override
  ConsumerState<StoreShell> createState() => _StoreShellState();
}

class _StoreShellState extends ConsumerState<StoreShell> {
  static const _fullScreenAskedKey = 'store.full_screen_asked';
  static const _railWidth = 720.0;

  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    _lifecycle = AppLifecycleListener(
      onResume: () => ref.read(keepAwakeProvider.notifier).reapply(),
    );
    WidgetsBinding.instance.addPostFrameCallback((_) => _askFullScreenOnce());
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  /// Android 14+ may turn full-screen alerts off for the app; explain once
  /// why the setting matters before opening it.
  Future<void> _askFullScreenOnce() async {
    final alarm = ref.read(orderAlarmPlayerProvider);
    final prefs = ref.read(sharedPreferencesProvider);
    if (!mounted ||
        alarm == null ||
        defaultTargetPlatform != TargetPlatform.android ||
        (prefs.getBool(_fullScreenAskedKey) ?? false)) {
      return;
    }
    await prefs.setBool(_fullScreenAskedKey, true);
    await alarm.requestNotifications();
    if (!mounted) {
      return;
    }
    final l = context.l10n;
    final allow = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        icon: const Icon(AgIcons.bell),
        title: Text(l.storeAlarmChannelName),
        content: Text(l.storeFullScreenOff),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l.commonLater),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(l.storeAllow),
          ),
        ],
      ),
    );
    if (allow ?? false) {
      await alarm.requestFullScreen();
    }
  }

  @override
  Widget build(BuildContext context) {
    // Keeps the order list (and with it the alarm) running on every section.
    ref.listen(activeOrdersProvider, (_, _) {});
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final section = ref.watch(storeSectionProvider);
    final newCount =
        ref.watch(activeOrdersProvider).value?.newOrders.length ?? 0;
    final wide = MediaQuery.sizeOf(context).width >= _railWidth;

    Widget ordersIcon(IconData icon) => Badge(
      // New orders are urgent: the store has minutes to answer.
      backgroundColor: c.accent,
      textColor: c.onAccent,
      isLabelVisible: newCount > 0,
      label: Text('$newCount'),
      child: Icon(icon),
    );
    final destinations = [
      (ordersIcon(AgIcons.receipt), l.storeNavOrders),
      (const Icon(AgIcons.package), l.storeNavProducts),
      (const Icon(AgIcons.wallet), l.storeNavToday),
      (const Icon(AgIcons.userCircle), l.storeNavSettings),
    ];
    void select(int i) =>
        ref.read(storeSectionProvider.notifier).select(StoreSection.values[i]);

    final body = IndexedStack(
      index: section.index,
      children: const [
        InboxScreen(),
        ProductsScreen(),
        TodayScreen(),
        SettingsScreen(),
      ],
    );
    final scaffold = wide
        ? Scaffold(
            body: Row(
              children: [
                NavigationRail(
                  selectedIndex: section.index,
                  onDestinationSelected: select,
                  labelType: NavigationRailLabelType.all,
                  destinations: [
                    for (final (icon, label) in destinations)
                      NavigationRailDestination(icon: icon, label: Text(label)),
                  ],
                ),
                const VerticalDivider(width: 1),
                Expanded(child: body),
              ],
            ),
          )
        : Scaffold(
            body: body,
            bottomNavigationBar: NavigationBar(
              selectedIndex: section.index,
              onDestinationSelected: select,
              destinations: [
                for (final (icon, label) in destinations)
                  NavigationDestination(icon: icon, label: label),
              ],
            ),
          );
    return AlarmScope(child: scaffold);
  }
}
