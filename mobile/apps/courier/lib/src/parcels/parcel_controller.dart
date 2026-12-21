import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../providers.dart';
import '../shift/shift_controller.dart';
import 'parcel_api.dart';
import 'parcel_models.dart';

/// The step calls of a parcel.
enum ParcelAction {
  arrivedAtPickup,
  pickedUp,
  refuse,
  arrivedAtDropoff,
  deliver,
}

/// How a parcel left this courier.
enum ParcelEnd {
  /// This courier handed it to the recipient.
  delivered,

  /// This courier brought it back to the sender.
  returned,

  /// This courier refused it at pickup.
  refused,

  /// Cancelled by the sender, reassigned or closed by an admin.
  ended,
}

@immutable
class ParcelState {
  const ParcelState({
    this.parcel = const AsyncLoading(),
    this.inFlight,
    this.error,
    this.attemptsLeft,
    this.checkedPhotoKey,
    this.arrivedAt,
    this.returnArrived = false,
    this.returnSeen = false,
    this.end,
    this.ended,
  });

  /// The active parcel from the server; null when there is none.
  final AsyncValue<CourierParcel?> parcel;

  /// The step being sent: every step button waits.
  final ParcelAction? inFlight;

  /// The last step failed before the server answered: pressing it again is
  /// safe.
  final AppFailure? error;

  /// After a wrong pickup or delivery code: tries left before the lock.
  final int? attemptsLeft;

  /// The photo the courier took while checking the item: "Check item" is
  /// done and the pickup code comes next. Sent with the code.
  final String? checkedPhotoKey;

  /// When this courier pressed "Arrived" at the current stop (device
  /// clock): the wait timer when the server does not send
  /// [CourierParcel.waitStartedAt].
  final DateTime? arrivedAt;

  /// Back at the sender while returning (the status does not change on
  /// arrival; the server's `wait_started_at` says so too).
  final bool returnArrived;

  /// The courier has read the "return to sender" notice.
  final bool returnSeen;

  /// Set when the parcel left this courier; [ended] is the last view of it.
  final ParcelEnd? end;
  final CourierParcel? ended;

  ParcelState copyWith({
    AsyncValue<CourierParcel?>? parcel,
    ParcelAction? inFlight,
    bool clearInFlight = false,
    AppFailure? error,
    bool clearError = false,
    int? attemptsLeft,
    bool clearAttempts = false,
    String? checkedPhotoKey,
    bool clearCheckedPhoto = false,
    DateTime? arrivedAt,
    bool clearArrivedAt = false,
    bool? returnArrived,
    bool? returnSeen,
    ParcelEnd? end,
    CourierParcel? ended,
  }) => ParcelState(
    parcel: parcel ?? this.parcel,
    inFlight: clearInFlight ? null : (inFlight ?? this.inFlight),
    error: clearError ? null : (error ?? this.error),
    attemptsLeft: clearAttempts ? null : (attemptsLeft ?? this.attemptsLeft),
    checkedPhotoKey: clearCheckedPhoto
        ? null
        : (checkedPhotoKey ?? this.checkedPhotoKey),
    arrivedAt: clearArrivedAt ? null : (arrivedAt ?? this.arrivedAt),
    returnArrived: returnArrived ?? this.returnArrived,
    returnSeen: returnSeen ?? this.returnSeen,
    end: end ?? this.end,
    ended: ended ?? this.ended,
  );

  /// When the wait at the current stop started, or null while driving.
  DateTime? waitStart(CourierParcel p) {
    final atStop = switch (p.currentStep) {
      ParcelStep.pickUp || ParcelStep.handOver => true,
      ParcelStep.returnToSender => atSender(p),
      _ => false,
    };
    return atStop ? (p.waitStartedAt ?? arrivedAt) : null;
  }

  /// While returning: the courier is back at the sender.
  bool atSender(CourierParcel p) =>
      p.returning && (returnArrived || p.waitStartedAt != null);
}

