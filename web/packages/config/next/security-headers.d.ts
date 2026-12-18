export function securityHeaders(options: {
  apiOrigins: string[];
  imageHosts: string[];
  mapTileHosts: string[];
  google: boolean;
  geolocation: boolean;
  dev: boolean;
  frameHosts?: string[];
  uploadHosts?: string[];
}): { key: string; value: string }[];
