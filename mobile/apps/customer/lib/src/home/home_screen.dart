import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../location/delivery_location.dart';
import '../merchant/merchant_screen.dart';
import '../parcels/parcel_paths.dart';
import '../parcels/parcel_providers.dart';
import '../parcels/parcel_widgets.dart';
import '../widgets/list_footer.dart';
import 'merchant_feed.dart';

/// Home: delivery address bar, search, category chips, promo banners and
/// nearby merchants (infinite scroll, pull to refresh).
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  /// Start loading the next page this far (logical px) before the end.
  static const _loadMoreExtent = 800.0;

  final _scroll = ScrollController();
  late final AppLifecycleListener _lifecycle;
  MerchantCategory? _category;

  @override
  void initState() {
    super.initState();
    _scroll.addListener(_maybeLoadMore);
    // An admin may have switched a merchant type on or off while the app was
    // in the background.
    _lifecycle = AppLifecycleListener(
      onResume: () => ref.invalidate(activeMerchantCategoriesProvider),
    );
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    _scroll.dispose();
    super.dispose();
  }

  MerchantQuery? get _query {
    final location = ref.read(deliveryLocationProvider);
    if (location == null) {
      return null;
    }
    return (
      category: _category,
      latitude: location.point.latitude,
      longitude: location.point.longitude,
    );
  }

  void _maybeLoadMore() {
    final query = _query;
    if (query != null &&
        _scroll.hasClients &&
        _scroll.position.extentAfter < _loadMoreExtent) {
      unawaited(ref.read(merchantFeedProvider(query).notifier).loadMore());
    }
  }

  Future<void> _refresh(MerchantQuery query) async {
    ref
      ..invalidate(promoBannersProvider)
      ..invalidate(parcelConfigProvider)
      ..invalidate(activeMerchantCategoriesProvider)
      ..invalidate(merchantFeedProvider(query));
    try {
      await ref.read(merchantFeedProvider(query).future);
    } on AppFailure {
      // Shown by the list.
    }
  }

  @override
  Widget build(BuildContext context) {
    final location = ref.watch(deliveryLocationProvider);
    if (location == null) {
      // The router is on its way to the location step.
      return const Scaffold(body: AgLoadingState());
    }
    final query = (
      category: _category,
      latitude: location.point.latitude,
      longitude: location.point.longitude,
    );
    final feed = ref.watch(merchantFeedProvider(query));
    final banners = ref.watch(promoBannersProvider).value ?? const [];
    final canSend = ref.watch(parcelsEnabledProvider);
    // A short first page cannot be scrolled: check after layout.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _maybeLoadMore();
      }
    });

    return Scaffold(
      body: ConnectivityBanner(
        child: SafeArea(
          bottom: false,
          child: RefreshIndicator(
            onRefresh: () => _refresh(query),
            child: CustomScrollView(
              controller: _scroll,
              physics: const AlwaysScrollableScrollPhysics(),
              slivers: [
                SliverToBoxAdapter(
                  child: Row(
                    children: [
                      Expanded(
                        child: _AddressBar(
                          location: location,
                          onTap: () => context.push('/location'),
                        ),
                      ),
                      IconButton(
                        tooltip: context.l10n.cartOpen,
                        onPressed: () => context.push('/cart'),
                        icon: const Icon(AgIcons.shoppingCart),
                      ),
                      IconButton(
                        tooltip: context.l10n.ordersTitle,
                        onPressed: () => context.push('/orders'),
                        icon: const Icon(AgIcons.receipt),
                      ),
                      IconButton(
                        tooltip: context.l10n.profileTitle,
                        onPressed: () => context.push('/profile'),
                        icon: const Icon(AgIcons.userCircle),
                      ),
                      const SizedBox(width: AdamaGoSpace.s8),
                    ],
                  ),
                ),
                const SliverToBoxAdapter(child: _SearchEntry()),
                if (canSend)
                  SliverPadding(
                    padding: const EdgeInsets.symmetric(
                      horizontal: AdamaGoSpace.s16,
                      vertical: AdamaGoSpace.s4,
                    ),
                    sliver: SliverToBoxAdapter(
                      child: SendPackageCard(
                        onTap: () => context.push(sendPath),
                      ),
                    ),
                  ),
                SliverToBoxAdapter(
                  child: _CategoryChips(
                    selected: _category,
                    onChanged: (c) {
                      setState(() => _category = c);
                      if (_scroll.hasClients) {
                        _scroll.jumpTo(0);
                      }
                    },
                  ),
                ),
                if (banners.isNotEmpty)
                  SliverToBoxAdapter(child: _PromoStrip(banners: banners)),
                ..._feedSlivers(feed, query),
                const SliverToBoxAdapter(
                  child: SizedBox(height: AdamaGoSpace.s24),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  List<Widget> _feedSlivers(
    AsyncValue<MerchantFeedState> feed,
    MerchantQuery query,
  ) {
    const padding = EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16);
    if (feed.hasValue) {
      final state = feed.requireValue;
      if (state.items.isEmpty) {
        return [
          SliverFillRemaining(
            hasScrollBody: false,
            child: AgEmptyState(
              icon: AgIcons.storefront,
              title: context.l10n.homeNoMerchantsTitle,
              message: context.l10n.homeNoMerchantsBody,
            ),
          ),
        ];
      }
      final footer = state.loadingMore || state.loadMoreError != null;
      return [
        SliverPadding(
          padding: padding,
          sliver: SliverList.builder(
            itemCount: state.items.length + (footer ? 1 : 0),
            itemBuilder: (context, i) {
              if (i == state.items.length) {
                return ListFooter(
                  failed: state.loadMoreError != null,
                  onRetry: () => unawaited(
                    ref
                        .read(merchantFeedProvider(query).notifier)
                        .loadMore(retry: true),
                  ),
                );
              }
              final m = state.items[i];
              return Padding(
                padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
                child: AgMerchantCard(
                  key: ValueKey(m.id),
                  merchant: m,
                  onTap: () => context.push(merchantPath(m.slug ?? m.id)),
                ),
              );
            },
          ),
        ),
      ];
    }
    if (feed.hasError) {
      return [
        SliverFillRemaining(
          hasScrollBody: false,
          child: AgErrorState(
            failure: AppFailure.from(feed.error!),
            onRetry: () => ref.invalidate(merchantFeedProvider(query)),
          ),
        ),
      ];
    }
    return [
      SliverPadding(
        padding: padding,
        sliver: SliverList.builder(
          itemCount: 3,
          itemBuilder: (_, _) => Padding(
            padding: const EdgeInsets.only(bottom: AdamaGoSpace.s12),
            child: AgMerchantCard.skeleton(),
          ),
        ),
      ),
    ];
  }
}

/// "Deliver to · Home, Bole road ▾". Opens the location screen.
class _AddressBar extends StatelessWidget {
  const _AddressBar({required this.location, required this.onTap});

  final DeliveryLocation location;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final label = location.addressLabel;
    final title = switch (location.source) {
      LocationSource.device => l.locationCurrent,
      LocationSource.map => l.locationPinned,
      LocationSource.saved =>
        label == null ? l.locationSavedAddresses : addressLabel(l, label),
    };
    final detail = location.addressText;
    return Semantics(
      button: true,
      label: l.locationChange,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(
            AdamaGoSpace.s16,
            AdamaGoSpace.s12,
            AdamaGoSpace.s16,
            AdamaGoSpace.s8,
          ),
          child: Row(
            children: [
              Icon(AgIcons.mapPin, color: c.brand),
              const SizedBox(width: AdamaGoSpace.s8),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      l.deliverTo,
                      style: text.labelSmall!.copyWith(color: c.textSecondary),
                    ),
                    Text(
                      detail == null ? title : '$title · $detail',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: text.titleMedium,
                    ),
                  ],
                ),
              ),
              Icon(AgIcons.caretDown, color: c.textSecondary),
            ],
          ),
        ),
      ),
    );
  }
}

