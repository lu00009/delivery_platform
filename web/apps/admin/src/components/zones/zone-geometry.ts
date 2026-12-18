import type { Schemas } from "@adamago/api-client";

/** [latitude, longitude]: Leaflet's order. GeoJSON's is [longitude, latitude]. */
export type LatLng = [number, number];

/** Coordinates kept to 6 decimals (~0.1 m). */
function round(value: number): number {
  return Math.round(value * 1e6) / 1e6;
}

/** A GeoJSON ring (closed, [lng, lat]) as editable vertices (open, [lat, lng]). */
export function ringToVertices(ring: number[][]): LatLng[] {
  const vertices = ring.map(([lng = 0, lat = 0]) => [lat, lng] as LatLng);
  const first = vertices[0];
  const last = vertices[vertices.length - 1];
  if (vertices.length > 1 && first && last && first[0] === last[0] && first[1] === last[1]) vertices.pop();
  return vertices;
}

/** Vertices as a closed GeoJSON ring ([lng, lat], the first position repeated last). */
export function verticesToRing(vertices: LatLng[]): [number, number][] {
  const ring = vertices.map(([lat, lng]) => [round(lng), round(lat)] as [number, number]);
  const first = ring[0];
  if (first) ring.push([first[0], first[1]]);
  return ring;
}

/** The zone's polygon: the edited outer ring, the holes kept as they were. */
export function toPolygon(vertices: LatLng[], holes: number[][][]): Schemas["GeoJsonPolygon"] {
  return {
    type: "Polygon",
    coordinates: [verticesToRing(vertices), ...holes.map((hole) => hole.map(([lng = 0, lat = 0]) => [lng, lat] as [number, number]))],
  };
}

/** A polygon needs 3 distinct corners. */
export function distinctVertices(vertices: LatLng[]): number {
  return new Set(vertices.map(([lat, lng]) => `${round(lat)},${round(lng)}`)).size;
}
