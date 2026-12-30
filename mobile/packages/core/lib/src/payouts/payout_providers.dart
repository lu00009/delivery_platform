import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/session.dart';
import '../providers.dart';
import '../ui/paged_list.dart';
import 'payout_api.dart';
import 'payout_models.dart';

/// Whose payouts: a store's id, or null for the signed-in courier.
typedef PayeeId = String?;

final payoutApiProvider = Provider.family<PayoutApi, PayeeId>(
  (ref, merchantId) =>
      PayoutApi(ref.watch(dioProvider), merchantId: merchantId),
);

/// `GET /payout-options`: what the payout account may be.
final payoutChoicesProvider = FutureProvider.autoDispose
    .family<PayoutChoices, PayeeId>(
      (ref, merchantId) => ref.watch(payoutApiProvider(merchantId)).choices(),
      // The API client already retries reads.
      retry: (_, _) => null,
    );

/// `GET …/payouts/summary`: balances, rules, weekly payout and account.
final payoutSummaryProvider = AsyncNotifierProvider.autoDispose
    .family<PayoutSummaryController, PayoutSummary, PayeeId>(
      PayoutSummaryController.new,
      // The API client already retries reads.
      retry: (_, _) => null,
    );

class PayoutSummaryController extends AsyncNotifier<PayoutSummary> {
  PayoutSummaryController(this._merchantId);

  final PayeeId _merchantId;

  PayoutApi get _api => ref.read(payoutApiProvider(_merchantId));

  @override
  Future<PayoutSummary> build() {
    // A new sign-in loads its own balances.
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    return _api.summary();
  }

  /// Loads it again, keeping what is shown meanwhile and after an error.
  Future<void> refresh() async {
    final next = await AsyncValue.guard(_api.summary);
    if (ref.mounted && (next.hasValue || !state.hasValue)) {
      state = next;
    }
  }

  /// Throws `AppFailure`; the switch stays as it was then.
  Future<void> setAutoWeekly({required bool on}) async {
    final saved = await _api.setAutoWeekly(on: on);
    if (ref.mounted) {
      state = AsyncData(saved);
    }
  }

  /// After the account was saved: shows it at once, then loads what the
  /// change did to the withdrawals.
  Future<void> accountSaved(PayoutAccount account) async {
    if (state.value case final summary?) {
      state = AsyncData(summary.copyWith(payoutAccount: account));
    }
    await refresh();
  }
}

/// `GET …/payouts`, newest first.
final payoutHistoryProvider = NotifierProvider.autoDispose
    .family<PagedController<Payout>, PagedState<Payout>, PayeeId>(
      (merchantId) => PagedController(
        (ref, page) =>
            ref.read(payoutApiProvider(merchantId)).payouts(page: page),
      ),
    );
