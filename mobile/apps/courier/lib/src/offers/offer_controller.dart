import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../parcels/parcel_api.dart';
import '../parcels/parcel_models.dart';
import '../part2_api.dart';
import '../providers.dart';
import '../push/offer_alert.dart';
import '../shift/shift_controller.dart';

/// Why an offer left the screen without the courier taking it.
enum OfferOutcome {
  /// Timed out, withdrawn, or the server no longer has it (`OFFER_EXPIRED`,
  /// `OFFER_NOT_FOUND`).
  expired,

  /// Another courier won (`ALREADY_ASSIGNED`).
  taken,

  /// The courier already has a delivery (`COURIER_BUSY`).
  busy,

  /// The courier is not online or not approved (`COURIER_NOT_AVAILABLE`).
  notAvailable,
}

@immutable
class OfferState {
  const OfferState({
    this.offer,
    this.parcelOffer,
    this.deadline,
    this.accepting = false,
    this.declining = false,
    this.outcome,
    this.error,
    this.accepted,
    this.acceptedParcel,
  });

  /// The order offer waiting for an answer, as the server last sent it.
  final Offer? offer;

  /// The parcel offer waiting for an answer (only when no order offer is).
  final ParcelOffer? parcelOffer;

  /// When [offer] expires, on the device clock: the server's `expires_at`
  /// moved by the difference between the two clocks (from `seconds_left`),
  /// so a phone with a wrong clock still counts down the server's time.
  final DateTime? deadline;
  final bool accepting;
  final bool declining;

  /// Set when an offer left without being taken; cleared by the next offer.
  final OfferOutcome? outcome;

  /// The last accept/decline failed before the server answered (offline,
  /// timeout): the offer stays, the courier may try again.
  final AppFailure? error;

  /// Set once an accept succeeded: the screen opens the delivery.
  final Delivery? accepted;

  /// Set once a parcel accept succeeded: the screen opens the parcel.
  final CourierParcel? acceptedParcel;

  bool get busy => accepting || declining;

  /// Whether an order or a parcel offer waits.
  bool get hasOffer => offer != null || parcelOffer != null;

  /// The waiting offer's id, either kind.
  String? get offerId => offer?.id ?? parcelOffer?.id;

  /// The same offer(s) with another flag set: the deadline keeps counting.
  OfferState _waiting({
    bool accepting = false,
    bool declining = false,
    AppFailure? error,
  }) => OfferState(
    offer: offer,
    parcelOffer: parcelOffer,
    deadline: deadline,
    accepting: accepting,
    declining: declining,
    error: error,
  );

  /// Seconds left at [now], never negative.
  int secondsLeft(DateTime now) {
    final d = deadline;
    if (d == null) {
      return 0;
    }
    final ms = d.difference(now).inMilliseconds;
    return ms <= 0 ? 0 : (ms / 1000).ceil();
  }
}

/// Where screens go when an offer arrives (the deep link controller; tests
/// can read it).
const offerPath = '/offer';

/// The offer waiting for this courier.
///
/// The server is the only source: WebSocket `offer.new` / `offer.revoked`,
/// a high-priority FCM data message ([refresh] from the push service), and a
/// [pollEvery] poll while the courier is online all just reload
/// `GET /courier/offers/current`. A new offer rings ([OfferAlert]) and opens
/// [offerPath]; it stops ringing when answered, taken back or expired.
final offerControllerProvider = NotifierProvider<OfferController, OfferState>(
  OfferController.new,
);

class OfferController extends Notifier<OfferState> {
  static const pollEvery = Duration(seconds: 10);

  late OfferAlert _alert;
  Timer? _poll;
  Timer? _expiry;
  AppLifecycleListener? _lifecycle;
  bool _loading = false;
  bool _again = false;

  DateTime _now() => ref.read(clockProvider)();

  @override
  OfferState build() {
    ref.watch(sessionProvider.select((s) => s is SignedIn ? s.user.id : null));
    // Kept for onDispose, where providers cannot be read.
    final alert = _alert = ref.watch(offerAlertProvider);
    ref.listen(realtimeEventsProvider, (_, next) {
      final type = next.value?.type;
      if (type == 'offer.new' || type == 'offer.revoked') {
        _refreshSoon();
      }
    });
    ref.listen(realtimeReconnectsProvider, (_, _) => _refreshSoon());
    ref.listen(
      courierProfileProvider.select((p) => p.value?.isOnline ?? false),
      (_, online) => _setPolling(online: online),
      fireImmediately: true,
    );
    _lifecycle = AppLifecycleListener(onResume: _refreshSoon);
    ref.onDispose(() {
      _poll?.cancel();
      _expiry?.cancel();
      _lifecycle?.dispose();
      unawaited(alert.stop());
    });
    return const OfferState();
  }

