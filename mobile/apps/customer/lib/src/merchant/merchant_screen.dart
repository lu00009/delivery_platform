import 'dart:async';
import 'dart:math' as math;

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../cart/cart_providers.dart';
import '../product/product_sheet.dart';
import '../providers.dart';
import '../widgets/large_text.dart';
import '../widgets/list_footer.dart';
import '../widgets/nav_bar.dart';
import 'menu_providers.dart';

/// A merchant: cover, logo, rating, hours, then its menu as picture tiles
/// under a sticky bar of sections. A closed merchant shows when it opens next, and adding to
/// the cart is off (the menu stays browsable).
class MerchantScreen extends ConsumerWidget {
  const MerchantScreen({super.key, required this.idOrSlug});

  final String idOrSlug;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(merchantDetailProvider(idOrSlug));
    if (detail.hasValue) {
      return _MerchantView(idOrSlug: idOrSlug, merchant: detail.requireValue);
    }
    return Scaffold(
      appBar: AppBar(),
      body: ConnectivityBanner(
        child: AsyncValueView(
          value: detail,
          onRetry: () => ref.invalidate(merchantDetailProvider(idOrSlug)),
          data: (_) => const SizedBox.shrink(),
        ),
      ),
    );
  }
}

class _MerchantView extends ConsumerStatefulWidget {
  const _MerchantView({required this.idOrSlug, required this.merchant});

  final String idOrSlug;
  final MerchantDetail merchant;

  @override
  ConsumerState<_MerchantView> createState() => _MerchantViewState();
}

