import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../location/delivery_location.dart';
import '../location/place_providers.dart';
import '../location/place_search.dart';
import '../providers.dart';
import 'delivery_map.dart';
import 'zone_check.dart';

/// A new saved address: place search, a draggable pin, "use my location", the
/// address, a landmark (how couriers find a door in Adama), instructions and
/// a label. The pin is checked with `/zones/check` after each move; Save is
/// off outside the delivery area. Pops with the saved [Address].
class AddressFormScreen extends ConsumerStatefulWidget {
  const AddressFormScreen({super.key});

  /// Waits this long after the last pin move before checking the zone.
  static const zoneCheckDelay = Duration(milliseconds: 400);

  @override
  ConsumerState<AddressFormScreen> createState() => _AddressFormScreenState();
}

class _AddressFormScreenState extends ConsumerState<AddressFormScreen> {
  final _text = TextEditingController();
  final _landmark = TextEditingController();
  final _instructions = TextEditingController();
  late GeoPoint _pin =
      ref.read(deliveryLocationProvider)?.point ?? GeoPoint.adama;

  /// The point whose zone is checked; trails [_pin] by [zoneCheckDelay].
  late GeoPoint _checked = _pin;
  Timer? _debounce;
  AddressLabel _label = AddressLabel.home;
  bool _locating = false;
  bool _saving = false;
  bool _showErrors = false;
  AppFailure? _saveFailure;

  @override
  void dispose() {
    _debounce?.cancel();
    _text.dispose();
    _landmark.dispose();
    _instructions.dispose();
    super.dispose();
  }

  void _movePin(GeoPoint p) {
    setState(() => _pin = p);
    _debounce?.cancel();
    _debounce = Timer(AddressFormScreen.zoneCheckDelay, () {
      if (mounted) {
        setState(() => _checked = _pin);
      }
    });
  }

  void _goTo(Place place) {
    _movePin(GeoPoint(place.lat, place.lng));
    if (_text.text.trim().isEmpty) {
      _text.text = place.name;
    }
  }

  Future<void> _useMyLocation() async {
    setState(() => _locating = true);
    try {
      final service = ref.read(locationServiceProvider);
      final access = await service.requestAccess();
      if (access != LocationAccess.granted) {
        throw LocationUnavailable(access);
      }
      final p = await service.currentPosition();
      if (mounted) {
        _movePin(p);
      }
    } on Exception {
      if (mounted) {
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(SnackBar(content: Text(context.l10n.addressNoLocation)));
      }
    } finally {
      if (mounted) {
        setState(() => _locating = false);
      }
    }
  }

  static String? _optional(TextEditingController c) {
    final v = c.text.trim();
    return v.isEmpty ? null : v;
  }

