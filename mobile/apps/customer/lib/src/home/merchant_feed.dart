import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// What the home list shows: merchants near a point, optionally one category.
typedef MerchantQuery = ({
  MerchantCategory? category,
  double latitude,
  double longitude,
});

/// Merchants loaded so far, and the state of the next page.
@immutable
class MerchantFeedState {
  const MerchantFeedState({
    required this.items,
    required this.page,
    required this.hasNext,
    this.loadingMore = false,
    this.loadMoreError,
  });

  final List<MerchantCard> items;

  /// The last page loaded (1-based).
  final int page;
  final bool hasNext;
  final bool loadingMore;

  /// Set when the last "load more" failed; the list shows Retry.
  final AppFailure? loadMoreError;
}

/// `GET /merchants`, a page at a time (infinite scroll). Refresh with
/// `ref.refresh(merchantFeedProvider(query).future)`.
final merchantFeedProvider = AsyncNotifierProvider.autoDispose
    .family<MerchantFeed, MerchantFeedState, MerchantQuery>(
      MerchantFeed.new,
      retry: noRetry,
    );

class MerchantFeed extends AsyncNotifier<MerchantFeedState> {
  MerchantFeed(this.query);

  final MerchantQuery query;

  static const pageSize = 20;

  @override
  Future<MerchantFeedState> build() async {
    final first = await _fetch(1);
    return MerchantFeedState(
      items: first.items,
      page: 1,
      hasNext: first.hasNext,
    );
  }

  /// Loads the next page, unless one is loading or there is none. After a
  /// failure, only an explicit [retry] tries again (scrolling does not), so
  /// an offline list does not retry in a loop.
  Future<void> loadMore({bool retry = false}) async {
    final current = state.value;
    if (current == null ||
        state.isLoading ||
        !current.hasNext ||
        current.loadingMore ||
        (current.loadMoreError != null && !retry)) {
      return;
    }
    state = AsyncData(
      MerchantFeedState(
        items: current.items,
        page: current.page,
        hasNext: current.hasNext,
        loadingMore: true,
      ),
    );
    try {
      final next = await _fetch(current.page + 1);
      // A refresh rebuilt the provider in the meantime: drop this page.
      if (!ref.mounted) {
        return;
      }
      final seen = {for (final m in current.items) m.id};
      state = AsyncData(
        MerchantFeedState(
          items: [
            ...current.items,
            ...next.items.where((m) => !seen.contains(m.id)),
          ],
          page: current.page + 1,
          hasNext: next.hasNext,
        ),
      );
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = AsyncData(
          MerchantFeedState(
            items: current.items,
            page: current.page,
            hasNext: current.hasNext,
            loadMoreError: f,
          ),
        );
      }
    }
  }

  Future<Paged<MerchantCard>> _fetch(int page) => ref
      .read(browseApiProvider)
      .merchants(
        latitude: query.latitude,
        longitude: query.longitude,
        category: query.category,
        page: page,
        pageSize: pageSize,
      );
}

/// A promotional banner on the home screen.
@immutable
class PromoBanner {
  const PromoBanner({required this.id, required this.imageUrl, this.merchant});

  final String id;
  final String imageUrl;

  /// Merchant id or slug to open on tap, if any.
  final String? merchant;
}

/// Home promo banners. The API has no banner endpoint yet (only admin promo
/// codes), so this is empty and the home screen hides the strip. When the
/// endpoint exists, load it here; the strip shows whatever this returns.
final promoBannersProvider = FutureProvider.autoDispose<List<PromoBanner>>(
  (ref) async => const [],
  retry: noRetry,
);