class _MerchantViewState extends ConsumerState<_MerchantView>
    with TickerProviderStateMixin {
  static const _coverHeight = 200.0;
  static const _loadMoreExtent = 600.0;

  final _scroll = ScrollController();
  final _tabsKey = GlobalKey();
  TabController? _tabs;

  /// Sections opened so far: kept loaded while the screen is open, so going
  /// back to a tab does not reload it.
  final _opened = <String>{};

  List<MenuSection> get _sections => widget.merchant.sections;

  SectionKey? get _currentKey {
    final tabs = _tabs;
    if (tabs == null || _sections.isEmpty) {
      return null;
    }
    return (idOrSlug: widget.idOrSlug, sectionId: _sections[tabs.index].id);
  }

  @override
  void initState() {
    super.initState();
    _syncTabs();
    _scroll.addListener(_maybeLoadMore);
  }

  @override
  void didUpdateWidget(_MerchantView old) {
    super.didUpdateWidget(old);
    if (old.merchant.sections.length != _sections.length) {
      _syncTabs();
    }
  }

  void _syncTabs() {
    _tabs?.dispose();
    _tabs = _sections.isEmpty
        ? null
        : (TabController(
            length: _sections.length,
            vsync: this,
            animationDuration: Duration.zero,
          )..addListener(_tabChanged));
    if (_sections.isNotEmpty) {
      _opened.add(_sections.first.id);
    }
  }

  @override
  void dispose() {
    _tabs?.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _tabChanged() {
    final tabs = _tabs;
    if (tabs == null || tabs.indexIsChanging) {
      return;
    }
    setState(() => _opened.add(_sections[tabs.index].id));
    // Show the new section from its top, with the tabs still pinned.
    final sliver = _tabsKey.currentContext?.findRenderObject();
    if (sliver is RenderSliver && _scroll.hasClients) {
      final pinnedAt =
          sliver.constraints.precedingScrollExtent -
          kToolbarHeight -
          MediaQuery.paddingOf(context).top;
      if (_scroll.offset > pinnedAt) {
        _scroll.jumpTo(math.max(0, pinnedAt));
      }
    }
  }

  void _maybeLoadMore() {
    final key = _currentKey;
    if (key != null &&
        _scroll.hasClients &&
        _scroll.position.extentAfter < _loadMoreExtent) {
      unawaited(ref.read(sectionProductsProvider(key).notifier).loadMore());
    }
  }

  /// The closed banner text, or null while open.
  String? _closedMessage(BuildContext context) {
    final m = widget.merchant;
    if (m.isOpenNow) {
      return null;
    }
    final l = context.l10n;
    final next = nextOpening(m.hours, ref.watch(clockProvider)());
    return next == null
        ? l.merchantClosedUnknown
        : l.merchantClosedUntil(nextOpeningText(context, next));
  }

  Future<void> _openProduct(Product product, String? closedMessage) async {
    final added = await showProductSheet(
      context,
      product: product,
      closedMessage: closedMessage,
    );
    if (added && mounted) {
      ref.invalidate(cartProvider);
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text(context.l10n.productAddedToCart)),
        );
    }
  }

  /// Up to three different icons from the menu, for a shop without a cover.
  List<ItemIconKey> get _coverIcons {
    final icons = {
      for (final s in _sections)
        for (final p in s.products) p.icon,
    }.take(3).toList();
    return icons.isEmpty ? [categoryItemIcon(widget.merchant.category)] : icons;
  }

  @override
  Widget build(BuildContext context) {
    final m = widget.merchant;
    final icons = _coverIcons;
    final c = AdamaGoColors.of(context);
    final closedMessage = _closedMessage(context);
    // Watch every opened section so it stays loaded.
    for (final id in _opened) {
      ref.watch(
        sectionProductsProvider((idOrSlug: widget.idOrSlug, sectionId: id)),
      );
    }
    final key = _currentKey;
    // A first page too short to scroll still loads the next one.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (mounted) {
        _maybeLoadMore();
      }
    });
    return Scaffold(
      body: ConnectivityBanner(
        child: Stack(
          children: [
            RefreshIndicator(
              edgeOffset: kToolbarHeight + MediaQuery.paddingOf(context).top,
              onRefresh: () async {
                final provider = merchantDetailProvider(widget.idOrSlug);
                ref.invalidate(provider);
                try {
                  await ref.read(provider.future);
                } on AppFailure {
                  // The last loaded menu stays visible.
                }
              },
              child: CustomScrollView(
                controller: _scroll,
                physics: const AlwaysScrollableScrollPhysics(),
                slivers: [
                  SliverAppBar(
                    pinned: true,
                    expandedHeight: _coverHeight,
                    automaticallyImplyLeading: false,
                    leadingWidth: 64,
                    leading: Navigator.of(context).canPop()
                        ? Center(
                            child: AgRoundButton(
                              icon: AgIcons.arrowLeft,
                              tooltip: MaterialLocalizations.of(context)
                                  .backButtonTooltip,
                              onPressed: () => Navigator.of(context).maybePop(),
                            ),
                          )
                        : null,
                    flexibleSpace: FlexibleSpaceBar(
                      background: AgImage.fill(
                        url: m.coverUrl,
                        placeholder: AgIconCover(
                          icons: icons,
                          iconSize: 168,
                          background: categoryTint(c, m.category),
                        ),
                      ),
                    ),
                  ),
                  SliverToBoxAdapter(
                    child: _Header(merchant: m, closedMessage: closedMessage),
                  ),
                  if (key == null)
                    SliverFillRemaining(
                      hasScrollBody: false,
                      child: AgEmptyState(
                        itemIcon: categoryItemIcon(m.category),
                        title: context.l10n.merchantMenuEmpty,
                      ),
                    )
                  else ...[
                    // One section needs no bar, only its name.
                    if (_sections.length > 1)
                      SliverPersistentHeader(
                        key: _tabsKey,
                        pinned: true,
                        delegate: _TabsHeader(
                          tabs: _tabs!,
                          sections: _sections,
                          background: c.bg,
                          height: math.max(
                            48,
                            MediaQuery.textScalerOf(context).scale(28) + 4,
                          ),
                        ),
                      )
                    else
                      SliverToBoxAdapter(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(
                            AdamaGoSpace.s16,
                            AdamaGoSpace.s8,
                            AdamaGoSpace.s16,
                            0,
                          ),
                          child: Semantics(
                            header: true,
                            child: Text(
                              _sections.single.name,
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                          ),
                        ),
                      ),
                    _SectionList(
                      sectionKey: key,
                      emptyIcon: categoryItemIcon(m.category),
                      closedMessage: closedMessage,
                      onOpen: (p) => _openProduct(p, closedMessage),
                    ),
                  ],
                  const SliverToBoxAdapter(
                    child: SizedBox(height: CartBar.clearance),
                  ),
                ],
              ),
            ),
            const Align(
              alignment: Alignment.bottomCenter,
              child: SafeArea(top: false, child: CartBar()),
            ),
          ],
        ),
      ),
    );
  }
}

