import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../providers.dart';
import 'delivery_location.dart';
import 'place_providers.dart';

/// Delivery location: during onboarding (no location yet) and from the
/// home address bar. Explains why the app asks for location, then offers the
/// phone's location, a pin on the map, or a saved address. When location
/// access is refused, it says so and points to the map and saved addresses.
class LocationScreen extends ConsumerStatefulWidget {
  const LocationScreen({super.key});

  @override
  ConsumerState<LocationScreen> createState() => _LocationScreenState();
}

/// Why the phone's location could not be used.
enum _Problem { denied, deniedForever, serviceOff, noFix }

class _LocationScreenState extends ConsumerState<LocationScreen> {
  bool _locating = false;
  _Problem? _problem;

  LocationService get _service => ref.read(locationServiceProvider);

  Future<void> _useDeviceLocation() async {
    setState(() {
      _locating = true;
      _problem = null;
    });
    try {
      final access = await _service.requestAccess();
      if (access != LocationAccess.granted) {
        _fail(_problemOf(access));
        return;
      }
      final point = await _service.currentPosition();
      _done(DeliveryLocation(point: point, source: LocationSource.device));
    } on LocationUnavailable catch (e) {
      final access = e.access;
      _fail(access == null ? _Problem.noFix : _problemOf(access));
    } on Exception {
      _fail(_Problem.noFix);
    }
  }

  static _Problem _problemOf(LocationAccess access) => switch (access) {
    LocationAccess.deniedForever => _Problem.deniedForever,
    LocationAccess.serviceDisabled => _Problem.serviceOff,
    LocationAccess.denied || LocationAccess.granted => _Problem.denied,
  };

  void _fail(_Problem problem) {
    if (mounted) {
      setState(() {
        _locating = false;
        _problem = problem;
      });
    }
  }

  Future<void> _pickOnMap() async {
    final start = ref.read(deliveryLocationProvider)?.point;
    final picked = await context.push<PickedPoint>(
      '/location/map',
      extra: start,
    );
    if (picked != null) {
      _done(
        DeliveryLocation(
          point: picked.point,
          source: LocationSource.map,
          addressText: picked.name,
        ),
      );
    }
  }

  void _done(DeliveryLocation location) {
    if (!mounted) {
      return;
    }
    setState(() => _locating = false);
    ref.read(deliveryLocationProvider.notifier).set(location);
    // Onboarding has nothing to go back to.
    if (context.canPop()) {
      context.pop();
    } else {
      context.go('/');
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    final problem = _problem;
    return Scaffold(
      appBar: AppBar(),
      body: ConnectivityBanner(
        child: CustomScrollView(
          slivers: [
            SliverPadding(
              padding: const EdgeInsets.fromLTRB(
                AdamaGoSpace.s16,
                0,
                AdamaGoSpace.s16,
                AdamaGoSpace.s16,
              ),
              sliver: SliverList.list(
                children: [
                  Icon(AgIcons.mapPin, size: 48, color: c.text),
                  const SizedBox(height: AdamaGoSpace.s16),
                  Text(l.locationTitle, style: text.headlineMedium),
                  const SizedBox(height: AdamaGoSpace.s8),
                  Text(
                    l.locationBody,
                    style: text.bodyMedium!.copyWith(color: c.textSecondary),
                  ),
                  if (problem != null) ...[
                    const SizedBox(height: AdamaGoSpace.s16),
                    _ProblemBanner(
                      problem: problem,
                      onOpenSettings: () => unawaited(
                        _service.openSettings(
                          problem == _Problem.serviceOff
                              ? LocationAccess.serviceDisabled
                              : LocationAccess.deniedForever,
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: AdamaGoSpace.s24),
                  AgButton(
                    label: l.locationUseCurrent,
                    icon: AgIcons.crosshair,
                    onPressed: _useDeviceLocation,
                    loading: _locating,
                    expand: true,
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  AgButton(
                    label: l.locationPickOnMap,
                    icon: AgIcons.mapTrifold,
                    onPressed: _locating ? null : _pickOnMap,
                    variant: AgButtonVariant.secondary,
                    expand: true,
                  ),
                  const SizedBox(height: AdamaGoSpace.s32),
                  Text(l.locationSavedAddresses, style: text.titleMedium),
                  const SizedBox(height: AdamaGoSpace.s8),
                ],
              ),
            ),
            _SavedAddresses(
              selectedId: ref.watch(deliveryLocationProvider)?.addressId,
              onSelected: (a) => _done(DeliveryLocation.fromAddress(a)),
            ),
            const SliverToBoxAdapter(child: SizedBox(height: AdamaGoSpace.s24)),
          ],
        ),
      ),
    );
  }
}

class _ProblemBanner extends StatelessWidget {
  const _ProblemBanner({required this.problem, required this.onOpenSettings});

  final _Problem problem;
  final VoidCallback onOpenSettings;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final settings =
        problem == _Problem.deniedForever || problem == _Problem.serviceOff;
    return AgBanner(
      tone: StatusTone.warning,
      message: switch (problem) {
        _Problem.denied => l.locationDenied,
        _Problem.deniedForever => l.locationDeniedForever,
        _Problem.serviceOff => l.locationServiceOff,
        _Problem.noFix => l.locationNoFix,
      },
      actionLabel: settings ? l.locationOpenSettings : null,
      onAction: settings ? onOpenSettings : null,
    );
  }
}

/// The saved addresses as a sliver: loading, error, empty or the list.
class _SavedAddresses extends ConsumerWidget {
  const _SavedAddresses({required this.selectedId, required this.onSelected});

  final String? selectedId;
  final ValueChanged<Address> onSelected;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final addresses = ref.watch(savedAddressesProvider);
    const padding = EdgeInsets.symmetric(horizontal: AdamaGoSpace.s16);
    if (addresses.hasValue) {
      final list = addresses.requireValue;
      if (list.isEmpty) {
        return SliverPadding(
          padding: padding,
          sliver: SliverToBoxAdapter(
            child: Text(
              l.locationNoSavedAddresses,
              style: Theme.of(context).textTheme.bodyMedium!
                  .copyWith(color: c.textSecondary),
            ),
          ),
        );
      }
      return SliverList.builder(
        itemCount: list.length,
        itemBuilder: (context, i) {
          final a = list[i];
          final landmark = a.landmark;
          return ListTile(
            contentPadding: padding,
            leading: Icon(switch (a.label) {
              AddressLabel.home => AgIcons.house,
              AddressLabel.work => AgIcons.briefcase,
              _ => AgIcons.mapPin,
            }, color: c.text),
            title: Text(addressLabel(l, a.label)),
            subtitle: Text(
              landmark == null ? a.addressText : '${a.addressText}\n$landmark',
            ),
            isThreeLine: landmark != null,
            trailing: a.id == selectedId
                ? Icon(AgIcons.checkCircle, color: c.success)
                : null,
            onTap: () => onSelected(a),
          );
        },
      );
    }
    if (addresses.hasError) {
      final failure = AppFailure.from(addresses.error!);
      return SliverPadding(
        padding: padding,
        sliver: SliverToBoxAdapter(
          child: AgBanner(
            tone: StatusTone.error,
            message: failure.message(l),
            actionLabel: l.commonRetry,
            onAction: () => ref.invalidate(savedAddressesProvider),
          ),
        ),
      );
    }
    return SliverPadding(
      padding: padding,
      sliver: SliverList.list(
        children: const [
          AgSkeleton(height: 56),
          SizedBox(height: AdamaGoSpace.s8),
          AgSkeleton(height: 56),
        ],
      ),
    );
  }
}
