import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:latlong2/latlong.dart';

/// A small, still map with the pickup and the drop-off, both in view.
/// OpenStreetMap tiles from the flavor config (`MAP_TILE_URL`).
class MiniMap extends ConsumerWidget {
  const MiniMap({
    super.key,
    required this.pickup,
    required this.dropOff,
    required this.pickupLabel,
    required this.dropOffLabel,
    this.height = 180,
  });

  final LatLng pickup;
  final LatLng dropOff;
  final String pickupLabel;
  final String dropOffLabel;
  final double height;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final config = ref.watch(appConfigProvider);
    final c = AdamaGoColors.of(context);
    return SizedBox(
      height: height,
      child: ClipRRect(
        borderRadius: AdamaGoRadius.cardAll,
        child: FlutterMap(
          options: MapOptions(
            initialCameraFit: CameraFit.coordinates(
              coordinates: [pickup, dropOff],
              padding: const EdgeInsets.all(AdamaGoSpace.s40),
              maxZoom: 16,
            ),
            interactionOptions: const InteractionOptions(
              flags: InteractiveFlag.none,
            ),
          ),
          children: [
            TileLayer(
              urlTemplate: config.mapTileUrl,
              userAgentPackageName: 'com.adamago.courier',
            ),
            MarkerLayer(
              markers: [
                Marker(
                  point: pickup,
                  width: 36,
                  height: 36,
                  child: _Pin(
                    icon: AgIcons.storefront,
                    color: c.brand,
                    onColor: c.onAction,
                    label: pickupLabel,
                  ),
                ),
                Marker(
                  point: dropOff,
                  width: 36,
                  height: 36,
                  child: _Pin(
                    icon: AgIcons.mapPin,
                    color: c.success,
                    onColor: c.onAction,
                    label: dropOffLabel,
                  ),
                ),
              ],
            ),
            SimpleAttributionLayer.singleLink(
              text: config.mapAttribution,
              backgroundColor: c.surface.withValues(alpha: 0.8),
            ),
          ],
        ),
      ),
    );
  }
}

class _Pin extends StatelessWidget {
  const _Pin({
    required this.icon,
    required this.color,
    required this.onColor,
    required this.label,
  });

  final IconData icon;
  final Color color;
  final Color onColor;
  final String label;

  @override
  Widget build(BuildContext context) => Semantics(
    label: label,
    child: DecoratedBox(
      decoration: BoxDecoration(color: color, shape: BoxShape.circle),
      child: Icon(icon, size: 20, color: onColor),
    ),
  );
}
