import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';
import 'package:wakelock_plus/wakelock_plus.dart';

import '../delivery/delivery_controller.dart';
import '../delivery/delivery_models.dart';
import '../delivery/part2_common.dart';
import '../parcels/parcel_controller.dart';
import '../parcels/parcel_models.dart';
import '../parcels/parcel_screen.dart';
import '../providers.dart';
import 'mini_map.dart';
import 'offer_controller.dart';

/// Turns the screen wake lock on and off (a no-op in tests).
final wakeLockProvider = Provider<void Function({required bool on})>(
  (ref) =>
      ({required bool on}) =>
          unawaited(WakelockPlus.toggle(enable: on).catchError((Object _) {})),
);

/// `/offer`: the incoming offer, full screen.
///
/// Opens when an offer arrives (from any screen). Keeps the screen on while
/// the offer waits. When the offer is taken, the delivery opens; when it
/// expires or goes to someone else, the screen says so.
class OfferScreen extends ConsumerStatefulWidget {
  const OfferScreen({super.key});

  @override
  ConsumerState<OfferScreen> createState() => _OfferScreenState();
}

class _OfferScreenState extends ConsumerState<OfferScreen> {
  late final void Function({required bool on}) _wakeLock;

  @override
  void initState() {
    super.initState();
    _wakeLock = ref.read(wakeLockProvider);
    _wakeLock(on: true);
  }

  @override
  void dispose() {
    _wakeLock(on: false);
    super.dispose();
  }

  void _leave() {
    ref.read(offerControllerProvider.notifier).clearOutcome();
    if (context.canPop()) {
      context.pop();
    } else {
      context.go('/');
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(offerControllerProvider.select((s) => s.accepted), (_, d) {
      if (d != null) {
        ref.read(deliveryControllerProvider.notifier).show(d);
        ref.read(offerControllerProvider.notifier).clearOutcome();
        context.pushReplacement(deliveryPath);
      }
    });
    ref.listen(offerControllerProvider.select((s) => s.acceptedParcel), (_, p) {
      if (p != null) {
        ref.read(parcelControllerProvider.notifier).show(p);
        ref.read(offerControllerProvider.notifier).clearOutcome();
        context.pushReplacement(parcelPath);
      }
    });
    ref.listen(offerControllerProvider, (before, next) {
      // Declined: nothing more to say, back to where the courier was.
      final declined =
          (before?.hasOffer ?? false) &&
          !next.hasOffer &&
          next.outcome == null &&
          next.accepted == null &&
          next.acceptedParcel == null;
      if (declined) {
        _leave();
      }
    });
    final state = ref.watch(offerControllerProvider);
    final s = ref.watch(courierStringsProvider);
    final offer = state.offer;
    final parcel = state.parcelOffer;
    final Widget body;
    if (offer != null) {
      body = _OfferCard(offer: offer, state: state);
    } else if (parcel != null) {
      body = _ParcelOfferCard(offer: parcel, state: state);
    } else if (state.outcome != null ||
        (state.accepted == null && state.acceptedParcel == null)) {
      body = AgEmptyState(
        icon: AgIcons.timer,
        title: switch (state.outcome) {
          OfferOutcome.taken => s.offerTaken,
          OfferOutcome.busy => s.offerBusy,
          OfferOutcome.notAvailable => s.offerNotAvailable,
          OfferOutcome.expired || null => s.offerExpired,
        },
        actionLabel: s.backToHome,
        onAction: _leave,
      );
    } else {
      body = const AgLoadingState();
    }
    return PopScope(
      // Back while an offer waits does not answer it: the screen comes back
      // with the next poll. Leaving is allowed.
      onPopInvokedWithResult: (didPop, _) {
        if (didPop) {
          ref.read(offerControllerProvider.notifier).clearOutcome();
        }
      },
      child: Scaffold(
        appBar: AppBar(title: Text(s.offerTitle)),
        body: SafeArea(child: body),
      ),
    );
  }
}

/// Where the active delivery opens (part 2 routes).
const deliveryPath = '/delivery';

/// Asks why, then declines the waiting offer (either kind).
Future<void> _decline(BuildContext context, WidgetRef ref) async {
  final s = ref.read(courierStringsProvider);
  final reason = await showAgBottomSheet<String>(
    context: context,
    title: s.offerDeclineTitle,
    body: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        for (final (code, label) in [
          ('too_far', s.declineReasonTooFar),
          ('low_earning', s.declineReasonLowEarning),
          ('taking_a_break', s.declineReasonBreak),
          ('other', s.declineReasonOther),
        ])
          ListTile(
            title: Text(label),
            onTap: () => Navigator.of(context).pop(code),
          ),
      ],
    ),
  );
  if (reason != null) {
    await ref.read(offerControllerProvider.notifier).decline(reason);
  }
}

