import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../part2_api.dart';
import '../shift/shift_controller.dart';
import 'delivery_models.dart';

/// The step buttons, in order.
enum StepAction { arrivedAtMerchant, pickedUp, arrivedAtCustomer, deliver }

@immutable
class DeliveryState {
  const DeliveryState({
    this.delivery = const AsyncLoading(),
    this.inFlight,
    this.error,
    this.attemptsLeft,
    this.notReady = false,
    this.completed,
    this.ended = false,
  });

  /// The active delivery from the server; null when there is none.
  final AsyncValue<Delivery?> delivery;

  /// The step being sent: its button is disabled and shows progress, and
  /// every other step waits.
  final StepAction? inFlight;

  /// The last step failed before the server answered (offline, timeout):
  /// pressing it again is safe.
  final AppFailure? error;

  /// After a wrong delivery code: tries left before the lock.
  final int? attemptsLeft;

  /// The server answered `ORDER_NOT_READY` to "Picked up".
  final bool notReady;

  /// This courier delivered it: the screen thanks them.
  final Delivery? completed;

  /// The delivery left this courier without being delivered by them
  /// (cancelled, reassigned by an admin).
  final bool ended;

  DeliveryState copyWith({
    AsyncValue<Delivery?>? delivery,
    StepAction? inFlight,
    bool clearInFlight = false,
    AppFailure? error,
    bool clearError = false,
    int? attemptsLeft,
    bool clearAttempts = false,
    bool? notReady,
    Delivery? completed,
    bool? ended,
  }) => DeliveryState(
    delivery: delivery ?? this.delivery,
    inFlight: clearInFlight ? null : (inFlight ?? this.inFlight),
    error: clearError ? null : (error ?? this.error),
    attemptsLeft: clearAttempts ? null : (attemptsLeft ?? this.attemptsLeft),
    notReady: notReady ?? this.notReady,
    completed: completed ?? this.completed,
    ended: ended ?? this.ended,
  );
}

/// The courier's active delivery and its step buttons.
///
/// What the screen shows always comes from the server: the step responses
/// (`DeliveryOut`) or `GET /courier/deliveries/current`. Steps are safe to
/// repeat. The server ignores a repeated arrival, and a step the order has
/// already passed answers 409 `INVALID_DELIVERY_STEP`, after which the
/// delivery is reloaded rather than showing an error. So after a timeout the
/// courier just presses again. The delivery reloads on `order.updated` for
/// it, on reconnect, on resume, and every [pollEvery] while waiting for the
/// merchant or while the realtime connection is down.
final deliveryControllerProvider =
    NotifierProvider<DeliveryController, DeliveryState>(DeliveryController.new);

class DeliveryController extends Notifier<DeliveryState> {
  static const pollEvery = Duration(seconds: 15);

  Timer? _poll;
  AppLifecycleListener? _lifecycle;
  StepAction? _lastAttempt;

  @override
  DeliveryState build() {
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    ref.listen(realtimeEventsProvider, (_, next) {
      final event = next.value;
      final id = state.delivery.value?.orderId;
      if (event != null &&
          event.type == RealtimeEvent.orderUpdated &&
          id != null &&
          event.data['order_id'] == id) {
        _refreshSoon();
      }
    });
    ref.listen(realtimeReconnectsProvider, (_, _) => _refreshSoon());
    ref.listen(
      realtimeStatusProvider,
      (_, _) => unawaited(Future.microtask(_schedulePoll)),
    );
    _lifecycle = AppLifecycleListener(onResume: _refreshSoon);
    ref.onDispose(() {
      _poll?.cancel();
      _lifecycle?.dispose();
    });
    _refreshSoon();
    return const DeliveryState();
  }

  /// [refresh] after the current build or listener returns.
  void _refreshSoon() => unawaited(Future.microtask(refresh));

  /// A delivery the courier just accepted (the accept response).
  void show(Delivery delivery) {
    state = DeliveryState(delivery: AsyncData(delivery));
    _schedulePoll();
  }

