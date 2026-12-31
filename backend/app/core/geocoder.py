"""Place search outside our own data, selected by ``GEOCODER_PROVIDER``.

- ``photon``: Photon (OpenStreetMap data) at ``PHOTON_BASE_URL``. The public
  server photon.komoot.io is for light use ("extensive usage will be
  throttled"): run your own for production.
- ``maptiler``: MapTiler Geocoding, needs ``MAPTILER_API_KEY``.
- ``google``: Google Geocoding, needs ``GOOGLE_GEOCODING_API_KEY``.
- ``none`` (default): no external search.

Only this server calls a provider, never the apps. A provider is told the
typed text, a box around the delivery zones and a rounded point, never who is
searching. ``cacheable`` says whether its terms let us store its answers.

``search`` raises ``GeocoderError`` for every failure and gives up after
``GEOCODER_TIMEOUT_SECONDS`` in all; it is not retried, because someone is
typing and the next keystroke searches again. API keys travel in the URL, so
URLs and httpx error texts are never logged. See docs/geocoding.md.
"""

import asyncio
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Annotated, Any, Final, Protocol
from urllib.parse import quote

import httpx
from fastapi import Depends

from app.core.config import Settings, get_settings

GEOCODER_TIMEOUT_SECONDS: Final = 3.0
# photon.komoot.io answers 403 to an HTTP library's default name.
USER_AGENT: Final = "place-search/1.0"
COUNTRY: Final = "ET"
MAPTILER_URL: Final = "https://api.maptiler.com/geocoding"
GOOGLE_URL: Final = "https://maps.googleapis.com/maps/api/geocode/json"


class GeocoderError(Exception):
    """The provider failed, timed out or answered something unusable. Holds no URL or key."""


@dataclass(frozen=True)
class BoundingBox:
    west: float
    south: float
    east: float
    north: float


@dataclass(frozen=True)
class GeocodedPlace:
    name: str
    area: str | None
    latitude: float
    longitude: float


@dataclass(frozen=True)
class GeocodeQuery:
    text: str
    # Results near this point come first.
    latitude: float
    longitude: float
    bounds: BoundingBox
    # en | am | om
    language: str
    limit: int


class GeocoderProvider(Protocol):
    name: str
    cacheable: bool
    # Shown under the results, as the provider's terms require.
    attribution: str | None

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        """The places found, best first; raises ``GeocoderError``."""
        ...


async def _get_json(url: str, params: Mapping[str, str | int | float]) -> dict[str, Any]:
    try:
        async with asyncio.timeout(GEOCODER_TIMEOUT_SECONDS):
            async with httpx.AsyncClient(timeout=GEOCODER_TIMEOUT_SECONDS) as client:
                response = await client.get(
                    url, params=dict(params), headers={"User-Agent": USER_AGENT}
                )
    except (httpx.HTTPError, TimeoutError) as exc:
        raise GeocoderError(type(exc).__name__) from None
    if response.status_code != httpx.codes.OK:
        raise GeocoderError(f"HTTP {response.status_code}")
    try:
        body = response.json()
    except ValueError:
        raise GeocoderError("not JSON") from None
    if not isinstance(body, dict):
        raise GeocoderError("not a JSON object")
    return body


def _text(value: object) -> str | None:
    return value.strip() or None if isinstance(value, str) else None


def _place(name: object, area: object, latitude: object, longitude: object) -> GeocodedPlace | None:
    """A place, or None when the provider left out its name or position."""
    text = _text(name)
    if text is None:
        return None
    if not isinstance(latitude, int | float) or not isinstance(longitude, int | float):
        return None
    return GeocodedPlace(text, _text(area), float(latitude), float(longitude))


class PhotonGeocoder:
    """https://github.com/komoot/photon: ``GET /api``, answers GeoJSON."""

    name = "photon"
    # OpenStreetMap data (ODbL): may be stored, with attribution.
    cacheable = True
    attribution: str | None = "© OpenStreetMap contributors"

    def __init__(self, base_url: str) -> None:
        self._url = f"{base_url.rstrip('/')}/api"

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        box = query.bounds
        body = await _get_json(
            self._url,
            {
                "q": query.text,
                "lat": query.latitude,
                "lon": query.longitude,
                "limit": query.limit,
                "bbox": f"{box.west},{box.south},{box.east},{box.north}",
                # Photon refuses languages it was not built with; "default" is the local name.
                "lang": "default" if query.language == "am" else "en",
            },
        )
        places: list[GeocodedPlace] = []
        try:
            for feature in body["features"]:
                properties = feature["properties"]
                longitude, latitude = feature["geometry"]["coordinates"][:2]
                if properties.get("countrycode") not in (None, COUNTRY):
                    continue
                area = (
                    properties.get("district")
                    or properties.get("locality")
                    or properties.get("street")
                    or properties.get("city")
                )
                name = properties.get("name") or properties.get("street")
                if (place := _place(name, area, latitude, longitude)) is not None:
                    places.append(place)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise GeocoderError("unexpected answer") from None
        return places