/// Decline and Accept, at the bottom of either offer card.
class _OfferActions extends ConsumerWidget {
  const _OfferActions({required this.state});

  final OfferState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final controller = ref.read(offerControllerProvider.notifier);
    return Padding(
      padding: const EdgeInsets.all(AdamaGoSpace.s16),
      child: Row(
        children: [
          Expanded(
            child: AgButton(
              key: const ValueKey('offer-decline'),
              label: s.offerDecline,
              variant: AgButtonVariant.secondary,
              size: AgButtonSize.large,
              loading: state.declining,
              onPressed: state.busy ? null : () => _decline(context, ref),
            ),
          ),
          const SizedBox(width: AdamaGoSpace.s12),
          Expanded(
            flex: 2,
            child: AgButton(
              key: const ValueKey('offer-accept'),
              label: s.offerAccept,
              size: AgButtonSize.large,
              loading: state.accepting,
              onPressed: state.busy ? null : controller.accept,
            ),
          ),
        ],
      ),
    );
  }
}

class _OfferCard extends ConsumerWidget {
  const _OfferCard({required this.offer, required this.state});

  final Offer offer;
  final OfferState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final theme = Theme.of(context).textTheme;
    final error = state.error;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              _Countdown(deadline: state.deadline, total: offer.secondsLeft),
              const SizedBox(height: AdamaGoSpace.s16),
              Text(s.offerYouEarn, style: theme.bodyMedium),
              Text(
                moneyText(ref, offer.earning),
                key: const ValueKey('offer-earning'),
                style: AdamaGoText.tabular(
                  theme.headlineMedium ?? const TextStyle(),
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              MiniMap(
                pickup: LatLng(
                  offer.merchant.latitude,
                  offer.merchant.longitude,
                ),
                dropOff: LatLng(
                  offer.dropOff.latitude,
                  offer.dropOff.longitude,
                ),
                pickupLabel: s.pickupLabel,
                dropOffLabel: s.dropOffLabel,
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              Row(
                children: [
                  Expanded(
                    child: _Fact(
                      label: s.offerToPickup,
                      value: s.distanceKm(kmText(offer.distanceToMerchantM)),
                    ),
                  ),
                  Expanded(
                    child: _Fact(
                      label: s.offerDeliveryDistance,
                      value: s.distanceKm(kmText(offer.deliveryDistanceM)),
                    ),
                  ),
                  Expanded(
                    child: _Fact(
                      label: offer.shortCode,
                      value: s.offerItems(offer.itemCount),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(AgIcons.storefront, color: c.brand),
                title: Text(offer.merchant.name),
                subtitle: Text(offer.merchant.addressText),
              ),
              if (error != null) ...[
                const SizedBox(height: AdamaGoSpace.s8),
                AgBanner(message: error.message(l), tone: StatusTone.error),
              ],
            ],
          ),
        ),
        _OfferActions(state: state),
      ],
    );
  }
}

/// A parcel offer: the "Package" label, its size (icon and limits), the
/// pickup and drop-off areas, distances and the earning. Addresses and
/// phones come after accepting.
class _ParcelOfferCard extends ConsumerWidget {
  const _ParcelOfferCard({required this.offer, required this.state});

