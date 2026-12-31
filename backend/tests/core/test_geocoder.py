"""The geocoder adapters against mocked providers."""

import asyncio
from typing import Any

import httpx
import pytest
import respx
from pydantic import SecretStr

from app.core import geocoder
from app.core.config import Settings
from app.core.geocoder import (
    BoundingBox,
    GeocodedPlace,
    GeocodeQuery,
    GeocoderError,
    GeocoderProvider,
    GoogleGeocoder,
    MapTilerGeocoder,
    NoGeocoder,
    PhotonGeocoder,
    get_geocoder,
)

KEY = "geocoder-key"
PHOTON = "https://photon.example.test/api"
MAPTILER = "https://api.maptiler.com/geocoding/bole%20caf%C3%A9%2F.json"
GOOGLE = "https://maps.googleapis.com/maps/api/geocode/json"


def query(text: str = "Bole café/", language: str = "en") -> GeocodeQuery:
    box = BoundingBox(west=39.2, south=8.4, east=39.4, north=8.6)
    return GeocodeQuery(text.lower(), 8.54, 39.27, box, language, 8)


def photon_feature(**properties: Any) -> dict[str, Any]:
    return {"geometry": {"coordinates": [39.26, 8.53]}, "properties": properties}


@pytest.mark.parametrize(("language", "lang"), [("en", "en"), ("om", "en"), ("am", "default")])
async def test_photon_places(language: str, lang: str, respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(PHOTON).respond(
        json={
            "features": [
                photon_feature(name="Bole Cafe", district="Bole", countrycode="ET"),
                photon_feature(street="Bole Road", city="Adama"),
                photon_feature(name="Bole, elsewhere", countrycode="KE"),
                photon_feature(housenumber="7"),
            ]
        }
    )

    places = await PhotonGeocoder("https://photon.example.test/").search(query(language=language))

    assert places == [
        GeocodedPlace("Bole Cafe", "Bole", 8.53, 39.26),
        GeocodedPlace("Bole Road", "Bole Road", 8.53, 39.26),
    ]
    sent = route.calls.last.request.url.params
    assert dict(sent) == {
        "q": "bole café/",
        "lat": "8.54",
        "lon": "39.27",
        "limit": "8",
        "bbox": "39.2,8.4,39.4,8.6",
        "lang": lang,
    }
    # The public server answers 403 to httpx's own name.
    assert route.calls.last.request.headers["user-agent"] == "place-search/1.0"


async def test_maptiler_places(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(url__startswith=MAPTILER).respond(
        json={
            "features": [
                {"text": "Bole Cafe", "center": [39.26, 8.53], "context": [{"text": "Bole"}]},
                {"text": "Bole Road", "center": [39.25, 8.52]},
            ]
        }
    )

    places = await MapTilerGeocoder(KEY).search(query())

    assert places == [
        GeocodedPlace("Bole Cafe", "Bole", 8.53, 39.26),
        GeocodedPlace("Bole Road", None, 8.52, 39.25),
    ]
    sent = route.calls.last.request.url.params
    assert (sent["key"], sent["country"], sent["proximity"]) == (KEY, "et", "39.27,8.54")


async def test_google_places(respx_mock: respx.MockRouter) -> None:
    route = respx_mock.get(GOOGLE).respond(
        json={
            "status": "OK",
            "results": [
                {
                    "formatted_address": "Bole Cafe, Bole, Adama, Ethiopia",
                    "geometry": {"location": {"lat": 8.53, "lng": 39.26}},
                }
            ],
        }
    )

    places = await GoogleGeocoder(KEY).search(query())

    assert places == [GeocodedPlace("Bole Cafe", "Bole", 8.53, 39.26)]
    sent = route.calls.last.request.url.params
    assert (sent["components"], sent["bounds"]) == ("country:ET", "8.4,39.2|8.6,39.4")


async def test_google_no_results(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(GOOGLE).respond(json={"status": "ZERO_RESULTS", "results": []})

    assert await GoogleGeocoder(KEY).search(query()) == []


@pytest.mark.parametrize(
    "answer",
    [
        httpx.Response(429),
        httpx.Response(200, text="<html>"),
        httpx.Response(200, json=[]),
        httpx.Response(200, json={"status": "REQUEST_DENIED", "error_message": KEY}),
        httpx.Response(200, json={"status": "OK", "results": [{}], "features": [{}]}),
    ],
    ids=["status", "not json", "not an object", "refused", "other shape"],
)
@pytest.mark.parametrize(
    "provider",
    [PhotonGeocoder("https://photon.example.test"), MapTilerGeocoder(KEY), GoogleGeocoder(KEY)],
    ids=lambda p: p.name,
)
async def test_bad_answers_are_geocoder_errors(
    provider: GeocoderProvider, answer: httpx.Response, respx_mock: respx.MockRouter
) -> None:
    respx_mock.route().mock(return_value=answer)

    with pytest.raises(GeocoderError) as caught:
        await provider.search(query())

    assert KEY not in str(caught.value)


async def test_network_errors_do_not_reveal_the_key(respx_mock: respx.MockRouter) -> None:
    respx_mock.get(GOOGLE).mock(side_effect=httpx.ConnectError(f"cannot reach ?key={KEY}"))

    with pytest.raises(GeocoderError) as caught:
        await GoogleGeocoder(KEY).search(query())

    assert str(caught.value) == "ConnectError"
    assert caught.value.__cause__ is None


async def test_the_whole_call_is_limited(
    respx_mock: respx.MockRouter, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert geocoder.GEOCODER_TIMEOUT_SECONDS == 3.0
    monkeypatch.setattr(geocoder, "GEOCODER_TIMEOUT_SECONDS", 0.05)

    async def never(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(30)
        return httpx.Response(200, json={})

    respx_mock.get(PHOTON).mock(side_effect=never)

    with pytest.raises(GeocoderError, match="TimeoutError"):
        await PhotonGeocoder("https://photon.example.test").search(query())


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"geocoder_provider": "none"}, NoGeocoder),
        ({"geocoder_provider": "photon"}, PhotonGeocoder),
        ({"geocoder_provider": "maptiler", "maptiler_api_key": SecretStr(KEY)}, MapTilerGeocoder),
        (
            {"geocoder_provider": "google", "google_geocoding_api_key": SecretStr(KEY)},
            GoogleGeocoder,
        ),
    ],
)
async def test_provider_is_chosen_by_settings(
    settings: Settings, changes: dict[str, Any], expected: type
) -> None:
    provider = get_geocoder(settings.model_copy(update=changes))

    assert isinstance(provider, expected)


async def test_no_provider_finds_nothing() -> None:
    assert await NoGeocoder().search(query()) == []
