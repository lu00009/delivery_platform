import 'package:core/core.dart';
import 'package:customer/src/routes.dart';
import 'package:flutter_test/flutter_test.dart';

const _user = AuthUser(
  id: 'u1',
  phone: '+251911223344',
  phoneVerified: true,
  role: UserRole.customer,
  status: UserStatus.active,
  fullName: null,
);

String? route(
  SessionState session,
  String location, {
  bool language = true,
  bool hasLocation = true,
}) => customerRoute(
  session: session,
  languageChosen: language,
  hasDeliveryLocation: hasLocation,
  location: location,
);

void main() {
  const signedIn = SignedIn(_user);
  const signedOut = SignedOut();

  test('splash while the session loads', () {
    expect(route(const SessionLoading(), '/'), '/splash');
    expect(route(const SessionLoading(), '/splash', language: false), isNull);
  });

  test('language first, then sign-in', () {
    expect(route(signedOut, '/splash', language: false), '/welcome');
    expect(route(signedOut, '/welcome', language: false), isNull);
    expect(route(signedOut, '/welcome'), '/sign-in');
    expect(route(signedIn, '/welcome'), '/');
  });

  test('signed in without a delivery location: location step', () {
    expect(route(signedIn, '/', hasLocation: false), '/location');
    expect(route(signedIn, '/sign-in', hasLocation: false), '/location');
    expect(route(signedIn, '/location', hasLocation: false), isNull);
    expect(route(signedIn, '/location/map', hasLocation: false), isNull);
  });

  test('adding a phone comes before the location step', () {
    const noPhone = SignedIn(
      AuthUser(
        id: 'u1',
        phone: null,
        phoneVerified: false,
        role: UserRole.customer,
        status: UserStatus.active,
        fullName: null,
      ),
    );
    expect(route(noPhone, '/splash', hasLocation: false), '/add-phone');
    expect(route(noPhone, '/add-phone', hasLocation: false), isNull);
  });

  test('ready: browse freely; signed out goes to sign-in', () {
    expect(route(signedIn, '/'), isNull);
    expect(route(signedIn, '/m/abebe'), isNull);
    expect(route(signedOut, '/m/abebe'), '/sign-in');
  });
}
