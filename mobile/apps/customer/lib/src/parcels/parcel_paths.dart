/// `/send`: the sender flow (pickup, drop-off, item, review and pay).
const String sendPath = '/send';

/// `/parcels/:id`: one package (tracking, receipt, photos, cancel).
String parcelPath(String parcelId) =>
    '/parcels/${Uri.encodeComponent(parcelId)}';