  final ParcelOffer offer;
  final OfferState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = ref.watch(courierStringsProvider);
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final theme = Theme.of(context).textTheme;
    final error = state.error;
    return Column(
      key: const ValueKey('parcel-offer'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: ListView(
            padding: const EdgeInsets.all(AdamaGoSpace.s16),
            children: [
              _Countdown(deadline: state.deadline, total: offer.secondsLeft),
              const SizedBox(height: AdamaGoSpace.s16),
              Align(
                alignment: AlignmentDirectional.centerStart,
                child: AgStatusPill(
                  key: const ValueKey('parcel-offer-label'),
                  label: s.parcelLabel,
                  icon: AgIcons.package,
                  tone: StatusTone.info,
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s8),
              Text(s.offerYouEarn, style: theme.bodyMedium),
              Text(
                moneyText(ref, offer.earning),
                key: const ValueKey('offer-earning'),
                style: AdamaGoText.tabular(
                  theme.headlineMedium ?? const TextStyle(),
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              AgCard(
                child: Row(
                  children: [
                    Icon(
                      parcelSizeIcon(offer.size),
                      key: const ValueKey('parcel-offer-size-icon'),
                      size: 40,
                      color: c.brand,
                    ),
                    const SizedBox(width: AdamaGoSpace.s12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            parcelSizeLabel(l, offer.size),
                            key: const ValueKey('parcel-offer-size'),
                            style: theme.titleMedium,
                          ),
                          Text(
                            parcelSizeLimits(l, offer.size),
                            key: const ValueKey('parcel-offer-limits'),
                            style: theme.bodySmall,
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              MiniMap(
                pickup: LatLng(offer.pickup.latitude, offer.pickup.longitude),
                dropOff: LatLng(
                  offer.dropoff.latitude,
                  offer.dropoff.longitude,
                ),
                pickupLabel: s.pickupLabel,
                dropOffLabel: s.dropOffLabel,
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              Row(
                children: [
                  Expanded(
                    child: _Fact(
                      label: s.offerToPickup,
                      value: s.distanceKm(kmText(offer.distanceToPickupM)),
                    ),
                  ),
                  Expanded(
                    child: _Fact(
                      label: s.offerDeliveryDistance,
                      value: s.distanceKm(kmText(offer.distanceM)),
                    ),
                  ),
                  Expanded(
                    child: _Fact(
                      label: s.parcelCodeLabel,
                      value: offer.shortCode,
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AdamaGoSpace.s16),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(AgIcons.mapPin, color: c.brand),
                title: Text(s.pickupLabel),
                subtitle: Text(offer.pickup.areaName ?? s.parcelAreaUnknown),
              ),
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: Icon(AgIcons.mapPin, color: c.success),
                title: Text(s.dropOffLabel),
                subtitle: Text(offer.dropoff.areaName ?? s.parcelAreaUnknown),
              ),
              Text(s.parcelOfferAddressesLater, style: theme.bodySmall),
              if (error != null) ...[
                const SizedBox(height: AdamaGoSpace.s8),
                AgBanner(message: error.message(l), tone: StatusTone.error),
              ],
            ],
          ),
        ),
        _OfferActions(state: state),
      ],
    );
  }
}

class _Fact extends StatelessWidget {
  const _Fact({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: theme.bodySmall),
        Text(value, style: theme.titleMedium),
      ],
    );
  }
}

/// Seconds left to [deadline] (device clock, from the server's expiry),
/// with a bar that empties. Redraws every 250 ms.
class _Countdown extends ConsumerStatefulWidget {
  const _Countdown({required this.deadline, required this.total});

  final DateTime? deadline;

  /// Seconds left when the offer arrived: the bar's full length.
  final int total;

  @override
  ConsumerState<_Countdown> createState() => _CountdownState();
}

class _CountdownState extends ConsumerState<_Countdown> {
  Timer? _tick;

  @override
  void initState() {
    super.initState();
    _tick = Timer.periodic(const Duration(milliseconds: 250), (_) {
      if (mounted) {
        setState(() {});
      }
    });
  }

  @override
  void dispose() {
    _tick?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = ref.watch(courierStringsProvider);
    final c = AdamaGoColors.of(context);
    final now = ref.read(clockProvider)();
    final d = widget.deadline;
    final ms = d == null ? 0 : d.difference(now).inMilliseconds;
    final seconds = ms <= 0 ? 0 : (ms / 1000).ceil();
    final total = widget.total <= 0 ? 1 : widget.total;
    final fraction = (ms / (total * 1000)).clamp(0.0, 1.0);
    final urgent = seconds <= 10;
    return Semantics(
      liveRegion: true,
      label: s.offerSecondsLeftLabel(seconds),
      child: ExcludeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              s.offerSecondsLeft(seconds),
              key: const ValueKey('offer-countdown'),
              textAlign: TextAlign.center,
              style: AdamaGoText.tabular(
                Theme.of(context).textTheme.displaySmall ?? const TextStyle(),
              ).copyWith(color: urgent ? c.error : c.text),
            ),
            const SizedBox(height: AdamaGoSpace.s8),
            LinearProgressIndicator(
              value: fraction,
              color: urgent ? c.error : c.brand,
              backgroundColor: c.surface2,
              minHeight: 6,
            ),
          ],
        ),
      ),
    );
  }
}
