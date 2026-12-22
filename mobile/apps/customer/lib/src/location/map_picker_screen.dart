import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:latlong2/latlong.dart';

/// Pick the delivery point by moving the map under a fixed centre pin.
/// Pops with the chosen [GeoPoint]. Works without location access; "Go to my
/// location" is offered and simply does nothing useful without it.
class MapPickerScreen extends ConsumerStatefulWidget {
  const MapPickerScreen({super.key, this.initial, this.title});

  /// Where the map starts; Adama city centre when null.
  final GeoPoint? initial;

  /// The app bar's title; "Pick delivery location" when null.
  final String? title;

  @override
  ConsumerState<MapPickerScreen> createState() => _MapPickerScreenState();
}

class _MapPickerScreenState extends ConsumerState<MapPickerScreen> {
  static const _zoom = 16.0;
  static const _pinSize = 48.0;

  final _map = MapController();
  late LatLng _center = _latLng(widget.initial ?? GeoPoint.adama);
  bool _locating = false;

  static LatLng _latLng(GeoPoint p) => LatLng(p.latitude, p.longitude);

  @override
  void dispose() {
    _map.dispose();
    super.dispose();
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
    return Scaffold(
      appBar: AppBar(title: Text(widget.title ?? l.locationMapTitle)),
      body: ConnectivityBanner(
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
                onPositionChanged: (camera, _) => _center = camera.center,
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
                  child: Icon(AgIcons.mapPin, size: _pinSize, color: c.action),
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
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(AdamaGoSpace.s16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Text(
                l.locationMapHint,
                textAlign: TextAlign.center,
                style: Theme.of(context).textTheme.bodySmall!
                    .copyWith(color: c.textSecondary),
              ),
              const SizedBox(height: AdamaGoSpace.s12),
              AgButton(
                label: l.locationConfirm,
                icon: AgIcons.mapPin,
                expand: true,
                onPressed: () =>
                    context.pop(GeoPoint(_center.latitude, _center.longitude)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
