import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../location/delivery_location.dart';
import '../merchant/merchant_screen.dart';
import '../widgets/nav_bar.dart';
import 'search_providers.dart';

/// Search merchants and products near the delivery location. Searches 300 ms
/// after the last keystroke; shows recent searches while the field is empty.
class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({super.key});

  static const debounce = Duration(milliseconds: 300);

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _field = TextEditingController();
  Timer? _debounce;

  /// The text being searched (after the debounce), trimmed.
  String _text = '';

  @override
  void dispose() {
    _debounce?.cancel();
    _field.dispose();
    super.dispose();
  }

  void _changed(String value) {
    _debounce?.cancel();
    _debounce = Timer(SearchScreen.debounce, () {
      if (mounted) {
        setState(() => _text = value.trim());
      }
    });
  }

  void _submitted(String value) {
    _debounce?.cancel();
    setState(() => _text = value.trim());
    ref.read(recentSearchesProvider.notifier).add(value);
  }

  void _useRecent(String query) {
    _field.value = TextEditingValue(
      text: query,
      selection: TextSelection.collapsed(offset: query.length),
    );
    _submitted(query);
  }

  void _open(String idOrSlug) {
    ref.read(recentSearchesProvider.notifier).add(_text);
    unawaited(context.push(merchantPath(idOrSlug)));
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final location = ref.watch(deliveryLocationProvider);
    return Scaffold(
      bottomNavigationBar: const CustomerNavBar(current: CustomerTab.search),
      appBar: AppBar(
        titleSpacing: 0,
        title: TextField(
          controller: _field,
          autofocus: true,
          textInputAction: TextInputAction.search,
          onChanged: _changed,
          onSubmitted: _submitted,
          decoration: InputDecoration(
            hintText: l.homeSearchHint,
            prefixIcon: Icon(AgIcons.magnifyingGlass, color: c.textSecondary),
            suffixIcon: ListenableBuilder(
              listenable: _field,
              builder: (context, _) => _field.text.isEmpty
                  ? const SizedBox.shrink()
                  : IconButton(
                      tooltip: MaterialLocalizations.of(context)
                          .deleteButtonTooltip,
                      icon: const Icon(AgIcons.x),
                      onPressed: () {
                        _field.clear();
                        _changed('');
                      },
                    ),
            ),
          ),
        ),
      ),
      body: ConnectivityBanner(
        child: location == null ? const AgLoadingState() : _body(location),
      ),
    );
  }

  Widget _body(DeliveryLocation location) {
    final l = context.l10n;
    if (_text.isEmpty) {
      return _RecentSearches(onSelected: _useRecent);
    }
    if (_text.length < minSearchLength) {
      return AgEmptyState(
        icon: AgIcons.magnifyingGlass,
        title: l.searchMinLength,
      );
    }
    final query = (
      text: _text,
      latitude: location.point.latitude,
      longitude: location.point.longitude,
    );
    return AsyncValueView(
      value: ref.watch(searchResultsProvider(query)),
      onRetry: () => ref.invalidate(searchResultsProvider(query)),
      isEmpty: (r) => r.isEmpty,
      empty: AgEmptyState(
        icon: AgIcons.magnifyingGlass,
        title: l.searchNoResultsTitle(_text),
        message: l.searchNoResultsBody,
      ),
      data: (r) => _Results(result: r, onOpen: _open),
    );
  }
}

class _RecentSearches extends ConsumerWidget {
  const _RecentSearches({required this.onSelected});

  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final recent = ref.watch(recentSearchesProvider);
    if (recent.isEmpty) {
      return AgEmptyState(icon: AgIcons.magnifyingGlass, title: l.searchPrompt);
    }
    return ListView.builder(
      itemCount: recent.length + 1,
      itemBuilder: (context, i) {
        if (i == 0) {
          return _SectionHeader(
            title: l.searchRecent,
            trailing: TextButton(
              onPressed: () =>
                  ref.read(recentSearchesProvider.notifier).clear(),
              child: Text(l.searchClearRecent),
            ),
          );
        }
        final q = recent[i - 1];
        return ListTile(
          leading: Icon(AgIcons.clockCounterClockwise, color: c.textSecondary),
          title: Text(q),
          onTap: () => onSelected(q),
        );
      },
    );
  }
}

/// Merchants first, then products, each under a header.
class _Results extends StatelessWidget {
  const _Results({required this.result, required this.onOpen});

  final SearchResult result;
  final ValueChanged<String> onOpen;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final merchants = result.merchants;
    final products = result.products;
    return CustomScrollView(
      slivers: [
        if (merchants.isNotEmpty) ...[
          SliverToBoxAdapter(child: _SectionHeader(title: l.searchMerchants)),
          SliverList.builder(
            itemCount: merchants.length,
            itemBuilder: (context, i) {
              final m = merchants[i];
              return _MerchantHit(
                key: ValueKey(m.id),
                merchant: m,
                onTap: () => onOpen(m.slug ?? m.id),
              );
            },
          ),
        ],
        if (products.isNotEmpty) ...[
          SliverToBoxAdapter(child: _SectionHeader(title: l.searchProducts)),
          SliverList.builder(
            itemCount: products.length,
            itemBuilder: (context, i) {
              final p = products[i];
              return _ProductHit(
                key: ValueKey(p.id),
                product: p,
                onTap: () => onOpen(p.merchant.slug ?? p.merchant.id),
              );
            },
          ),
        ],
        const SliverToBoxAdapter(child: SizedBox(height: AdamaGoSpace.s24)),
      ],
    );
  }
}

class _SectionHeader extends StatelessWidget {
  const _SectionHeader({required this.title, this.trailing});

  final String title;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    final t = trailing;
    return Padding(
      padding: const EdgeInsets.fromLTRB(
        AdamaGoSpace.s16,
        AdamaGoSpace.s16,
        AdamaGoSpace.s8,
        AdamaGoSpace.s4,
      ),
      child: Row(
        children: [
          Expanded(
            child: Semantics(
              header: true,
              child: Text(
                title,
                style: Theme.of(context).textTheme.titleMedium,
              ),
            ),
          ),
          ?t,
        ],
      ),
    );
  }
}

class _MerchantHit extends StatelessWidget {
  const _MerchantHit({super.key, required this.merchant, required this.onTap});

  final MerchantCard merchant;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final m = merchant;
    final km = (m.distanceM / 1000).toStringAsFixed(1);
    return ListTile(
      onTap: onTap,
      leading: AgItemImage(
        url: m.logoUrl,
        icon: categoryItemIcon(m.category),
        size: 48,
      ),
      title: Text(m.name, maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        '${categoryLabel(l, m.category)} · ${l.merchantDistanceKm(km)}',
      ),
      trailing: AgStatusPill(
        label: m.isOpenNow ? l.merchantOpen : l.merchantClosed,
        icon: m.isOpenNow ? AgIcons.checkCircle : AgIcons.clock,
        tone: m.isOpenNow ? StatusTone.success : StatusTone.neutral,
      ),
    );
  }
}

class _ProductHit extends StatelessWidget {
  const _ProductHit({super.key, required this.product, required this.onTap});

  final ProductHit product;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final p = product;
    final images = p.imageUrls;
    return ListTile(
      onTap: onTap,
      leading: AgItemImage(
        url: images.isEmpty ? null : images.first,
        icon: p.icon,
        size: 48,
      ),
      title: Text(p.name, maxLines: 1, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        '${p.merchant.name} · ${formatMoney(context, p.price)}',
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
    );
  }
}
