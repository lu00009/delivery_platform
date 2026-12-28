import 'dart:async';
import 'dart:math' as math;

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../cart/cart_providers.dart';
import '../product/product_sheet.dart';
import '../providers.dart';
import '../widgets/list_footer.dart';
import '../widgets/nav_bar.dart';
import 'menu_providers.dart';

/// A merchant: cover, logo, rating, hours, then its menu with sticky
/// section chips. A closed merchant shows when it opens next, and adding to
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
  static const _logoSize = 80.0;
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
        : (TabController(length: _sections.length, vsync: this)
            ..addListener(_tabChanged));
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
                    expandedHeight: _coverHeight + _logoSize / 2,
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
                      background: Stack(
                        alignment: Alignment.bottomCenter,
                        children: [
                          Positioned.fill(
                            bottom: _logoSize / 2,
                            child: AgImage.fill(
                              url: m.coverUrl,
                              placeholder: AgIconCover(icons: icons),
                            ),
                          ),
                          Container(
                            width: _logoSize,
                            height: _logoSize,
                            padding: const EdgeInsets.all(AdamaGoSpace.s4),
                            decoration: BoxDecoration(
                              color: c.bg,
                              shape: BoxShape.circle,
                            ),
                            child: AgImage.fill(
                              url: m.logoUrl,
                              borderRadius: AdamaGoRadius.chipAll,
                              placeholder: ColoredBox(
                                color: c.surface2,
                                child: Center(
                                  child: ItemIcon(
                                    icons.first,
                                    size: 60,
                                    circle: false,
                                  ),
                                ),
                              ),
                            ),
                          ),
                        ],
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
                    SliverPersistentHeader(
                      key: _tabsKey,
                      pinned: true,
                      delegate: _TabsHeader(
                        tabs: _tabs!,
                        sections: _sections,
                        background: c.bg,
                      ),
                    ),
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
                            _sections[_tabs!.index].name,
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

/// Name, address, rating, open/closed, preparation time and distance, the
/// closed banner and the hours.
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
    final rating = m.ratingAvg;
    final distance = m.distanceM;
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
          Text(m.name, style: text.headlineMedium, textAlign: TextAlign.center),
          if (address != null && address.isNotEmpty) ...[
            const SizedBox(height: AdamaGoSpace.s4),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(AgIcons.mapPin, size: 16, color: c.textSecondary),
                const SizedBox(width: AdamaGoSpace.s4),
                Flexible(child: Text(address, style: meta)),
              ],
            ),
          ],
          const SizedBox(height: AdamaGoSpace.s8),
          Wrap(
            alignment: WrapAlignment.center,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: AdamaGoSpace.s12,
            runSpacing: AdamaGoSpace.s4,
            children: [
              _Rating(rating: rating, count: m.ratingCount, style: meta),
              AgStatusPill(
                label: m.isOpenNow ? l.merchantOpen : l.merchantClosed,
                icon: m.isOpenNow ? AgIcons.checkCircle : AgIcons.clock,
                tone: m.isOpenNow ? StatusTone.success : StatusTone.neutral,
              ),
            ],
          ),
          const SizedBox(height: AdamaGoSpace.s16),
          AgCard(
            padding: const EdgeInsets.symmetric(vertical: AdamaGoSpace.s12),
            child: IntrinsicHeight(
              child: Row(
                children: [
                  Expanded(
                    child: _Fact(
                      value: l.merchantPrepMinutes(m.prepTimeDefaultMin),
                      label: l.merchantPrepLabel,
                    ),
                  ),
                  if (distance != null) ...[
                    const VerticalDivider(width: 1),
                    Expanded(
                      child: _Fact(
                        value: l.merchantDistanceKm(
                          (distance / 1000).toStringAsFixed(1),
                        ),
                        label: l.merchantDistanceLabel,
                      ),
                    ),
                  ],
                ],
              ),
            ),
          ),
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

/// A value over its label, e.g. "25 min / Preparation time".
class _Fact extends StatelessWidget {
  const _Fact({required this.value, required this.label});

  final String value;
  final String label;

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s8),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(
            value,
            textAlign: TextAlign.center,
            style: AdamaGoText.tabular(text.titleMedium!),
          ),
          Text(
            label,
            textAlign: TextAlign.center,
            style: text.labelSmall!.copyWith(color: c.textSecondary),
          ),
        ],
      ),
    );
  }
}

class _Rating extends StatelessWidget {
  const _Rating({
    required this.rating,
    required this.count,
    required this.style,
  });

  final double? rating;
  final int count;
  final TextStyle style;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final r = rating;
    final label = r == null ? l.merchantRatingNew : r.toStringAsFixed(1);
    return Semantics(
      label: r == null
          ? l.merchantRatingNew
          : l.merchantRatingLabel(label, count),
      child: ExcludeSemantics(
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(AgIconsFill.star, size: 16, color: c.text),
            const SizedBox(width: AdamaGoSpace.s4),
            Flexible(
              child: Text(
                r == null ? label : '$label ($count)',
                style: AdamaGoText.tabular(style),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Pinned, scrollable section chips.
class _TabsHeader extends SliverPersistentHeaderDelegate {
  _TabsHeader({
    required this.tabs,
    required this.sections,
    required this.background,
  });

  final TabController tabs;
  final List<MenuSection> sections;
  final Color background;

  static const _height = 64.0;

  @override
  double get minExtent => _height;

  @override
  double get maxExtent => _height;

  @override
  Widget build(BuildContext context, double shrinkOffset, bool overlaps) {
    final c = AdamaGoColors.of(context);
    final style = Theme.of(context).textTheme.labelMedium!;
    return ColoredBox(
      color: background,
      child: AnimatedBuilder(
        animation: tabs,
        builder: (context, _) => ListView.separated(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16),
          itemCount: sections.length,
          separatorBuilder: (_, _) => const SizedBox(width: AdamaGoSpace.s8),
          itemBuilder: (context, i) {
            final selected = i == tabs.index;
            return Center(
              child: ChoiceChip(
                label: Text(sections[i].name),
                selected: selected,
                showCheckmark: false,
                onSelected: (_) => tabs.index = i,
                labelStyle: AdamaGoText.withWeight(
                  style,
                  selected ? FontWeight.w700 : FontWeight.w500,
                ).copyWith(color: selected ? c.onPrimarySoft : c.text),
                side: BorderSide(color: selected ? c.action : c.border),
                padding: const EdgeInsets.all(AdamaGoSpace.s8),
              ),
            );
          },
        ),
      ),
    );
  }

  @override
  bool shouldRebuild(_TabsHeader old) =>
      old.tabs != tabs ||
      old.sections != sections ||
      old.background != background;
}

/// The current section's products as a lazily built sliver list.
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
      return SliverPadding(
        padding: padding,
        sliver: SliverList.separated(
          itemCount: state.items.length + (footer ? 1 : 0),
          separatorBuilder: (_, _) => const Divider(height: 1),
          itemBuilder: (context, i) {
            if (i == state.items.length) {
              return ListFooter(
                failed: state.loadMoreError != null,
                onRetry: () => unawaited(
                  ref
                      .read(sectionProductsProvider(sectionKey).notifier)
                      .loadMore(retry: true),
                ),
              );
            }
            final p = state.items[i];
            final images = p.imageUrls;
            return AgProductRow(
              key: ValueKey(p.id),
              name: p.name,
              price: p.price,
              description: p.description,
              imageUrl: images.isEmpty ? null : images.first,
              icon: p.icon,
              onTap: () => onOpen(p),
              // Closed: the Add button shows, disabled.
              onAdd: open ? () => onOpen(p) : null,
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
