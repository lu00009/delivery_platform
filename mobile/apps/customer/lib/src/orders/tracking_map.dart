import 'dart:async';

import 'package:core/core.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart' as osm;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart' as gm;
import 'package:latlong2/latlong.dart' as ll;

/// The drop-off point and, once known, the courier's live position. The map
/// follows the courier as it moves (until the customer pans it).
///
/// Drawn with `flutter_map` or Google Maps, as the flavor's `MAP_PROVIDER`
/// says (like the address picker).
class TrackingMap extends ConsumerWidget {
  const TrackingMap({super.key, required this.dropOff, this.courier});

  final GeoPoint dropOff;
  final GeoPoint? courier;

  static const zoom = 15.0;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final config = ref.watch(appConfigProvider);
    final l = context.l10n;
    return Semantics(
      label: courier == null
          ? l.orderMapDropOff
          : '${l.orderMapDropOff}, ${l.orderMapCourier}',
      child: switch (config.mapProvider) {
        MapProvider.osm => _OsmTrackingMap(
          dropOff: dropOff,
          courier: courier,
          tileUrl: config.mapTileUrl,
          attribution: config.mapAttribution,
        ),
        MapProvider.google => _GoogleTrackingMap(
          dropOff: dropOff,
          courier: courier,
        ),
      },
    );
  }
}

class _OsmTrackingMap extends StatefulWidget {
  const _OsmTrackingMap({
    required this.dropOff,
    required this.courier,
    required this.tileUrl,
    required this.attribution,
  });

  final GeoPoint dropOff;
  final GeoPoint? courier;
  final String tileUrl;
  final String attribution;

  @override
  State<_OsmTrackingMap> createState() => _OsmTrackingMapState();
}

class _OsmTrackingMapState extends State<_OsmTrackingMap> {
  static const _markerSize = 40.0;

  final _map = osm.MapController();
  bool _ready = false;

  /// Set once the customer moves the map: it then stops following.
  bool _userMoved = false;

  static ll.LatLng _latLng(GeoPoint p) => ll.LatLng(p.latitude, p.longitude);

  @override
  void didUpdateWidget(_OsmTrackingMap old) {
    super.didUpdateWidget(old);
    final courier = widget.courier;
    if (courier != null && courier != old.courier && _ready && !_userMoved) {
      _map.move(_latLng(courier), _map.camera.zoom);
    }
  }

  @override
  void dispose() {
    _map.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    final courier = widget.courier;
    return osm.FlutterMap(
      mapController: _map,
      options: osm.MapOptions(
        initialCenter: _latLng(courier ?? widget.dropOff),
        initialZoom: TrackingMap.zoom,
        minZoom: 5,
        maxZoom: 19,
        interactionOptions: const osm.InteractionOptions(
          flags: osm.InteractiveFlag.all & ~osm.InteractiveFlag.rotate,
        ),
        onMapReady: () => _ready = true,
        onPositionChanged: (_, hasGesture) {
          if (hasGesture) {
            _userMoved = true;
          }
        },
      ),
      children: [
        osm.TileLayer(
          urlTemplate: widget.tileUrl,
          userAgentPackageName: 'com.adamago.customer',
        ),
        osm.MarkerLayer(
          markers: [
            osm.Marker(
              point: _latLng(widget.dropOff),
              width: _markerSize,
              height: _markerSize,
              alignment: Alignment.topCenter,
              child: Icon(AgIcons.mapPin, size: _markerSize, color: c.action),
            ),
            if (courier != null)
              osm.Marker(
                key: const ValueKey('courier-marker'),
                point: _latLng(courier),
                width: _markerSize,
                height: _markerSize,
                child: _CourierDot(color: c.primary, onColor: c.onAction),
              ),
          ],
        ),
        osm.SimpleAttributionLayer.singleLink(
          text: widget.attribution,
          backgroundColor: c.surface.withValues(alpha: 0.8),
        ),
      ],
    );
  }
}

class _CourierDot extends StatelessWidget {
  const _CourierDot({required this.color, required this.onColor});

  final Color color;
  final Color onColor;

  @override
  Widget build(BuildContext context) => DecoratedBox(
    decoration: BoxDecoration(
      color: color,
      shape: BoxShape.circle,
      border: Border.all(color: onColor, width: 2),
    ),
    child: Icon(AgIcons.motorcycle, size: 22, color: onColor),
  );
}

class _GoogleTrackingMap extends StatefulWidget {
  const _GoogleTrackingMap({required this.dropOff, required this.courier});

  final GeoPoint dropOff;
  final GeoPoint? courier;

  @override
  State<_GoogleTrackingMap> createState() => _GoogleTrackingMapState();
}

class _GoogleTrackingMapState extends State<_GoogleTrackingMap> {
  static const _dropOffId = gm.MarkerId('drop-off');
  static const _courierId = gm.MarkerId('courier');

  /// Google's pins take only a hue: this is the one of `primary`.
  static const _emeraldHue = 160.0;

  gm.GoogleMapController? _map;
  bool _userMoved = false;

  /// True while the map itself moves the camera (not the customer).
  bool _following = false;

  static gm.LatLng _latLng(GeoPoint p) => gm.LatLng(p.latitude, p.longitude);

  @override
  void didUpdateWidget(_GoogleTrackingMap old) {
    super.didUpdateWidget(old);
    final courier = widget.courier;
    final map = _map;
    if (courier != null &&
        courier != old.courier &&
        !_userMoved &&
        map != null) {
      _following = true;
      unawaited(map.animateCamera(gm.CameraUpdate.newLatLng(_latLng(courier))));
    }
  }

  @override
  void dispose() {
    _map?.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final courier = widget.courier;
    return gm.GoogleMap(
      initialCameraPosition: gm.CameraPosition(
        target: _latLng(courier ?? widget.dropOff),
        zoom: TrackingMap.zoom,
      ),
      onMapCreated: (controller) => _map = controller,
      onCameraMoveStarted: () {
        if (!_following) {
          _userMoved = true;
        }
      },
      onCameraIdle: () => _following = false,
      rotateGesturesEnabled: false,
      myLocationButtonEnabled: false,
      mapToolbarEnabled: false,
      markers: {
        gm.Marker(markerId: _dropOffId, position: _latLng(widget.dropOff)),
        if (courier != null)
          gm.Marker(
            markerId: _courierId,
            position: _latLng(courier),
            icon: gm.BitmapDescriptor.defaultMarkerWithHue(_emeraldHue),
          ),
      },
    );
  }
}
