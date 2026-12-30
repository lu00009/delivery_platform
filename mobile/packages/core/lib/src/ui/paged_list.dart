import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../errors/app_failure.dart';
import '../errors/failure_messages.dart';
import '../l10n/localization.dart';
import '../models/page.dart';
import '../theme/adamago_tokens.dart';
import 'banners.dart';
import 'chips_and_pills.dart';
import 'states.dart';

/// A list loaded page by page (`Page[...]` endpoints).
@immutable
class PagedState<T> {
  const PagedState({
    this.first = const AsyncLoading(),
    this.items = const [],
    this.page = 0,
    this.hasNext = true,
    this.loadingMore = false,
    this.moreError,
  });

  /// The first page: loading, its error, or done.
  final AsyncValue<void> first;
  final List<T> items;
  final int page;
  final bool hasNext;
  final bool loadingMore;

  /// A later page failed: the list stays, with a retry at the end.
  final AppFailure? moreError;

  PagedState<T> copyWith({
    AsyncValue<void>? first,
    List<T>? items,
    int? page,
    bool? hasNext,
    bool? loadingMore,
    AppFailure? moreError,
    bool clearMoreError = false,
  }) => PagedState(
    first: first ?? this.first,
    items: items ?? this.items,
    page: page ?? this.page,
    hasNext: hasNext ?? this.hasNext,
    loadingMore: loadingMore ?? this.loadingMore,
    moreError: clearMoreError ? null : (moreError ?? this.moreError),
  );
}

class PagedController<T> extends Notifier<PagedState<T>> {
  PagedController(this._fetch);

  final Future<Paged<T>> Function(Ref ref, int page) _fetch;

  @override
  PagedState<T> build() {
    unawaited(Future.microtask(reload));
    return PagedState<T>();
  }

  /// Loads the first page again (pull to refresh, retry).
  Future<void> reload() async {
    if (!ref.mounted) {
      return;
    }
    if (!state.first.hasValue) {
      state = PagedState<T>();
    }
    try {
      final p = await _fetch(ref, 1);
      if (ref.mounted) {
        state = PagedState(
          first: const AsyncData(null),
          items: p.items,
          page: 1,
          hasNext: p.hasNext,
        );
      }
    } on AppFailure catch (f, st) {
      if (ref.mounted && !state.first.hasValue) {
        state = PagedState(first: AsyncError(f, st));
      }
    }
  }

  /// The next page, once at a time.
  Future<void> loadMore() async {
    if (!state.first.hasValue || !state.hasNext || state.loadingMore) {
      return;
    }
    state = state.copyWith(loadingMore: true, clearMoreError: true);
    try {
      final p = await _fetch(ref, state.page + 1);
      if (ref.mounted) {
        state = state.copyWith(
          items: [...state.items, ...p.items],
          page: p.page,
          hasNext: p.hasNext,
          loadingMore: false,
        );
      }
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = state.copyWith(loadingMore: false, moreError: f);
      }
    }
  }
}

/// A paged list with pull to refresh, infinite scroll, and the empty,
/// loading, error and offline states. A [header] scrolls with the list and
/// stays above those states.
class AgPagedList<T> extends ConsumerWidget {
  const AgPagedList({
    super.key,
    required this.provider,
    required this.emptyTitle,
    required this.emptyIcon,
    required this.onRefresh,
    required this.item,
    this.header,
  });

  final NotifierProvider<PagedController<T>, PagedState<T>> provider;
  final String emptyTitle;
  final IconData emptyIcon;
  final Future<void> Function() onRefresh;
  final Widget Function(T item) item;
  final Widget? header;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(provider);
    final controller = ref.read(provider.notifier);
    final top = header;
    void retry() => unawaited(controller.reload());
    final Widget list;
    if (top == null) {
      list = AsyncValueView<void>(
        value: state.first,
        onRetry: retry,
        isEmpty: (_) => state.items.isEmpty,
        empty: ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          children: [AgEmptyState(icon: emptyIcon, title: emptyTitle)],
        ),
        data: (_) => _list(context, state, controller),
      );
    } else if (state.first.hasValue && state.items.isNotEmpty) {
      list = _list(context, state, controller, top: top);
    } else {
      final error = state.first.error;
      list = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          top,
          if (state.first.hasValue)
            AgEmptyState(icon: emptyIcon, title: emptyTitle)
          else if (error != null)
            Padding(
              padding: const EdgeInsets.all(AdamaGoSpace.s16),
              child: AgBanner(
                message: AppFailure.from(error).message(context.l10n),
                tone: StatusTone.error,
                actionLabel: context.l10n.commonRetry,
                onAction: retry,
              ),
            )
          else
            const _Loading(),
        ],
      );
    }
    return RefreshIndicator(onRefresh: onRefresh, child: list);
  }

  Widget _list(
    BuildContext context,
    PagedState<T> state,
    PagedController<T> controller, {
    Widget? top,
  }) {
    final l = context.l10n;
    final more = state.moreError;
    final offset = top == null ? 0 : 1;
    return NotificationListener<ScrollNotification>(
      onNotification: (n) {
        if (n.metrics.extentAfter < 400) {
          unawaited(controller.loadMore());
        }
        return false;
      },
      child: ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        itemCount: offset + state.items.length + 1,
        itemBuilder: (context, index) {
          if (index < offset) {
            return top;
          }
          final i = index - offset;
          if (i < state.items.length) {
            return item(state.items[i]);
          }
          if (more != null) {
            return ListTile(
              title: Text(l.listLoadMoreFailed),
              trailing: TextButton(
                onPressed: () => unawaited(controller.loadMore()),
                child: Text(l.commonRetry),
              ),
            );
          }
          if (state.hasNext) {
            // Short lists never scroll: ask for the next page here.
            unawaited(Future.microtask(controller.loadMore));
            return const _Loading();
          }
          return const SizedBox(height: AdamaGoSpace.s16);
        },
      ),
    );
  }
}

class _Loading extends StatelessWidget {
  const _Loading();

  @override
  Widget build(BuildContext context) => const Padding(
    padding: EdgeInsets.all(AdamaGoSpace.s16),
    child: Center(child: CircularProgressIndicator()),
  );
}
