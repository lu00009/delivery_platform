import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../cart/cart_providers.dart';
import '../location/delivery_location.dart';
import '../location/place_providers.dart';
import '../merchant/merchant_screen.dart';
import '../parcels/parcel_paths.dart';
import '../parcels/parcel_providers.dart';
import '../parcels/parcel_widgets.dart';
import '../widgets/list_footer.dart';
import '../widgets/nav_bar.dart';
import 'merchant_feed.dart';

/// Home: a banner with the delivery address and search, then categories, promo
/// banners, sending a package and nearby merchants (infinite scroll, pull to
/// refresh). The address stays in place while the rest scrolls, and the cart
/// floats above the bottom bar once it has something in it.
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
      ..invalidate(cartProvider)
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
      bottomNavigationBar: const CustomerNavBar(current: CustomerTab.home),
      body: ConnectivityBanner(
        child: Column(
          children: [
            _TopBar(location: location),
            Expanded(
              child: Stack(
                children: [
                  RefreshIndicator(
                    onRefresh: () => _refresh(query),
                    child: CustomScrollView(
                      controller: _scroll,
                      physics: const AlwaysScrollableScrollPhysics(),
                      slivers: [
                        const SliverToBoxAdapter(child: _Hero()),
                        SliverToBoxAdapter(
                          child: _Categories(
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
                          SliverToBoxAdapter(
                            child: _PromoStrip(banners: banners),
                          ),
                        if (canSend)
                          SliverPadding(
                            padding: const EdgeInsets.symmetric(
                              horizontal: AdamaGoSpace.s16,
                              vertical: AdamaGoSpace.s8,
                            ),
                            sliver: SliverToBoxAdapter(
                              child: SendPackageCard(
                                onTap: () => context.push(sendPath),
                              ),
                            ),
                          ),
                        ..._feedSlivers(feed, query),
                        const SliverToBoxAdapter(
                          child: SizedBox(height: CartBar.clearance),
                        ),
                      ],
                    ),
                  ),
                  const Align(
                    alignment: Alignment.bottomCenter,
                    child: CartBar(),
                  ),
                ],
              ),
            ),
          ],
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
              itemIcon: ItemIconKey.itemDefault,
              title: context.l10n.homeNoMerchantsTitle,
              message: context.l10n.homeNoMerchantsBody,
            ),
          ),
        ];
      }
      final footer = state.loadingMore || state.loadMoreError != null;
      return [
        const SliverToBoxAdapter(child: _NearbyHeading()),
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
                padding: const EdgeInsets.only(bottom: AdamaGoSpace.s24),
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
      const SliverToBoxAdapter(child: _NearbyHeading()),
      SliverPadding(
        padding: padding,
        sliver: SliverList.builder(
          itemCount: 3,
          itemBuilder: (_, _) => Padding(
            padding: const EdgeInsets.only(bottom: AdamaGoSpace.s24),
            child: AgMerchantCard.skeleton(),
          ),
        ),
      ),
    ];
  }
}

class _NearbyHeading extends StatelessWidget {
  const _NearbyHeading();

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(
      AdamaGoSpace.s16,
      AdamaGoSpace.s24,
      AdamaGoSpace.s16,
      AdamaGoSpace.s12,
    ),
    child: Semantics(
      header: true,
      child: Text(
        context.l10n.homeNearby,
        style: Theme.of(context).textTheme.headlineMedium,
      ),
    ),
  );
}

/// Account, delivery address and cart, on the banner's color.
class _TopBar extends StatelessWidget {
  const _TopBar({required this.location});

  final DeliveryLocation location;

  @override
  Widget build(BuildContext context) => Material(
    color: AdamaGoColors.of(context).primarySoft,
    child: SafeArea(
      bottom: false,
      child: Padding(
        padding: const EdgeInsets.all(AdamaGoSpace.s8),
        child: Row(
          children: [
            AgRoundButton(
              icon: AgIcons.user,
              tooltip: context.l10n.profileTitle,
              onPressed: () => context.push('/profile'),
            ),
            Expanded(
              child: _AddressBar(
                location: location,
                onTap: () => context.push('/location'),
              ),
            ),
            const _CartButton(),
          ],
        ),
      ),
    ),
  );
}

