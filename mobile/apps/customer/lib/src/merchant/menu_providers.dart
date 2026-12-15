import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../location/delivery_location.dart';
import '../providers.dart';

/// `GET /merchants/{id_or_slug}`, with the distance from the delivery point.
final merchantDetailProvider = FutureProvider.autoDispose
    .family<MerchantDetail, String>((ref, idOrSlug) {
      final point = ref.watch(deliveryLocationProvider)?.point;
      return ref
          .watch(browseApiProvider)
          .merchant(
            idOrSlug,
            latitude: point?.latitude,
            longitude: point?.longitude,
          );
    }, retry: noRetry);

/// One menu section of a merchant.
typedef SectionKey = ({String idOrSlug, String sectionId});

/// A section's products loaded so far.
@immutable
class SectionProducts {
  const SectionProducts({
    required this.items,
    required this.nextCursor,
    this.loadingMore = false,
    this.loadMoreError,
  });

  final List<Product> items;
  final String? nextCursor;
  final bool loadingMore;
  final AppFailure? loadMoreError;

  bool get hasMore => nextCursor != null;
}

/// A section's products, a page at a time. The merchant detail carries the
/// first page of the first section; other sections load when opened.
final sectionProductsProvider = AsyncNotifierProvider.autoDispose
    .family<SectionProductsController, SectionProducts, SectionKey>(
      SectionProductsController.new,
      retry: noRetry,
    );

class SectionProductsController extends AsyncNotifier<SectionProducts> {
  SectionProductsController(this.key);

  final SectionKey key;

  @override
  Future<SectionProducts> build() async {
    final merchant = await ref.watch(
      merchantDetailProvider(key.idOrSlug).future,
    );
    final section = merchant.sections.where((s) => s.id == key.sectionId);
    if (section.isNotEmpty && section.first.products.isNotEmpty) {
      return SectionProducts(
        items: section.first.products,
        nextCursor: section.first.nextCursor,
      );
    }
    final page = await ref
        .read(browseApiProvider)
        .products(merchant.id, sectionId: key.sectionId);
    return SectionProducts(items: page.items, nextCursor: page.nextCursor);
  }

  /// The next page. After a failure, only an explicit [retry] tries again.
  Future<void> loadMore({bool retry = false}) async {
    final current = state.value;
    final cursor = current?.nextCursor;
    if (current == null ||
        cursor == null ||
        state.isLoading ||
        current.loadingMore ||
        (current.loadMoreError != null && !retry)) {
      return;
    }
    state = AsyncData(
      SectionProducts(
        items: current.items,
        nextCursor: cursor,
        loadingMore: true,
      ),
    );
    try {
      final merchant = await ref.read(
        merchantDetailProvider(key.idOrSlug).future,
      );
      final page = await ref
          .read(browseApiProvider)
          .products(merchant.id, sectionId: key.sectionId, cursor: cursor);
      if (!ref.mounted) {
        return;
      }
      state = AsyncData(
        SectionProducts(
          items: [...current.items, ...page.items],
          nextCursor: page.nextCursor,
        ),
      );
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = AsyncData(
          SectionProducts(
            items: current.items,
            nextCursor: cursor,
            loadMoreError: f,
          ),
        );
      }
    }
  }
}
