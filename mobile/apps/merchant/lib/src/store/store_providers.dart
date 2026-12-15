import 'package:core/core.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';

/// Where the signed-in user stands before the order screens can open.
@immutable
sealed class StoreGate {
  const StoreGate();
}

/// A customer or courier account: this app is for stores only.
final class NotAStoreAccount extends StoreGate {
  const NotAStoreAccount();
}

/// A merchant owner without a store yet: registration is in the web portal.
final class NoStore extends StoreGate {
  const NoStore();
}

/// Someone who works for several stores picks the one this device serves.
final class ChooseStore extends StoreGate {
  const ChooseStore(this.stores);
  final List<MerchantMe> stores;
}

/// The owner's store exists but is not approved (draft, in review, rejected
/// or suspended).
final class StoreNotApproved extends StoreGate {
  const StoreNotApproved(this.store);
  final MerchantMe store;
}

/// An approved store: the order screens open.
final class StoreReady extends StoreGate {
  const StoreReady(this.store);
  final MerchantMe store;
}

/// The store this device serves, for people who work for several; kept on
/// the device.
final selectedStoreIdProvider = NotifierProvider<SelectedStoreId, String?>(
  SelectedStoreId.new,
);

class SelectedStoreId extends Notifier<String?> {
  static const _key = 'store.merchant_id';

  @override
  String? build() => ref.watch(sharedPreferencesProvider).getString(_key);

  Future<void> select(String? merchantId) async {
    state = merchantId;
    final prefs = ref.read(sharedPreferencesProvider);
    await (merchantId == null
        ? prefs.remove(_key)
        : prefs.setString(_key, merchantId));
  }
}

const _storeRoles = {UserRole.merchantOwner, UserRole.merchantStaff};

/// `GET /merchants/me` turned into a [StoreGate].
final storeGateProvider = AsyncNotifierProvider<StoreGateController, StoreGate>(
  StoreGateController.new,
  retry: noRetry,
);

class StoreGateController extends AsyncNotifier<StoreGate> {
  @override
  Future<StoreGate> build() async {
    final session = ref.watch(sessionProvider);
    if (session is! SignedIn) {
      return const NoStore();
    }
    if (!_storeRoles.contains(session.user.role)) {
      return const NotAStoreAccount();
    }
    return _load(ref.read(selectedStoreIdProvider));
  }

  Future<StoreGate> _load(String? selected) async {
    final api = ref.read(merchantApiProvider);
    try {
      return _gateOf(await api.me(merchantId: selected));
    } on ServerFailure catch (f) {
      if (f.code == 'MERCHANT_NOT_FOUND') {
        if (selected != null) {
          // No longer works there: forget it and ask again.
          await ref.read(selectedStoreIdProvider.notifier).select(null);
          return _load(null);
        }
        return const NoStore();
      }
      if (f.code == 'MERCHANT_ID_REQUIRED') {
        final ids = switch (f.details['merchant_ids']) {
          final List<Object?> list => list.whereType<String>().toList(),
          _ => const <String>[],
        };
        final stores = await Future.wait(
          ids.map((id) => api.me(merchantId: id)),
        );
        return ChooseStore(stores);
      }
      rethrow;
    }
  }

  static StoreGate _gateOf(MerchantMe store) =>
      store.isApproved ? StoreReady(store) : StoreNotApproved(store);

  /// After the user picked a store on the [ChooseStore] screen.
  Future<void> choose(String merchantId) async {
    await ref.read(selectedStoreIdProvider.notifier).select(merchantId);
    ref.invalidateSelf();
  }

  /// "Switch store": back to the [ChooseStore] list.
  Future<void> forgetChoice() async {
    await ref.read(selectedStoreIdProvider.notifier).select(null);
    ref.invalidateSelf();
  }
}

/// The approved store the order screens work on; null before.
final currentStoreProvider = Provider<MerchantMe?>(
  (ref) => switch (ref.watch(storeGateProvider).value) {
    StoreReady(:final store) => store,
    _ => null,
  },
);

/// The open / closed switch and whether a change is being saved.
@immutable
class StoreOpenState {
  const StoreOpenState({required this.isOpen, this.saving = false});
  final bool isOpen;
  final bool saving;
}

final storeOpenProvider = NotifierProvider<StoreOpenController, StoreOpenState>(
  StoreOpenController.new,
);

class StoreOpenController extends Notifier<StoreOpenState> {
  @override
  StoreOpenState build() =>
      StoreOpenState(isOpen: ref.watch(currentStoreProvider)?.isOpen ?? false);

  /// `POST /merchant/store/open` or `/close`. Throws [AppFailure]; the switch
  /// keeps its previous position then.
  Future<void> set({required bool open}) async {
    final store = ref.read(currentStoreProvider);
    if (store == null || state.saving) {
      return;
    }
    state = StoreOpenState(isOpen: state.isOpen, saving: true);
    try {
      final result = await ref
          .read(merchantApiProvider)
          .setStoreOpen(open: open, merchantId: store.id);
      state = StoreOpenState(isOpen: result.isOpen);
    } on AppFailure {
      state = StoreOpenState(isOpen: state.isOpen);
      rethrow;
    }
  }
}