class MapTilerGeocoder:
    """https://docs.maptiler.com/cloud/api/geocoding/: ``GET /geocoding/{query}.json``."""

    name = "maptiler"
    # Its terms do not clearly allow storing results on a server.
    cacheable = False
    attribution: str | None = "© MapTiler © OpenStreetMap contributors"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        box = query.bounds
        body = await _get_json(
            f"{MAPTILER_URL}/{quote(query.text, safe='')}.json",
            {
                "key": self._key,
                "proximity": f"{query.longitude},{query.latitude}",
                "bbox": f"{box.west},{box.south},{box.east},{box.north}",
                "country": COUNTRY.lower(),
                "language": "am" if query.language == "am" else "en",
                "limit": min(query.limit, 10),
            },
        )
        places: list[GeocodedPlace] = []
        try:
            for feature in body["features"]:
                longitude, latitude = feature["center"][:2]
                context = feature.get("context") or [{}]
                place = _place(feature.get("text"), context[0].get("text"), latitude, longitude)
                if place is not None:
                    places.append(place)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise GeocoderError("unexpected answer") from None
        return places


class GoogleGeocoder:
    """https://developers.google.com/maps/documentation/geocoding: ``GET /geocode/json``."""

    name = "google"
    # Google's terms forbid storing names and addresses.
    cacheable = False
    attribution: str | None = "Google Maps"

    def __init__(self, api_key: str) -> None:
        self._key = api_key

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        box = query.bounds
        body = await _get_json(
            GOOGLE_URL,
            {
                "address": query.text,
                "components": f"country:{COUNTRY}",
                "bounds": f"{box.south},{box.west}|{box.north},{box.east}",
                "region": COUNTRY.lower(),
                "language": "am" if query.language == "am" else "en",
                "key": self._key,
            },
        )
        status = body.get("status")
        if status == "ZERO_RESULTS":
            return []
        if status != "OK":
            raise GeocoderError(f"status {str(status)[:40]}")
        places: list[GeocodedPlace] = []
        try:
            for result in body["results"][: query.limit]:
                # "Name, area, city, country"
                parts = [part.strip() for part in result["formatted_address"].split(",")]
                location = result["geometry"]["location"]
                area = parts[1] if len(parts) > 1 else None
                place = _place(parts[0], area, location["lat"], location["lng"])
                if place is not None:
                    places.append(place)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise GeocoderError("unexpected answer") from None
        return places


class NoGeocoder:
    """``GEOCODER_PROVIDER=none``: landmarks and the user's own places only."""

    name = "none"
    cacheable = False
    attribution: str | None = None

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        return []


@dataclass
class FakeGeocoder:
    """For tests: answers ``places``, or raises ``error``; records each query."""

    places: list[GeocodedPlace] = field(default_factory=list)
    error: GeocoderError | None = None
    cacheable: bool = True
    name: str = "fake"
    attribution: str | None = "Fake maps"
    queries: list[GeocodeQuery] = field(default_factory=list)

    async def search(self, query: GeocodeQuery) -> list[GeocodedPlace]:
        self.queries.append(query)
        if self.error is not None:
            raise self.error
        return list(self.places)


def get_geocoder(settings: Annotated[Settings, Depends(get_settings)]) -> GeocoderProvider:
    """The provider of ``settings.geocoder_provider`` (Settings has checked its key)."""
    if settings.geocoder_provider == "photon":
        return PhotonGeocoder(settings.photon_base_url)
    if settings.geocoder_provider == "maptiler" and settings.maptiler_api_key is not None:
        return MapTilerGeocoder(settings.maptiler_api_key.get_secret_value())
    if settings.geocoder_provider == "google" and settings.google_geocoding_api_key is not None:
        return GoogleGeocoder(settings.google_geocoding_api_key.get_secret_value())
    return NoGeocoder()


GeocoderDep = Annotated[GeocoderProvider, Depends(get_geocoder)]
