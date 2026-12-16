import 'package:core/core.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// Search text after the debounce, with the point to search around.
typedef SearchQuery = ({String text, double latitude, double longitude});

/// The API needs at least this many characters (`/search?q=`).
const int minSearchLength = 2;

/// `GET /search`. Leaving a query (typing on, or closing the screen) disposes
/// its provider, which cancels the request still in flight.
final searchResultsProvider = FutureProvider.autoDispose
    .family<SearchResult, SearchQuery>((ref, query) {
      final cancel = CancelToken();
      ref.onDispose(cancel.cancel);
      return ref
          .watch(browseApiProvider)
          .search(
            query.text,
            latitude: query.latitude,
            longitude: query.longitude,
            cancelToken: cancel,
          );
    }, retry: noRetry);

/// The signed-in customer's recent searches on this device, newest first.
/// Stored per account, so another account on the same phone never sees them;
/// empty while signed out.
final recentSearchesProvider = NotifierProvider<RecentSearches, List<String>>(
  RecentSearches.new,
);

class RecentSearches extends Notifier<List<String>> {
  static const max = 8;

  String? _key;

  @override
  List<String> build() {
    final userId = ref.watch(
      sessionProvider.select((s) => s is SignedIn ? s.user.id : null),
    );
    _key = userId == null ? null : 'customer.recent_searches.$userId';
    final key = _key;
    if (key == null) {
      return const [];
    }
    return ref.read(sharedPreferencesProvider).getStringList(key) ?? const [];
  }

  /// Moves [query] to the top (case-insensitive duplicates are dropped).
  void add(String query) {
    final q = query.trim();
    if (q.length < minSearchLength) {
      return;
    }
    final lower = q.toLowerCase();
    _save(
      [q, ...state.where((s) => s.toLowerCase() != lower)].take(max).toList(),
    );
  }

  void clear() => _save(const []);

  void _save(List<String> list) {
    final key = _key;
    if (key == null) {
      return;
    }
    state = list;
    ref.read(sharedPreferencesProvider).setStringList(key, list).ignore();
  }
}