/// The courier's active parcel (AdamaGo Send) and its steps:
///
/// go to pickup → arrived (wait) → check the item (photo; or refuse) →
/// pickup code → go to drop-off → arrived (wait) → delivery code;
///
/// and, when an admin sends it back: go back to the sender → arrived
/// (wait) → the sender's return code.
///
/// What the screen shows comes from the server (step answers and
/// `GET /courier/parcels/current`). Parcels have no realtime events for
/// couriers, so the parcel reloads every [pollEvery] while one is active,
/// on reconnect and on resume. That is how an admin's return or
/// reassignment reaches the courier.
final parcelControllerProvider =
    NotifierProvider<ParcelController, ParcelState>(ParcelController.new);

class ParcelController extends Notifier<ParcelState> {
  static const pollEvery = Duration(seconds: 15);

  Timer? _poll;
  AppLifecycleListener? _lifecycle;
  ParcelAction? _lastAttempt;

  DateTime _now() => ref.read(clockProvider)();

  @override
  ParcelState build() {
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    ref.listen(realtimeReconnectsProvider, (_, _) => _refreshSoon());
    _lifecycle = AppLifecycleListener(onResume: _refreshSoon);
    ref.onDispose(() {
      _poll?.cancel();
      _lifecycle?.dispose();
    });
    _refreshSoon();
    return const ParcelState();
  }

  void _refreshSoon() => unawaited(Future.microtask(refresh));

  /// A parcel the courier just accepted (the accept answer).
  void show(CourierParcel parcel) {
    _lastAttempt = null;
    state = ParcelState(parcel: AsyncData(parcel));
    _schedulePoll();
  }

  /// Reloads `GET /courier/parcels/current`, keeping the last parcel on
  /// screen while loading.
  Future<void> refresh() async {
    if (ref.read(sessionProvider) is! SignedIn) {
      return;
    }
    final before = state.parcel.value;
    final next = await AsyncValue.guard(
      ref.read(courierParcelApiProvider).current,
    );
    if (!ref.mounted) {
      return;
    }
    if (next.hasError) {
      if (!state.parcel.hasValue) {
        state = state.copyWith(parcel: next);
      }
      _schedulePoll();
      return;
    }
    final now = next.requireValue;
    if (now == null && before != null && state.end == null) {
      // Gone. If its last step was a code or a refusal whose answer got
      // lost, this courier finished it; otherwise it was taken away.
      final end = switch (_lastAttempt) {
        ParcelAction.deliver =>
          before.returning ? ParcelEnd.returned : ParcelEnd.delivered,
        ParcelAction.refuse => ParcelEnd.refused,
        _ => ParcelEnd.ended,
      };
      state = state.copyWith(
        parcel: const AsyncData(null),
        end: end,
        ended: before,
      );
    } else {
      state = _withParcel(state, before, now);
    }
    _schedulePoll();
  }

  /// [now] replaces [before]: local progress is kept only while it still
  /// belongs to the same parcel and stop.
  ParcelState _withParcel(
    ParcelState s,
    CourierParcel? before,
    CourierParcel? now,
  ) {
    if (now == null) {
      return ParcelState(parcel: const AsyncData(null), end: s.end);
    }
    if (before == null || before.id != now.id) {
      return ParcelState(parcel: AsyncData(now));
    }
    final stopChanged =
        before.currentStep != now.currentStep ||
        before.returning != now.returning;
    return s.copyWith(
      parcel: AsyncData(now),
      clearArrivedAt: stopChanged,
      clearAttempts: stopChanged,
      clearCheckedPhoto: now.currentStep != ParcelStep.pickUp,
      // A new return (the parcel was on its way) shows the notice again.
      returnSeen: now.returning && !before.returning ? false : null,
      returnArrived: now.returning ? null : false,
    );
  }

  void _schedulePoll() {
    _poll?.cancel();
    _poll = null;
    if (state.parcel.value != null || state.parcel.hasError) {
      _poll = Timer(pollEvery, () => unawaited(refresh()));
    }
  }

