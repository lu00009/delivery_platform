import 'package:core/core.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  const json = {
    'name': 'Adama Bus Station',
    'area': 'Adama',
    'lat': 8.54196,
    'lng': 39.26399,
    'source': 'landmark',
    'category': 'bus_station',
    'in_zone': true,
  };

  test('reads a place and writes it back', () {
    final place = Place.fromJson(json);
    expect(place.category, LandmarkCategory.busStation);
    expect(place.source, PlaceSource.landmark);
    expect(place.toJson(), json);
  });

  test('values of a newer API do not break the list', () {
    final result = PlaceSearchResult.fromJson({
      'items': [
        {...json, 'source': 'satellite', 'category': 'airport'},
        {...json, 'category': null},
      ],
      'attribution': null,
    });
    expect(result.items.first.source, PlaceSource.unknown);
    expect(result.items.first.category, LandmarkCategory.other);
    expect(result.items.last.category, isNull);
  });

  test('a pin without a name', () {
    final pin = PinName.fromJson(const {
      'name': null,
      'source': null,
      'distance_m': null,
    });
    expect(pin, const PinName(name: null, source: null));
  });
}
