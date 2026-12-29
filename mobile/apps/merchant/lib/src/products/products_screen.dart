import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../store/store_providers.dart';

/// Most products the list loads (20 pages of 50).
const _maxPages = 20;

/// Most ids per `POST /merchants/{id}/products/availability`.
const maxBulkProducts = 200;

/// Every product of the store (`GET /merchants/{id}/catalog/products`),
/// with availability changes applied at once and saved in the background.
final productsProvider =
    AsyncNotifierProvider.autoDispose<ProductsController, List<CatalogProduct>>(
      ProductsController.new,
      retry: noRetry,
    );

class ProductsController extends AsyncNotifier<List<CatalogProduct>> {
  @override
  Future<List<CatalogProduct>> build() async {
    final store = ref.watch(currentStoreProvider);
    if (store == null) {
      return const [];
    }
    final api = ref.read(merchantApiProvider);
    final products = <CatalogProduct>[];
    for (var page = 1; page <= _maxPages; page++) {
      final result = await api.products(store.id, page: page);
      products.addAll(result.items);
      if (!result.hasNext) {
        break;
      }
    }
    return products;
  }

  /// Turns [productIds] on or off: shown at once, then saved with the bulk
  /// endpoint (in chunks of [maxBulkProducts]). On failure the list goes back
  /// to what the server has and the [AppFailure] is rethrown.
  Future<void> setAvailable(
    List<String> productIds, {
    required bool available,
  }) async {
    final store = ref.read(currentStoreProvider);
    final current = state.value;
    if (store == null || current == null || productIds.isEmpty) {
      return;
    }
    final ids = productIds.toSet();
    state = AsyncData([
      for (final p in current)
        ids.contains(p.id) ? p.copyWith(isAvailable: available) : p,
    ]);
    final api = ref.read(merchantApiProvider);
    final list = ids.toList();
    try {
      for (var i = 0; i < list.length; i += maxBulkProducts) {
        await api.setAvailability(
          store.id,
          productIds: list.sublist(
            i,
            i + maxBulkProducts > list.length
                ? list.length
                : i + maxBulkProducts,
          ),
          available: available,
        );
      }
    } on AppFailure {
      ref.invalidateSelf();
      rethrow;
    }
  }
}

/// Matches [query] in the name, ignoring case; an empty query matches all.
List<CatalogProduct> filterProducts(List<CatalogProduct> all, String query) {
  final q = query.trim().toLowerCase();
  return q.isEmpty
      ? all
      : all.where((p) => p.name.toLowerCase().contains(q)).toList();
}

/// Quick availability: search, a switch per product, and "all shown" on or
/// off. Prices, photos and new products are edited in the web portal.
class ProductsScreen extends ConsumerStatefulWidget {
  const ProductsScreen({super.key});

  @override
  ConsumerState<ProductsScreen> createState() => _ProductsScreenState();
}

class _ProductsScreenState extends ConsumerState<ProductsScreen> {
  final _search = TextEditingController();
  String _query = '';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _set(List<String> ids, {required bool available}) async {
    final l = context.l10n;
    try {
      await ref
          .read(productsProvider.notifier)
          .setAvailable(ids, available: available);
    } on AppFailure catch (f) {
      rootScaffoldMessengerKey.currentState?.showSnackBar(
        SnackBar(
          content: Text(
            f is ServerFailure ? f.message(l) : l.storeProductsSaveFailed,
          ),
        ),
      );
    }
  }