  Future<void> _save() async {
    setState(() => _showErrors = true);
    final text = _optional(_text);
    if (text == null) {
      return;
    }
    setState(() {
      _saving = true;
      _saveFailure = null;
    });
    try {
      final address = await ref
          .read(addressApiProvider)
          .create(
            label: _label,
            latitude: _pin.latitude,
            longitude: _pin.longitude,
            addressText: text,
            landmark: _optional(_landmark),
            instructions: _optional(_instructions),
          );
      ref.invalidate(savedAddressesProvider);
      if (mounted) {
        context.pop(address);
      }
    } on AppFailure catch (f) {
      if (mounted && f is! CancelledFailure) {
        setState(() => _saveFailure = f);
      }
    } finally {
      if (mounted) {
        setState(() => _saving = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final text = Theme.of(context).textTheme;
    // Checking while the pin moves or the request runs.
    final zone = _checked == _pin
        ? ref.watch(zoneCheckProvider(_checked))
        : const AsyncLoading<bool>();
    final inside = zone.value ?? false;
    final failure = _saveFailure;
    return Scaffold(
      appBar: AppBar(title: Text(l.addressNewTitle)),
      body: ConnectivityBanner(
        child: ListView(
          children: [
            SizedBox(
              height: 400,
              child: PlaceSearch(
                near: () => _pin,
                onSelected: _goTo,
                child: Stack(
                  children: [
                    DeliveryMap(pin: _pin, onPinChanged: _movePin),
                    Positioned(
                      right: AdamaGoSpace.s16,
                      bottom: AdamaGoSpace.s24,
                      child: FloatingActionButton.small(
                        heroTag: null,
                        tooltip: l.locationUseCurrent,
                        onPressed: _locating ? null : _useMyLocation,
                        child: _locating
                            ? const SizedBox.square(
                                dimension: 20,
                                child: CircularProgressIndicator(
                                  strokeWidth: 2.5,
                                ),
                              )
                            : const Icon(AgIcons.crosshair),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(AdamaGoSpace.s16),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    pinLabel(l, ref.watch(pinNameProvider(_checked))),
                    style: text.titleSmall,
                  ),
                  const SizedBox(height: AdamaGoSpace.s4),
                  Text(
                    l.addressMapHint,
                    style: text.bodySmall!.copyWith(color: c.textSecondary),
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  _ZoneStatus(
                    zone: zone,
                    onRetry: () => ref.invalidate(zoneCheckProvider(_checked)),
                  ),
                  const SizedBox(height: AdamaGoSpace.s16),
                  AgTextField(
                    label: l.addressFieldLandmark,
                    hint: l.addressFieldLandmarkHint,
                    helper: l.addressFieldLandmarkHelper,
                    controller: _landmark,
                    textInputAction: TextInputAction.next,
                    inputFormatters: [LengthLimitingTextInputFormatter(200)],
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  ListenableBuilder(
                    listenable: _text,
                    builder: (context, _) => AgTextField(
                      label: l.addressFieldText,
                      hint: l.addressFieldTextHint,
                      controller: _text,
                      error: _showErrors && _text.text.trim().isEmpty
                          ? l.addressFieldTextRequired
                          : null,
                      textInputAction: TextInputAction.next,
                      inputFormatters: [LengthLimitingTextInputFormatter(500)],
                    ),
                  ),
                  const SizedBox(height: AdamaGoSpace.s12),
                  AgTextField(
                    label: l.addressFieldInstructions,
                    hint: l.addressFieldInstructionsHint,
                    controller: _instructions,
                    maxLines: 3,
                    inputFormatters: [LengthLimitingTextInputFormatter(500)],
                  ),
                  const SizedBox(height: AdamaGoSpace.s16),
                  Text(l.addressLabelTitle, style: text.titleSmall),
                  const SizedBox(height: AdamaGoSpace.s8),
                  Wrap(
                    spacing: AdamaGoSpace.s8,
                    children: [
                      for (final label in const [
                        AddressLabel.home,
                        AddressLabel.work,
                        AddressLabel.other,
                      ])
                        AgChip(
                          label: addressLabel(l, label),
                          selected: _label == label,
                          onSelected: (_) => setState(() => _label = label),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (failure != null) ...[
                AgBanner(tone: StatusTone.error, message: failure.message(l)),
                const SizedBox(height: AdamaGoSpace.s12),
              ],
              AgButton(
                label: l.addressSave,
                icon: AgIcons.mapPin,
                expand: true,
                loading: _saving,
                onPressed: inside && !zone.isLoading ? _save : null,
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Checking / outside the delivery area / the check failed. Nothing when
/// the point is served.
class _ZoneStatus extends StatelessWidget {
  const _ZoneStatus({required this.zone, required this.onRetry});

  final AsyncValue<bool> zone;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    if (zone.isLoading) {
      return Row(
        children: [
          const SizedBox.square(
            dimension: 16,
            child: CircularProgressIndicator(strokeWidth: 2),
          ),
          const SizedBox(width: AdamaGoSpace.s8),
          Expanded(child: Text(l.addressCheckingZone)),
        ],
      );
    }
    if (zone.hasError) {
      return AgBanner(
        tone: StatusTone.error,
        message: AppFailure.from(zone.error!).message(l),
        actionLabel: l.commonRetry,
        onAction: onRetry,
      );
    }
    if (zone.value == false) {
      return AgBanner(tone: StatusTone.error, message: l.addressOutsideZone);
    }
    return const SizedBox.shrink();
  }
}
