import 'package:core/core.dart';
import 'package:flutter/gestures.dart';
import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart' as osm;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:google_maps_flutter/google_maps_flutter.dart' as gm;
import 'package:latlong2/latlong.dart' as ll;

/// A map with one draggable pin at [pin]. Dragging the pin or tapping the
/// map reports the new point through [onPinChanged]. When [pin] changes from
/// outside (e.g. "use my location"), the map moves to it.
///
/// Drawn with `flutter_map` and the flavor's OSM tile server, or with Google
/// Maps, as the flavor's `MAP_PROVIDER` says.
class DeliveryMap extends ConsumerWidget {
  const DeliveryMap({super.key, required this.pin, required this.onPinChanged});

  final GeoPoint pin;
  final ValueChanged<GeoPoint> onPinChanged;

  static const zoom = 16.0;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final config = ref.watch(appConfigProvider);
    return switch (config.mapProvider) {
      MapProvider.osm => _OsmMap(
        pin: pin,
        onPinChanged: onPinChanged,
        tileUrl: config.mapTileUrl,
        attribution: config.mapAttribution,
      ),
      MapProvider.google => _GoogleMap(pin: pin, onPinChanged: onPinChanged),
    };
  }
}

class _OsmMap extends StatefulWidget {
  const _OsmMap({
    required this.pin,
    required this.onPinChanged,
    required this.tileUrl,
    required this.attribution,
  });

  final GeoPoint pin;
  final ValueChanged<GeoPoint> onPinChanged;
  final String tileUrl;
  final String attribution;

  @override
  State<_OsmMap> createState() => _OsmMapState();
}

class _OsmMapState extends State<_OsmMap> {
  static const _pinSize = 48.0;

  final _map = osm.MapController();
  bool _ready = false;

  /// The last point this map reported; any other new [pin] came from outside.
  GeoPoint? _reported;

  static ll.LatLng _latLng(GeoPoint p) => ll.LatLng(p.latitude, p.longitude);

  @override
  void didUpdateWidget(_OsmMap old) {
    super.didUpdateWidget(old);
    if (widget.pin != old.pin && widget.pin != _reported && _ready) {
      _map.move(_latLng(widget.pin), _map.camera.zoom);
    }
  }

  @override
  void dispose() {
    _map.dispose();
    super.dispose();
  }

  void _report(ll.LatLng p) {
    final point = GeoPoint(p.latitude, p.longitude);
    _reported = point;
    widget.onPinChanged(point);
  }

  @override
  Widget build(BuildContext context) {
    final c = AdamaGoColors.of(context);
    return osm.FlutterMap(
      mapController: _map,
      options: osm.MapOptions(
        initialCenter: _latLng(widget.pin),
        initialZoom: DeliveryMap.zoom,
        minZoom: 5,
        maxZoom: 19,
        interactionOptions: const osm.InteractionOptions(
          flags: osm.InteractiveFlag.all & ~osm.InteractiveFlag.rotate,
        ),
        onMapReady: () => _ready = true,
        onTap: (_, point) => _report(point),
      ),
      children: [
        osm.TileLayer(
          urlTemplate: widget.tileUrl,
          userAgentPackageName: 'com.adamago.customer',
        ),
        osm.MarkerLayer(
          markers: [
            osm.Marker(
              point: _latLng(widget.pin),
              width: _pinSize,
              height: _pinSize,
              // The icon stands on the point: its tip is the delivery spot.
              alignment: Alignment.topCenter,
              child: Builder(
                builder: (context) {
                  final camera = osm.MapCamera.of(context);
                  // Claims the pointer on touch-down, so dragging the pin
                  // never pans the map underneath.
                  return RawGestureDetector(
                    key: const ValueKey('delivery-pin'),
                    gestures: {
                      ImmediateMultiDragGestureRecognizer:
                          GestureRecognizerFactoryWithHandlers<
                            ImmediateMultiDragGestureRecognizer
                          >(ImmediateMultiDragGestureRecognizer.new, (r) {
                            r.onStart = (_) {
                              var tip = camera.latLngToScreenOffset(
                                _latLng(widget.pin),
                              );
                              return _PinDrag((delta) {
                                tip += delta;
                                _report(camera.screenOffsetToLatLng(tip));
                              });
                            };
                          }),
                    },
                    child: Icon(
                      AgIcons.mapPin,
                      size: _pinSize,
                      color: c.action,
                    ),
                  );
                },
              ),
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

/// One drag of the pin: reports each move.
class _PinDrag implements Drag {
  _PinDrag(this.onMove);

  final ValueChanged<Offset> onMove;

  @override
  void update(DragUpdateDetails details) => onMove(details.delta);

  @override
  void end(DragEndDetails details) {}

  @override
  void cancel() {}
}

class _GoogleMap extends StatefulWidget {
  const _GoogleMap({required this.pin, required this.onPinChanged});

  final GeoPoint pin;
  final ValueChanged<GeoPoint> onPinChanged;

  @override
  State<_GoogleMap> createState() => _GoogleMapState();
}

class _GoogleMapState extends State<_GoogleMap> {
  static const _pinId = gm.MarkerId('delivery-pin');

  gm.GoogleMapController? _map;
  GeoPoint? _reported;

  static gm.LatLng _latLng(GeoPoint p) => gm.LatLng(p.latitude, p.longitude);

  @override
  void didUpdateWidget(_GoogleMap old) {
    super.didUpdateWidget(old);
    if (widget.pin != old.pin && widget.pin != _reported) {
      _map?.animateCamera(gm.CameraUpdate.newLatLng(_latLng(widget.pin)));
    }
  }

  @override
  void dispose() {
    _map?.dispose();
    super.dispose();
  }

  void _report(gm.LatLng p) {
    final point = GeoPoint(p.latitude, p.longitude);
    _reported = point;
    widget.onPinChanged(point);
  }

  @override
  Widget build(BuildContext context) => gm.GoogleMap(
    initialCameraPosition: gm.CameraPosition(
      target: _latLng(widget.pin),
      zoom: DeliveryMap.zoom,
    ),
    onMapCreated: (controller) => _map = controller,
    myLocationButtonEnabled: false,
    rotateGesturesEnabled: false,
    tiltGesturesEnabled: false,
    mapToolbarEnabled: false,
    onTap: _report,
    markers: {
      gm.Marker(
        markerId: _pinId,
        position: _latLng(widget.pin),
        draggable: true,
        onDragEnd: _report,
      ),
    },
  );
}
