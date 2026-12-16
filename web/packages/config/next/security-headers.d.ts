export function securityHeaders(options: {
  apiOrigins: string[];
  imageHosts: string[];
  mapTileHosts: string[];
  google: boolean;
  geolocation: boolean;
  dev: boolean;
}): { key: string; value: string }[];