/// Looks like a search field; opens the search screen.
class _SearchEntry extends StatelessWidget {
  const _SearchEntry();

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(
        horizontal: AdamaGoSpace.s16,
        vertical: AdamaGoSpace.s8,
      ),
      child: Semantics(
        button: true,
        child: Material(
          color: c.surface2,
          borderRadius: AdamaGoRadius.inputAll,
          child: InkWell(
            borderRadius: AdamaGoRadius.inputAll,
            onTap: () => context.push('/search'),
            child: Padding(
              padding: const EdgeInsets.all(AdamaGoSpace.s12),
              child: Row(
                children: [
                  Icon(AgIcons.magnifyingGlass, color: c.textSecondary),
                  const SizedBox(width: AdamaGoSpace.s8),
                  Expanded(
                    child: Text(
                      l.homeSearchHint,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: Theme.of(context).textTheme.bodyMedium!
                          .copyWith(color: c.textSecondary),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// The merchant types an admin has not switched off. Until it loads, or if
/// it fails, no type is offered, so a switched-off type never shows.
final activeMerchantCategoriesProvider =
    FutureProvider.autoDispose<List<MerchantCategory>>(
      (ref) => ref.watch(browseApiProvider).activeCategories(),
    );

/// Food, Groceries, Pharmacy (those switched on). Tapping the selected chip
/// shows all again.
class _CategoryChips extends ConsumerWidget {
  const _CategoryChips({required this.selected, required this.onChanged});

  final MerchantCategory? selected;
  final ValueChanged<MerchantCategory?> onChanged;

  static const _all = [
    MerchantCategory.food,
    MerchantCategory.groceryShop,
    MerchantCategory.pharmacy,
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final active =
        ref.watch(activeMerchantCategoriesProvider).value ??
        const <MerchantCategory>[];
    // The selected chip stays so it can still be cleared.
    final categories = [
      for (final c in _all)
        if (active.contains(c) || c == selected) c,
    ];
    return SizedBox(
      height: 56,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16),
        itemCount: categories.length,
        separatorBuilder: (_, _) => const SizedBox(width: AdamaGoSpace.s8),
        itemBuilder: (context, i) {
          final category = categories[i];
          return Center(
            child: AgChip(
              label: categoryLabel(l, category),
              icon: categoryIcon(category),
              selected: selected == category,
              onSelected: (on) => onChanged(on ? category : null),
            ),
          );
        },
      ),
    );
  }
}

/// Horizontally scrolling promo banners.
class _PromoStrip extends StatelessWidget {
  const _PromoStrip({required this.banners});

  final List<PromoBanner> banners;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      container: true,
      label: context.l10n.homePromotions,
      child: SizedBox(
        height: 140,
        child: ListView.separated(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(
            horizontal: AdamaGoSpace.s16,
            vertical: AdamaGoSpace.s8,
          ),
          itemCount: banners.length,
          separatorBuilder: (_, _) => const SizedBox(width: AdamaGoSpace.s12),
          itemBuilder: (context, i) {
            final b = banners[i];
            final target = b.merchant;
            return SizedBox(
              width: 280,
              child: GestureDetector(
                onTap: target == null
                    ? null
                    : () => context.push(merchantPath(target)),
                child: AgImage.fill(
                  url: b.imageUrl,
                  placeholderIcon: AgIcons.storefront,
                  borderRadius: AdamaGoRadius.cardAll,
                ),
              ),
            );
          },
        ),
      ),
    );
  }
}