/// The banner: a question, a picture and the search field.
class _Hero extends StatelessWidget {
  const _Hero();

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    // Large text needs the whole width, or long words break.
    final large = hasLargeText(context);
    return ColoredBox(
      color: c.primarySoft,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(
          AdamaGoSpace.s16,
          AdamaGoSpace.s8,
          AdamaGoSpace.s16,
          AdamaGoSpace.s20,
        ),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              children: [
                Expanded(
                  child: Semantics(
                    header: true,
                    child: Text(
                      context.l10n.homeTitle,
                      style: (large ? text.headlineLarge! : text.displaySmall!)
                          .copyWith(color: c.onPrimarySoft),
                    ),
                  ),
                ),
                if (!large)
                  const ItemIcon(
                    ItemIconKey.injeraCombo,
                    size: 104,
                    circle: false,
                  ),
              ],
            ),
            const SizedBox(height: AdamaGoSpace.s12),
            const _SearchEntry(),
          ],
        ),
      ),
    );
  }
}

/// Opens the cart, with the number of items in it.
class _CartButton extends ConsumerWidget {
  const _CartButton();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final count = ref.watch(cartProvider).value?.itemCount ?? 0;
    return Badge.count(
      count: count,
      isLabelVisible: count > 0,
      offset: const Offset(-2, 2),
      child: AgRoundButton(
        icon: AgIcons.shoppingCart,
        tooltip: context.l10n.cartOpen,
        onPressed: () => openCart(context, ref),
      ),
    );
  }
}

/// "Deliver to / Home · Bole road ▾". Opens the location screen.
class _AddressBar extends ConsumerWidget {
  const _AddressBar({required this.location, required this.onTap});

  final DeliveryLocation location;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final label = location.addressLabel;
    final title = switch (location.source) {
      LocationSource.device => l.locationCurrent,
      LocationSource.map =>
        location.addressText ??
            pinLabel(l, ref.watch(pinNameProvider(location.point))),
      LocationSource.saved =>
        label == null ? l.locationSavedAddresses : addressLabel(l, label),
    };
    // A map pin's text is already its title.
    final detail = location.source == LocationSource.map
        ? null
        : location.addressText;
    return Semantics(
      button: true,
      label: l.locationChange,
      child: InkWell(
        onTap: onTap,
        borderRadius: AdamaGoRadius.cardAll,
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s4),
          child: Column(
            children: [
              Text(
                l.deliverTo,
                style: text.labelSmall!.copyWith(color: c.onPrimarySoft),
              ),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Flexible(
                    child: Text(
                      detail == null ? title : '$title · $detail',
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: text.titleMedium!.copyWith(color: c.onPrimarySoft),
                    ),
                  ),
                  const SizedBox(width: AdamaGoSpace.s4),
                  Icon(AgIcons.caretDown, size: 20, color: c.onPrimarySoft),
                ],
              ),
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
    return Semantics(
      button: true,
      child: Material(
        color: c.surface,
        shape: RoundedRectangleBorder(
          borderRadius: AdamaGoRadius.inputAll,
          side: BorderSide(color: c.borderStrong),
        ),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => context.push('/search'),
          child: Padding(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            child: Row(
              children: [
                const Icon(AgIcons.magnifyingGlass),
                const SizedBox(width: AdamaGoSpace.s12),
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
    );
  }
}

/// The merchant types an admin has not switched off. Until it loads, or if
/// it fails, no type is offered, so a switched-off type never shows.
final activeMerchantCategoriesProvider =
    FutureProvider.autoDispose<List<MerchantCategory>>(
      (ref) => ref.watch(browseApiProvider).activeCategories(),
    );

/// Food, Groceries, Pharmacy (those switched on), sharing the full width.
/// Tapping the selected one shows all again.
class _Categories extends ConsumerWidget {
  const _Categories({required this.selected, required this.onChanged});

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
    // The selected one stays so it can still be cleared.
    final categories = [
      for (final c in _all)
        if (active.contains(c) || c == selected) c,
    ];
    if (categories.isEmpty) {
      return const SizedBox.shrink();
    }
    // Large text: one under the other, so no name breaks inside a word.
    final stacked = hasLargeText(context);
    final buttons = [
      for (final category in categories)
        AgCategoryButton(
          key: ValueKey(category),
          label: categoryLabel(l, category),
          icon: categoryItemIcon(category),
          selected: selected == category,
          onSelected: (on) => onChanged(on ? category : null),
          horizontal: stacked,
        ),
    ];
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AdamaGoSpace.s16,
        AdamaGoSpace.s16,
        AdamaGoSpace.s16,
        AdamaGoSpace.s8,
      ),
      child: stacked
          ? Column(spacing: AdamaGoSpace.s8, children: buttons)
          : IntrinsicHeight(
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                spacing: AdamaGoSpace.s8,
                children: [for (final b in buttons) Expanded(child: b)],
              ),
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