  /// Asks first: a slip here takes the whole menu off sale.
  Future<void> _allSoldOut(List<String> ids) async {
    final l = context.l10n;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l.storeProductsSoldOutTitle),
        content: Text(l.storeProductsSoldOutBody(ids.length)),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l.commonCancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(l.storeProductsSoldOutConfirm),
          ),
        ],
      ),
    );
    if (confirmed == true && mounted) {
      await _set(ids, available: false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final value = ref.watch(productsProvider);
    final hasPortal = ref.watch(appConfigProvider).webPortalUrl.isNotEmpty;
    return Scaffold(
      appBar: AppBar(title: Text(l.storeProductsTitle)),
      body: ConnectivityBanner(
        child: AsyncValueView<List<CatalogProduct>>(
          value: value,
          onRetry: () => ref.invalidate(productsProvider),
          isEmpty: (all) => all.isEmpty,
          empty: AgEmptyState(
            title: l.storeProductsEmpty,
            icon: AgIcons.package,
            actionLabel: hasPortal ? l.storeOpenPortal : null,
            onAction: hasPortal ? () => openWebPortal(context, ref) : null,
          ),
          data: (all) {
            final shown = filterProducts(all, _query);
            final ids = [for (final p in shown) p.id];
            return Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(
                    AdamaGoSpace.s16,
                    AdamaGoSpace.s12,
                    AdamaGoSpace.s16,
                    0,
                  ),
                  child: AgTextField(
                    label: l.storeProductsSearch,
                    controller: _search,
                    prefixIcon: AgIcons.magnifyingGlass,
                    textInputAction: TextInputAction.search,
                    onChanged: (q) => setState(() => _query = q),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(
                    horizontal: AdamaGoSpace.s16,
                    vertical: AdamaGoSpace.s12,
                  ),
                  child: _BulkButtons(
                    buttons: [
                      _BulkButton(
                        label: l.storeProductsAllAvailable,
                        onPressed: shown.isEmpty
                            ? null
                            : () => _set(ids, available: true),
                      ),
                      _BulkButton(
                        label: l.storeProductsAllSoldOut,
                        onPressed: shown.isEmpty
                            ? null
                            : () => _allSoldOut(ids),
                      ),
                    ],
                  ),
                ),
                Expanded(
                  child: shown.isEmpty
                      ? AgEmptyState(
                          title: l.storeProductsNoMatch(_query.trim()),
                          icon: AgIcons.magnifyingGlass,
                        )
                      : RefreshIndicator(
                          onRefresh: () => ref.refresh(productsProvider.future),
                          child: ListView.separated(
                            physics: const AlwaysScrollableScrollPhysics(),
                            itemCount: shown.length + 1,
                            separatorBuilder: (_, _) =>
                                Divider(height: 1, color: c.border),
                            itemBuilder: (context, i) => i == shown.length
                                ? Padding(
                                    padding: const EdgeInsets.all(
                                      AdamaGoSpace.s16,
                                    ),
                                    child: Text(
                                      l.storeProductsEditInPortal,
                                      style: AdamaGoText.bodySmall.copyWith(
                                        color: c.textSecondary,
                                      ),
                                    ),
                                  )
                                : _ProductRow(
                                    product: shown[i],
                                    onChanged: (on) =>
                                        _set([shown[i].id], available: on),
                                  ),
                          ),
                        ),
                ),
              ],
            );
          },
        ),
      ),
    );
  }
}

/// Two buttons of the same size, or one under the other with large text.
class _BulkButtons extends StatelessWidget {
  const _BulkButtons({required this.buttons});

  final List<_BulkButton> buttons;

  @override
  Widget build(BuildContext context) => hasLargeText(context)
      ? Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          spacing: AdamaGoSpace.s8,
          children: buttons,
        )
      : IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            spacing: AdamaGoSpace.s12,
            children: [for (final b in buttons) Expanded(child: b)],
          ),
        );
}

/// "Mark all shown …": small text, as the label is long.
class _BulkButton extends StatelessWidget {
  const _BulkButton({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) => OutlinedButton(
    onPressed: onPressed,
    style: OutlinedButton.styleFrom(
      textStyle: AdamaGoText.label,
      padding: const EdgeInsets.all(AdamaGoSpace.s8),
    ),
    child: Text(label, textAlign: TextAlign.center),
  );
}

class _ProductRow extends StatelessWidget {
  const _ProductRow({required this.product, required this.onChanged});

  final CatalogProduct product;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final stock = product.stockQty;
    final details = [
      formatMoney(context, product.price),
      if (!product.isActive) l.storeProductHidden,
      if (stock != null) l.storeProductStock(stock),
    ].join(' · ');
    return SwitchListTile(
      value: product.isAvailable,
      onChanged: onChanged,
      secondary: AgItemImage(
        url: product.thumbnailUrl,
        icon: product.icon,
        size: 56,
      ),
      title: Text(product.name, style: AdamaGoText.title),
      subtitle: Text(
        '${product.isAvailable ? l.storeProductAvailable : l.storeProductSoldOut}'
        ' · $details',
        style: AdamaGoText.bodySmall.copyWith(
          color: product.isAvailable ? c.textSecondary : c.error,
        ),
      ),
    );
  }
}