/// Logo, name, open/closed, rating, type, distance and preparation time,
/// description, address, the closed banner and the hours.
class _Header extends ConsumerWidget {
  const _Header({required this.merchant, required this.closedMessage});

  final MerchantDetail merchant;
  final String? closedMessage;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final m = merchant;
    final meta = text.bodySmall!.copyWith(color: c.textSecondary);
    final logo = m.logoUrl;
    final description = m.description;
    final address = m.addressText;
    final closed = closedMessage;
    final now = ref.watch(clockProvider)();
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AdamaGoSpace.s16,
        AdamaGoSpace.s16,
        AdamaGoSpace.s16,
        AdamaGoSpace.s8,
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (logo != null && logo.isNotEmpty) ...[
                AgItemImage(
                  url: logo,
                  icon: categoryItemIcon(m.category),
                  size: 64,
                ),
                const SizedBox(width: AdamaGoSpace.s12),
              ],
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      children: [
                        Expanded(
                          child: Text(m.name, style: text.headlineMedium),
                        ),
                        const SizedBox(width: AdamaGoSpace.s8),
                        AgOpenPill(open: m.isOpenNow),
                      ],
                    ),
                    const SizedBox(height: AdamaGoSpace.s4),
                    AgStoreFacts(
                      category: m.category,
                      prepMinutes: m.prepTimeDefaultMin,
                      ratingAvg: m.ratingAvg,
                      ratingCount: m.ratingCount,
                      distanceM: m.distanceM,
                      markNew: true,
                    ),
                  ],
                ),
              ),
            ],
          ),
          if (description != null && description.isNotEmpty) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            Text(description, style: text.bodyMedium),
          ],
          if (address != null && address.isNotEmpty) ...[
            const SizedBox(height: AdamaGoSpace.s8),
            Row(
              children: [
                Icon(AgIcons.mapPin, size: 16, color: c.textSecondary),
                const SizedBox(width: AdamaGoSpace.s4),
                Expanded(child: Text(address, style: meta)),
              ],
            ),
          ],
          if (closed != null) ...[
            const SizedBox(height: AdamaGoSpace.s12),
            AgBanner(message: closed, tone: StatusTone.warning),
          ],
          Theme(
            // No divider lines around the expansion tile.
            data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
            child: ExpansionTile(
              tilePadding: EdgeInsets.zero,
              childrenPadding: const EdgeInsets.only(bottom: AdamaGoSpace.s8),
              leading: Icon(AgIcons.clock, color: c.textSecondary),
              title: Text(l.merchantHours, style: text.titleSmall),
              subtitle: Text(
                l.merchantHoursToday(
                  hoursText(context, hoursToday(m.hours, now)),
                ),
                style: meta,
              ),
              children: [
                for (var day = 0; day < 7; day++)
                  Padding(
                    padding: const EdgeInsets.symmetric(
                      vertical: AdamaGoSpace.s4,
                    ),
                    child: Row(
                      children: [
                        Expanded(child: Text(weekdayName(l, day))),
                        Text(
                          hoursText(context, _dayHours(m.hours, day)),
                          style: AdamaGoText.tabular(text.bodyMedium!),
                        ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  static OpeningHours? _dayHours(List<OpeningHours> hours, int weekday) {
    for (final h in hours) {
      if (h.weekday == weekday) {
        return h;
      }
    }
    return null;
  }
}

/// Pinned, scrollable bar of sections, the current one underlined.
class _TabsHeader extends SliverPersistentHeaderDelegate {
  _TabsHeader({
    required this.tabs,
    required this.sections,
    required this.background,
    required this.height,
  });

  final TabController tabs;
  final List<MenuSection> sections;
  final Color background;

  /// Grows with the text size.
  final double height;

  @override
  double get minExtent => height;

  @override
  double get maxExtent => height;

  @override
  Widget build(BuildContext context, double shrinkOffset, bool overlaps) =>
      Material(
        color: background,
        child: TabBar(
          controller: tabs,
          isScrollable: true,
          tabAlignment: TabAlignment.start,
          padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s4),
          labelPadding: const EdgeInsets.symmetric(
            horizontal: AdamaGoSpace.s12,
          ),
          tabs: [
            // The underline is 2 dp of the bar's height.
            for (final s in sections) Tab(text: s.name, height: height - 2),
          ],
        ),
      );

  @override
  bool shouldRebuild(_TabsHeader old) =>
      old.tabs != tabs ||
      old.sections != sections ||
      old.background != background ||
      old.height != height;
}

/// The current section's products as picture tiles, in rows built lazily. With
/// large text, a list with one product per row.
class _SectionList extends ConsumerWidget {
  const _SectionList({
    required this.sectionKey,
    required this.emptyIcon,
    required this.closedMessage,
    required this.onOpen,
  });

  final SectionKey sectionKey;
  final ItemIconKey emptyIcon;
  final String? closedMessage;
  final ValueChanged<Product> onOpen;

  /// Narrower than this, a tile's column is dropped (never under two).
  static const _tileWidth = 200.0;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final products = ref.watch(sectionProductsProvider(sectionKey));
    const padding = EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16);
    if (products.hasValue) {
      final state = products.requireValue;
      if (state.items.isEmpty) {
        return SliverFillRemaining(
          hasScrollBody: false,
          child: AgEmptyState(
            itemIcon: emptyIcon,
            title: context.l10n.merchantSectionEmpty,
          ),
        );
      }
      final footer = state.loadingMore || state.loadMoreError != null;
      final open = closedMessage == null;
      final loadFooter = ListFooter(
        failed: state.loadMoreError != null,
        onRetry: () => unawaited(
          ref
              .read(sectionProductsProvider(sectionKey).notifier)
              .loadMore(retry: true),
        ),
      );
      if (hasLargeText(context)) {
        return SliverPadding(
          padding: padding,
          sliver: SliverList.separated(
            itemCount: state.items.length + (footer ? 1 : 0),
            separatorBuilder: (_, _) => const Divider(height: 1),
            itemBuilder: (context, i) {
              if (i == state.items.length) {
                return loadFooter;
              }
              final p = state.items[i];
              return AgProductRow(
                key: ValueKey(p.id),
                name: p.name,
                price: p.price,
                description: p.description,
                imageUrl: p.listImageUrl,
                icon: p.icon,
                onTap: () => onOpen(p),
                // Closed: the Add button shows, disabled.
                onAdd: open ? () => onOpen(p) : null,
              );
            },
          ),
        );
      }
      Widget tile(Product p) => AgProductTile(
        key: ValueKey(p.id),
        name: p.name,
        price: p.price,
        description: p.description,
        imageUrl: p.listImageUrl,
        icon: p.icon,
        onTap: () => onOpen(p),
        onAdd: open ? () => onOpen(p) : null,
      );
      return SliverPadding(
        padding: padding.copyWith(top: AdamaGoSpace.s16),
        sliver: SliverLayoutBuilder(
          builder: (context, constraints) {
            final columns = (constraints.crossAxisExtent / _tileWidth)
                .floor()
                .clamp(2, 4);
            final rows = (state.items.length / columns).ceil();
            // Rows, not a grid: a grid needs one fixed height for every tile.
            return SliverList.separated(
              itemCount: rows + (footer ? 1 : 0),
              separatorBuilder: (_, _) =>
                  const SizedBox(height: AdamaGoSpace.s24),
              itemBuilder: (context, row) {
                if (row == rows) {
                  return loadFooter;
                }
                final first = row * columns;
                return Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  spacing: AdamaGoSpace.s16,
                  children: [
                    for (var i = first; i < first + columns; i++)
                      Expanded(
                        child: i < state.items.length
                            ? tile(state.items[i])
                            : const SizedBox.shrink(),
                      ),
                  ],
                );
              },
            );
          },
        ),
      );
    }
    if (products.hasError) {
      return SliverFillRemaining(
        hasScrollBody: false,
        child: AgErrorState(
          failure: AppFailure.from(products.error!),
          onRetry: () => ref.invalidate(sectionProductsProvider(sectionKey)),
        ),
      );
    }
    return const SliverFillRemaining(
      hasScrollBody: false,
      child: AgLoadingState(),
    );
  }
}

/// The route of a merchant (by slug when it has one, else by id).
String merchantPath(String idOrSlug) => '/m/${Uri.encodeComponent(idOrSlug)}';