  /// Reloads `GET /courier/deliveries/current`. Keeps the last delivery on
  /// screen while loading; a failure shows only when there is nothing to show.
  Future<void> refresh() async {
    if (ref.read(sessionProvider) is! SignedIn) {
      // Rebuilt (and reloaded) when the courier signs in.
      return;
    }
    final before = state.delivery.value;
    final next = await AsyncValue.guard(
      ref.read(deliveryApiProvider).currentDelivery,
    );
    if (!ref.mounted) {
      return;
    }
    if (next.hasError) {
      if (!state.delivery.hasValue) {
        state = state.copyWith(delivery: next);
      }
      return;
    }
    final now = next.requireValue;
    if (now == null && before != null && state.completed == null) {
      // Gone: delivered by this courier if its last step was the code (an
      // answer lost on the way back), else taken away.
      state = _lastAttempt == StepAction.deliver
          ? state.copyWith(delivery: const AsyncData(null), completed: before)
          : state.copyWith(delivery: const AsyncData(null), ended: true);
    } else {
      state = state.copyWith(
        delivery: AsyncData(now),
        notReady: now != null && now.readyForPickup ? false : null,
      );
    }
    _schedulePoll();
  }

  void _schedulePoll() {
    _poll?.cancel();
    _poll = null;
    final d = state.delivery.value;
    if (d == null) {
      return;
    }
    final connected =
        ref.read(realtimeStatusProvider).value == RealtimeStatus.connected;
    if (d.step == DeliveryStep.waitForOrder || !connected) {
      _poll = Timer(pollEvery, () => unawaited(refresh()));
    }
  }

  Future<void> arrivedAtMerchant() => _run(
    StepAction.arrivedAtMerchant,
    (api, id) => api.arrivedAtMerchant(id),
  );

  Future<void> pickedUp() =>
      _run(StepAction.pickedUp, (api, id) => api.pickedUp(id));

  Future<void> arrivedAtCustomer() => _run(
    StepAction.arrivedAtCustomer,
    (api, id) => api.arrivedAtCustomer(id),
  );

  /// Sends the customer's 4-digit [code].
  Future<void> deliver(String code) =>
      _run(StepAction.deliver, (api, id) => api.deliver(id, code));

  Future<void> _run(
    StepAction action,
    Future<Delivery> Function(DeliveryApi api, String orderId) send,
  ) async {
    final current = state.delivery.value;
    if (current == null || state.inFlight != null) {
      return;
    }
    _lastAttempt = action;
    state = state.copyWith(
      inFlight: action,
      clearError: true,
      clearAttempts: action != StepAction.deliver,
      notReady: false,
    );
    try {
      final d = await send(ref.read(deliveryApiProvider), current.orderId);
      if (ref.mounted) {
        _apply(d);
      }
    } on ServerFailure catch (f) {
      if (!ref.mounted) {
        return;
      }
      switch (f.code) {
        case 'INVALID_DELIVERY_OTP':
          final left = f.details['attempts_left'];
          state = state.copyWith(attemptsLeft: left is int ? left : null);
          await refresh();
        case 'ORDER_NOT_READY':
          state = state.copyWith(notReady: true);
          await refresh();
        case 'INVALID_DELIVERY_STEP' ||
            'DELIVERY_OTP_LOCKED' ||
            'ORDER_NOT_FOUND':
          // Already done, locked or no longer ours: show the server's view.
          await refresh();
        default:
          state = state.copyWith(error: f);
      }
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = state.copyWith(error: f);
      }
    } finally {
      if (ref.mounted) {
        state = state.copyWith(clearInFlight: true);
      }
    }
  }

  void _apply(Delivery d) {
    if (d.step == DeliveryStep.finished) {
      state = d.status == OrderStatus.delivered
          ? state.copyWith(delivery: const AsyncData(null), completed: d)
          : state.copyWith(delivery: const AsyncData(null), ended: true);
      // Back to idle tracking accuracy (part 1's tracker).
      unawaited(ref.read(shiftProvider.notifier).refresh());
    } else {
      state = state.copyWith(delivery: AsyncData(d));
    }
    _schedulePoll();
  }

  /// After the thank-you or "ended" screen: back to no delivery.
  void reset() {
    _lastAttempt = null;
    state = DeliveryState(delivery: AsyncData(state.delivery.value));
  }
}