  Future<void> arrivedAtPickup() => _run(
    ParcelAction.arrivedAtPickup,
    (api, id) => api.arrivedAtPickup(id),
    onDone: () => state = state.copyWith(arrivedAt: _now()),
  );

  /// "Check item" is done with the photo [objectKey]: the code comes next.
  void itemChecked(String objectKey) =>
      state = state.copyWith(checkedPhotoKey: objectKey, clearError: true);

  /// Back from the pickup code to checking the item (a new photo).
  void recheckItem() =>
      state = state.copyWith(clearCheckedPhoto: true, clearAttempts: true);

  /// The sender's 4-digit pickup [code], with the checked item's photo.
  Future<void> pickedUp(String code) {
    final photo = state.checkedPhotoKey;
    if (photo == null) {
      return Future.value();
    }
    return _run(
      ParcelAction.pickedUp,
      (api, id) => api.pickedUp(id, code: code, photoKey: photo),
    );
  }

  /// The courier will not carry it: [reason], with the photo if one was
  /// taken.
  Future<void> refuse(RefusalReason reason, {String? photoKey}) => _run(
    ParcelAction.refuse,
    (api, id) => api.refuse(id, reason: reason, photoKey: photoKey),
  );

  /// At the drop-off, or back at the sender while returning.
  Future<void> arrivedAtDropoff() {
    final returning = state.parcel.value?.returning ?? false;
    return _run(
      ParcelAction.arrivedAtDropoff,
      (api, id) => api.arrivedAtDropoff(id),
      onDone: () => state = state.copyWith(
        arrivedAt: _now(),
        returnArrived: returning ? true : null,
      ),
    );
  }

  /// The recipient's code (the sender's return code while returning).
  Future<void> deliver(String code) =>
      _run(ParcelAction.deliver, (api, id) => api.deliver(id, code));

  /// The courier read the "return to sender" notice.
  void returnNoticeSeen() => state = state.copyWith(returnSeen: true);

  Future<void> _run(
    ParcelAction action,
    Future<CourierParcel> Function(CourierParcelApi api, String id) send, {
    void Function()? onDone,
  }) async {
    final current = state.parcel.value;
    if (current == null || state.inFlight != null) {
      return;
    }
    _lastAttempt = action;
    final isCode =
        action == ParcelAction.pickedUp || action == ParcelAction.deliver;
    state = state.copyWith(
      inFlight: action,
      clearError: true,
      clearAttempts: !isCode,
    );
    try {
      final p = await send(ref.read(courierParcelApiProvider), current.id);
      if (ref.mounted) {
        _apply(current, p);
        if (state.parcel.value?.id == p.id) {
          onDone?.call();
        }
      }
    } on ServerFailure catch (f) {
      if (!ref.mounted) {
        return;
      }
      switch (f.code) {
        case 'INVALID_PARCEL_CODE':
          final left = f.details['attempts_left'];
          state = state.copyWith(attemptsLeft: left is int ? left : null);
          await refresh();
        case 'INVALID_PARCEL_TRANSITION' ||
            'PARCEL_CODE_LOCKED' ||
            'PARCEL_NOT_FOUND':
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

  void _apply(CourierParcel before, CourierParcel p) {
    final end = switch (p.status) {
      ParcelStatus.delivered => ParcelEnd.delivered,
      ParcelStatus.returned => ParcelEnd.returned,
      ParcelStatus.refusedAtPickup => ParcelEnd.refused,
      ParcelStatus.cancelled || ParcelStatus.failed => ParcelEnd.ended,
      _ => null,
    };
    if (end != null) {
      state = state.copyWith(
        parcel: const AsyncData(null),
        end: end,
        ended: p,
        clearCheckedPhoto: true,
      );
      // Back to idle tracking accuracy (part 1's tracker).
      unawaited(ref.read(shiftProvider.notifier).refresh());
    } else {
      state = _withParcel(state, before, p);
    }
    _schedulePoll();
  }

  /// After the final screen: back to no parcel.
  void reset() {
    _lastAttempt = null;
    state = ParcelState(parcel: AsyncData(state.parcel.value));
  }
}
