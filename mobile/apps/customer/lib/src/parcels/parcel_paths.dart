import 'package:core/core.dart' show GeoPoint;

/// `/send`: the sender flow (pickup, drop-off, item, review and pay).
const String sendPath = '/send';

/// `/send/map`: a point on the map; `extra` is a [SendMapRequest], the
/// answer a `PickedPoint`.
const String sendMapPath = '$sendPath/map';

/// Where `/send/map` starts and the title it shows.
typedef SendMapRequest = ({GeoPoint? initial, String title});

/// `/parcels/:id`: one package (tracking, receipt, photos, cancel).
String parcelPath(String parcelId) =>
    '/parcels/${Uri.encodeComponent(parcelId)}';
