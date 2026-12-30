import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';

import '../address/zone_check.dart';
import 'place_providers.dart';
import 'place_search.dart';

/// Pick the delivery point: search for a place, then move the map under a
/// fixed centre pin to the exact door. The point is named and checked with
/// `/zones/check` after each move; it cannot be chosen outside the delivery
/// area. Pops with a [PickedPoint]. Works without location access; "Go to my
/// location" is offered and simply does nothing useful without it.
class MapPickerScreen extends ConsumerStatefulWidget {
  const MapPickerScreen({super.key, this.initial, this.title});

  /// Where the map starts; Adama city centre when null.
  final GeoPoint? initial;

  /// The app bar's title; "Pick delivery location" when null.
  final String? title;

  /// Waits this long after the last move before naming and checking the point.
  static const settleDelay = Duration(milliseconds: 400);

  @override
  ConsumerState<MapPickerScreen> createState() => _MapPickerScreenState();
}

class _MapPickerScreenState extends ConsumerState<MapPickerScreen> {
  static const _zoom = 16.0;
  static const _pinSize = 48.0;

  /// A pin this far from the place searched for is still at that place.
  static const _samePlaceMetres = 150.0;

  final _map = MapController();
  late LatLng _center = _latLng(widget.initial ?? GeoPoint.adama);
  bool _locating = false;
  Place? _place;

  /// The point named and checked; trails [_center] by the settle delay.
  late LatLng _settled = _center;
  Timer? _timer;

  static LatLng _latLng(GeoPoint p) => LatLng(p.latitude, p.longitude);

  @override
  void dispose() {
    _timer?.cancel();
    _map.dispose();
    super.dispose();
  }

  static GeoPoint _geoPoint(LatLng p) => GeoPoint(p.latitude, p.longitude);

  void _moved(LatLng center) {
    if (center == _center) {
      return;
    }
    _center = center;
    _timer?.cancel();
    _timer = Timer(MapPickerScreen.settleDelay, () {
      if (mounted) {
        setState(() => _settled = _center);
      }
    });
  }

  void _goTo(Place place) {
    _place = place;
    _map.move(LatLng(place.lat, place.lng), _zoom);
  }

  /// The searched place's name while the pin is still at that place.
  String? _placeName(LatLng at) {
    final place = _place;
    if (place == null) {
      return null;
    }
    final away = const Distance()(LatLng(place.lat, place.lng), at);
    return away <= _samePlaceMetres ? place.name : null;
  }

  Future<void> _goToMyLocation() async {
    setState(() => _locating = true);
    try {
      final service = ref.read(locationServiceProvider);
      if (await service.requestAccess() == LocationAccess.granted) {
        final p = await service.currentPosition();
        _map.move(_latLng(p), _zoom);
      }
    } on Exception {
      // No fix: the customer moves the map by hand.
    } finally {
      if (mounted) {
        setState(() => _locating = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l = context.l10n;
    final c = AdamaGoColors.of(context);
    final config = ref.watch(appConfigProvider);
    final text = Theme.of(context).textTheme;
    final settled = _geoPoint(_settled);
    // Unknown (checking, offline) does not block: the server checks again.
    final outside = ref.watch(zoneCheckProvider(settled)).value == false;
    final name =
        _placeName(_settled) ??
        pinLabel(l, ref.watch(pinNameProvider(settled)));
    return Scaffold(
      appBar: AppBar(title: Text(widget.title ?? l.locationMapTitle)),
      body: ConnectivityBanner(
        child: PlaceSearch(
          near: () => _geoPoint(_center),
          onSelected: _goTo,
          child: Stack(
            children: [
              FlutterMap(
                mapController: _map,
                options: MapOptions(
                  initialCenter: _center,
                  initialZoom: _zoom,
                  minZoom: 5,
                  maxZoom: 19,
                  interactionOptions: const InteractionOptions(
                    flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
                  ),
                  onPositionChanged: (camera, _) => _moved(camera.center),
                ),
                children: [
                  TileLayer(
                    urlTemplate: config.mapTileUrl,
                    userAgentPackageName: 'com.adamago.customer',
                  ),
                  SimpleAttributionLayer.singleLink(
                    text: config.mapAttribution,
                    backgroundColor: c.surface.withValues(alpha: 0.8),
                  ),
                ],
              ),
              // The pin's tip marks the map centre.
              IgnorePointer(
                child: Center(
                  child: Padding(
                    padding: const EdgeInsets.only(bottom: _pinSize),
                    child: Icon(
                      AgIcons.mapPin,
                      size: _pinSize,
                      color: c.action,
                    ),
                  ),
                ),
              ),
              Positioned(
                right: AdamaGoSpace.s16,
                bottom: AdamaGoSpace.s32,
                child: FloatingActionButton.small(
                  heroTag: null,
                  tooltip: l.locationMapMyLocation,
                  onPressed: _locating ? null : _goToMyLocation,
                  child: _locating
                      ? const SizedBox.square(
                          dimension: 20,
                          child: CircularProgressIndicator(strokeWidth: 2.5),
                        )
                      : const Icon(AgIcons.navigationArrow),
                ),
              ),
            ],
          ),
        ),
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                liveRegion: true,
                child: Text(
                  name,
                  textAlign: TextAlign.center,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: text.titleSmall,
                ),
              ),
              const SizedBox(height: AdamaGoSpace.s4),
              if (outside)
                AgBanner(tone: StatusTone.error, message: l.placePinOutside)
              // Large text leaves too little of the map to spell this out.
              else if (!hasLargeText(context))
                Text(
                  l.locationMapHint,
                  textAlign: TextAlign.center,
                  style: text.bodySmall!.copyWith(color: c.textSecondary),
                ),
              const SizedBox(height: AdamaGoSpace.s12),
              AgButton(
                label: l.locationConfirm,
                icon: AgIcons.mapPin,
                expand: true,
                onPressed: outside
                    ? null
                    : () => context.pop(
                        PickedPoint(
                          _geoPoint(_center),
                          name: _placeName(_center),
                        ),
                      ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
