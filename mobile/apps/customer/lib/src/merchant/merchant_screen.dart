import 'dart:async';
import 'dart:math' as math;

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../product/product_sheet.dart';
import '../providers.dart';
import '../widgets/list_footer.dart';
import 'menu_providers.dart';

/// A merchant: cover, logo, rating, hours, then its menu with sticky
/// section tabs. A closed merchant shows when it opens next, and adding to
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
  static const _coverHeight = 180.0;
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
      placeholderIcon: categoryIcon(widget.merchant.category),
      closedMessage: closedMessage,
    );
    if (added && mounted) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text(context.l10n.productAddedToCart)),
        );
    }
  }

  @override
  Widget build(BuildContext context) {
    final m = widget.merchant;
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
        child: RefreshIndicator(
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
                flexibleSpace: FlexibleSpaceBar(
                  background: AgImage.fill(
                    url: m.coverUrl,
                    placeholderIcon: categoryIcon(m.category),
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
                    icon: categoryIcon(m.category),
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
                    background: AdamaGoColors.of(context).surface,
                    divider: AdamaGoColors.of(context).border,
                  ),
                ),
                _SectionList(
                  sectionKey: key,
                  placeholderIcon: categoryIcon(m.category),
                  closedMessage: closedMessage,
                  onOpen: (p) => _openProduct(p, closedMessage),
                ),
              ],
              const SliverToBoxAdapter(
                child: SizedBox(height: AdamaGoSpace.s32),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Logo, name, category, rating, distance, open/closed, hours, and the
/// closed banner.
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
              AgImage(
                url: m.logoUrl,
                placeholderIcon: categoryIcon(m.category),
                size: 64,
              ),
              const SizedBox(width: AdamaGoSpace.s12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(m.name, style: text.titleLarge),
                    const SizedBox(height: AdamaGoSpace.s4),
                    Wrap(
                      spacing: AdamaGoSpace.s12,
                      runSpacing: AdamaGoSpace.s4,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        AgStatusPill(
                          label: m.isOpenNow
                              ? l.merchantOpen
                              : l.merchantClosed,
                          icon: AgIcons.clock,
                          tone: m.isOpenNow
                              ? StatusTone.success
                              : StatusTone.neutral,
                        ),
                        Text(categoryLabel(l, m.category), style: meta),
                        _Rating(
                          rating: rating,
                          count: m.ratingCount,
                          style: meta,
                        ),
                        if (distance != null)
                          Text(
                            l.merchantDistanceKm(
                              (distance / 1000).toStringAsFixed(1),
                            ),
                            style: meta,
                          ),
                        Text(
                          l.merchantPrepMinutes(m.prepTimeDefaultMin),
                          style: meta,
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ],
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
            Icon(AgIconsFill.star, size: 16, color: c.brand),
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

/// Pinned, scrollable section tabs.
class _TabsHeader extends SliverPersistentHeaderDelegate {
  _TabsHeader({
    required this.tabs,
    required this.sections,
    required this.background,
    required this.divider,
  });

  final TabController tabs;
  final List<MenuSection> sections;
  final Color background;
  final Color divider;

  static const _height = 48.0;

  @override
  double get minExtent => _height;

  @override
  double get maxExtent => _height;

  @override
  Widget build(BuildContext context, double shrinkOffset, bool overlaps) {
    return DecoratedBox(
      decoration: BoxDecoration(
        color: background,
        border: Border(bottom: BorderSide(color: divider)),
      ),
      child: TabBar(
        controller: tabs,
        isScrollable: true,
        tabAlignment: TabAlignment.start,
        tabs: [for (final s in sections) Tab(text: s.name)],
      ),
    );
  }

  @override
  bool shouldRebuild(_TabsHeader old) =>
      old.tabs != tabs ||
      old.sections != sections ||
      old.background != background ||
      old.divider != divider;
}

/// The current section's products as a lazily built sliver list.
class _SectionList extends ConsumerWidget {
  const _SectionList({
    required this.sectionKey,
    required this.placeholderIcon,
    required this.closedMessage,
    required this.onOpen,
  });

  final SectionKey sectionKey;
  final IconData placeholderIcon;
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
            icon: placeholderIcon,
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
              placeholderIcon: placeholderIcon,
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
