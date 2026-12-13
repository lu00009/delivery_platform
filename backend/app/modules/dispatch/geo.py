"""Live courier positions in the Redis GEO set ``couriers:online``.

A courier is in the set while online and sending locations. The set is only
a fast first filter: dispatch always confirms each hit in the database
(approved, online, a location from the last 2 minutes, no active order) and
removes members the database says are offline.
"""

import uuid
from dataclasses import dataclass
from typing import Final

from redis.asyncio import Redis

ONLINE_COURIERS_KEY: Final = "couriers:online"


@dataclass(frozen=True)
class NearbyCourier:
    courier_id: uuid.UUID
    distance_m: float


class CourierGeo:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    async def update(self, courier_id: uuid.UUID, latitude: float, longitude: float) -> None:
        await self._redis.geoadd(ONLINE_COURIERS_KEY, (longitude, latitude, str(courier_id)))

    async def remove(self, *courier_ids: uuid.UUID) -> None:
        if courier_ids:
            await self._redis.zrem(ONLINE_COURIERS_KEY, *(str(c) for c in courier_ids))

    async def nearby(
        self, latitude: float, longitude: float, radius_m: int, limit: int
    ) -> list[NearbyCourier]:
        """Members within ``radius_m`` metres of the point, nearest first."""
        hits = await self._redis.geosearch(
            ONLINE_COURIERS_KEY,
            longitude=longitude,
            latitude=latitude,
            radius=radius_m,
            unit="m",
            sort="ASC",
            count=limit,
            withdist=True,
        )
        found = []
        # With withdist, each hit is [member, distance].
        for hit in hits:
            member, distance = hit[0], hit[1]
            raw = member.decode() if isinstance(member, bytes) else str(member)
            try:
                found.append(NearbyCourier(uuid.UUID(raw), float(str(distance))))
            except (TypeError, ValueError):  # not ours; never added by this module
                continue
        return found