  void _setPolling({required bool online}) {
    _poll?.cancel();
    _poll = null;
    if (online) {
      _poll = Timer.periodic(pollEvery, (_) => unawaited(refresh()));
      _refreshSoon();
    }
  }

  /// [refresh] after the current listener returns (providers cannot be
  /// read inside a listener).
  void _refreshSoon() => unawaited(Future.microtask(refresh));

  /// Reloads the current offer from the server. Calls made while one is
  /// running are folded into one more load after it.
  Future<void> refresh() async {
    if (_loading) {
      _again = true;
      return;
    }
    _loading = true;
    try {
      do {
        _again = false;
        await _load();
      } while (_again && ref.mounted);
    } finally {
      _loading = false;
    }
  }

  Future<void> _load() async {
    if (state.busy || ref.read(sessionProvider) is! SignedIn) {
      return;
    }
    Offer? offer;
    ParcelOffer? parcel;
    try {
      offer = await ref.read(deliveryApiProvider).currentOffer();
    } on AppFailure {
      // The next poll, event or resume tries again.
      return;
    }
    if (!ref.mounted) {
      return;
    }
    if (!_open(offer?.status, offer?.secondsLeft)) {
      offer = null;
      // A courier gets one offer at a time: a parcel only when no order
      // waits.
      try {
        parcel = await ref.read(courierParcelApiProvider).currentOffer();
        if (!_open(parcel?.status, parcel?.secondsLeft)) {
          parcel = null;
        }
      } on AppFailure {
        if (state.parcelOffer != null) {
          // Keep the parcel offer on screen until the server says.
          return;
        }
      }
    }
    if (!ref.mounted || state.busy) {
      return;
    }
    final shownId = state.offerId;
    final nextId = offer?.id ?? parcel?.id;
    if (nextId == null) {
      if (shownId != null) {
        _gone(OfferOutcome.expired);
      }
      return;
    }
    if (shownId == nextId) {
      // Same offer: keep the deadline already counting, take fresh details.
      state = OfferState(
        offer: offer,
        parcelOffer: parcel,
        deadline: state.deadline,
      );
      return;
    }
    _show(offer: offer, parcel: parcel);
  }

  static bool _open(String? status, int? secondsLeft) =>
      status == 'offered' && (secondsLeft ?? 0) > 0;

  void _show({Offer? offer, ParcelOffer? parcel}) {
    final id = offer?.id ?? parcel!.id;
    final seconds = offer?.secondsLeft ?? parcel!.secondsLeft;
    final deadline = _now().add(Duration(seconds: seconds));
    state = OfferState(offer: offer, parcelOffer: parcel, deadline: deadline);
    _expiry?.cancel();
    _expiry = Timer(deadline.difference(_now()), () => _expired(id));
    unawaited(
      _alert.ring(
        shortCode: offer?.shortCode ?? parcel!.shortCode,
        // The notification counts on the device clock too.
        until: DateTime.now().add(deadline.difference(_now())),
        strings: ref.read(courierStringsProvider),
      ),
    );
    ref.read(deepLinkProvider.notifier).open(offerPath);
  }

  void _expired(String offerId) {
    if (!ref.mounted || state.offerId != offerId || state.busy) {
      return;
    }
    _gone(OfferOutcome.expired);
    // A next offer may already be waiting.
    unawaited(refresh());
  }

  void _gone(OfferOutcome? outcome) {
    _expiry?.cancel();
    _expiry = null;
    unawaited(_alert.stop());
    state = OfferState(outcome: outcome);
  }

