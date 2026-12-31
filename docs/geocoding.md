# Place search and pin names

How `GET /geo/search` and `GET /geo/reverse` work, and what to check before
turning on an outside geocoder.

## Search

`GET /api/v1/geo/search?q&lat&lng` (signed in, 30 per minute per user) returns
at most 8 places, merged in this order:

1. **Landmarks** kept by admins (admin site > Landmarks), matched on every name
   and alias in English, Amharic and Afaan Oromo, small typos allowed.
2. **The user's own places**: saved addresses, then recent order and parcel
   drop-offs.
3. **An outside geocoder**, chosen by `GEOCODER_PROVIDER`.

Places we deliver to come first. The others follow with `in_zone: false`; the
apps show them greyed as "Outside delivery area".

The geocoder has 3 seconds in all. When it fails or is slow, the first two
sources are returned and `geocoder_failed` is logged (without the URL, which
holds the key). It is not asked at all when 8 served places were already found,
or when there is no active delivery zone.

`GET /api/v1/geo/reverse?lat&lng` (public) names a pin: the nearest landmark
within 700 m, else the delivery zone, else nothing. It never calls a geocoder.

## What is cached

Only the geocoder's answers, for 24 hours per query (text, language and the
point rounded to about 1 km), and only for a provider whose terms allow it.
Landmarks are read from the database each time, so an admin's change shows at
once. A user's own places are never cached.

## Providers

| `GEOCODER_PROVIDER` | Variables | Cached | Before using it |
| --- | --- | --- | --- |
| `none` (default) | none | | Landmarks and own places only. |
| `photon` | `PHOTON_BASE_URL` | yes | `photon.komoot.io` is a shared demo server that throttles heavy use and answers 403 to clients that send no name of their own (we send `place-search/1.0`). Run your own for production. Data is OpenStreetMap (ODbL): the credit must stay visible. |
| `maptiler` | `MAPTILER_API_KEY` | no | Its terms expect end users to call MapTiler directly, unless a proxy is approved: ask MapTiler first, because our server calls it. The free plan is for non-commercial use. |
| `google` | `GOOGLE_GEOCODING_API_KEY` | no | Names and addresses may not be stored. Google limits how its results are used with other maps: check the terms, and prefer it with `MAP_PROVIDER=google` in the apps. Restrict the key to the Geocoding API and the server's address. |

Terms change: read the provider's current ones before going live. Never call
`nominatim.openstreetmap.org` from the apps or this server; its policy forbids
search-as-you-type.

A provider receives the typed text, the language, a box around the delivery
zones and the point rounded to about 1 km. It never learns who is searching.

## Landmarks in development

`python -m app.cli seed-dev` (in the api container) adds about 30 well-known places in
Adama, also to an older dev database that has none. All are flagged **To
verify**: positions come from OpenStreetMap (© OpenStreetMap contributors) and
many Amharic and Afaan Oromo names are our own translations. Someone who knows
Adama must check each one (filter "Checked: To verify") before they are used in
production, where nothing is seeded.