  /// `POST /courier/offers/{id}/accept`. On success [OfferState.accepted]
  /// holds the delivery. A lost answer (offline, timeout) is checked against
  /// `GET /courier/deliveries/current`, since the accept may have gone
  /// through: accepting is never sent twice blindly.
  Future<void> accept() async {
    final parcel = state.parcelOffer;
    if (parcel != null && !state.busy) {
      return _acceptParcel(parcel);
    }
    final offer = state.offer;
    if (offer == null || state.busy) {
      return;
    }
    unawaited(_alert.stop());
    state = state._waiting(accepting: true);
    final api = ref.read(deliveryApiProvider);
    try {
      final delivery = await api.acceptOffer(offer.id);
      _accepted(delivery);
    } on ServerFailure catch (f) {
      final outcome = _outcomeOf(f);
      // OFFER_EXPIRED / COURIER_BUSY also answer a repeat of an accept that
      // went through: the delivery then shows that this courier has it.
      final mine = await _myDelivery(offer.orderId);
      if (mine != null) {
        _accepted(mine);
      } else if (ref.mounted) {
        _gone(outcome);
        unawaited(refresh());
      }
    } on AppFailure catch (f) {
      final mine = await _myDelivery(offer.orderId);
      if (mine != null) {
        _accepted(mine);
      } else if (ref.mounted) {
        state = state._waiting(error: f);
      }
    }
  }

  /// [accept] for a parcel offer: the same answers, checked against
  /// `GET /courier/parcels/current` when the answer is lost.
  Future<void> _acceptParcel(ParcelOffer offer) async {
    unawaited(_alert.stop());
    state = state._waiting(accepting: true);
    final api = ref.read(courierParcelApiProvider);
    try {
      _acceptedParcel(await api.acceptOffer(offer.id));
    } on ServerFailure catch (f) {
      final mine = await _myParcel(offer.parcelId);
      if (mine != null) {
        _acceptedParcel(mine);
      } else if (ref.mounted) {
        _gone(_outcomeOf(f));
        unawaited(refresh());
      }
    } on AppFailure catch (f) {
      final mine = await _myParcel(offer.parcelId);
      if (mine != null) {
        _acceptedParcel(mine);
      } else if (ref.mounted) {
        state = state._waiting(error: f);
      }
    }
  }

  static OfferOutcome _outcomeOf(ServerFailure f) => switch (f.code) {
    'ALREADY_ASSIGNED' => OfferOutcome.taken,
    'COURIER_BUSY' => OfferOutcome.busy,
    'COURIER_NOT_AVAILABLE' => OfferOutcome.notAvailable,
    _ => OfferOutcome.expired,
  };

  Future<CourierParcel?> _myParcel(String parcelId) async {
    try {
      final current = await ref.read(courierParcelApiProvider).current();
      return current?.id == parcelId ? current : null;
    } on AppFailure {
      return null;
    }
  }

  void _acceptedParcel(CourierParcel parcel) {
    if (!ref.mounted) {
      return;
    }
    _expiry?.cancel();
    _expiry = null;
    unawaited(_alert.stop());
    state = OfferState(acceptedParcel: parcel);
    unawaited(ref.read(shiftProvider.notifier).refresh());
  }

  Future<Delivery?> _myDelivery(String orderId) async {
    try {
      final current = await ref.read(deliveryApiProvider).currentDelivery();
      return current?.orderId == orderId ? current : null;
    } on AppFailure {
      return null;
    }
  }

  void _accepted(Delivery delivery) {
    if (!ref.mounted) {
      return;
    }
    _expiry?.cancel();
    _expiry = null;
    unawaited(_alert.stop());
    state = OfferState(accepted: delivery);
    // Part 1's tracker switches to high accuracy for the delivery.
    unawaited(ref.read(shiftProvider.notifier).refresh());
  }

  /// `POST /courier/offers/{id}/decline` with [reason]. An offer that is
  /// already gone on the server counts as declined.
  Future<void> decline(String reason) async {
    final id = state.offerId;
    if (id == null || state.busy) {
      return;
    }
    final isParcel = state.parcelOffer != null;
    unawaited(_alert.stop());
    state = state._waiting(declining: true);
    try {
      if (isParcel) {
        await ref.read(courierParcelApiProvider).declineOffer(id, reason);
      } else {
        await ref.read(deliveryApiProvider).declineOffer(id, reason);
      }
      if (ref.mounted) {
        _gone(null);
      }
    } on ServerFailure {
      if (ref.mounted) {
        _gone(null);
      }
    } on AppFailure catch (f) {
      if (ref.mounted) {
        state = state._waiting(error: f);
      }
      return;
    }
    unawaited(refresh());
  }

  /// The screen showed [OfferState.outcome] or opened the accepted delivery.
  void clearOutcome() {
    if (!state.busy && !state.hasOffer) {
      state = const OfferState();
    }
  }
}
