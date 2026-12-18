// Security headers for every response of a Next.js app (next.config.ts
// `headers()`): CSP that allows only this site, the API, map tiles, image hosts
// and (for apps with "Continue with Google") Google Identity Services.
//
// script-src needs 'unsafe-inline': Next.js inlines its bootstrap scripts,
// and a nonce would need per-request rendering for every page. Everything
// else is locked down; frame-ancestors 'none' and X-Frame-Options DENY stop
// clickjacking.

const GSI = "https://accounts.google.com/gsi/";

/**
 * http(s) origins plus the matching ws(s) origins (realtime updates).
 * @param {string[]} origins
 * @returns {string[]}
 */
function withWebSockets(origins) {
  return origins.flatMap((o) => [o, o.replace(/^http/, "ws")]);
}

// `frameHosts`: origins pages may embed in an iframe, e.g. the storage host for
// the admin's PDF preview of presigned document URLs. Default: none.
// `uploadHosts`: origins the browser uploads to directly (presigned URLs).
/**
 * @param {{
 *   apiOrigins: string[];
 *   imageHosts: string[];
 *   mapTileHosts: string[];
 *   uploadHosts?: string[];
 *   google: boolean;
 *   geolocation: boolean;
 *   dev: boolean;
 *   frameHosts?: string[];
 * }} options
 * @returns {{ key: string; value: string }[]}
 */
export function securityHeaders({
  apiOrigins,
  imageHosts,
  mapTileHosts,
  uploadHosts = [],
  google,
  geolocation,
  dev,
  frameHosts = [],
}) {
  const csp = {
    "default-src": ["'self'"],
    // 'unsafe-eval' only in `next dev` (React's dev tooling needs it).
    "script-src": ["'self'", "'unsafe-inline'", ...(dev ? ["'unsafe-eval'"] : []), ...(google ? [`${GSI}client`] : [])],
    "style-src": ["'self'", "'unsafe-inline'", ...(google ? [`${GSI}style`] : [])],
    "img-src": ["'self'", "data:", "blob:", ...imageHosts, ...mapTileHosts],
    "font-src": ["'self'"],
    "connect-src": ["'self'", ...withWebSockets(apiOrigins), ...uploadHosts, ...mapTileHosts, ...(google ? [GSI] : [])],
    "frame-src": google || frameHosts.length > 0 ? [...(google ? [GSI] : []), ...frameHosts] : ["'none'"],
    "worker-src": ["'self'", "blob:"],
    "manifest-src": ["'self'"],
    "object-src": ["'none'"],
    "base-uri": ["'self'"],
    "form-action": ["'self'"],
    "frame-ancestors": ["'none'"],
  };
  const policy = Object.entries(csp)
    .map(([directive, sources]) => [directive, ...new Set(sources)].join(" "))
    .join("; ");

  return [
    { key: "Content-Security-Policy", value: policy },
    { key: "X-Frame-Options", value: "DENY" },
    { key: "X-Content-Type-Options", value: "nosniff" },
    { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    {
      key: "Permissions-Policy",
      value: [
        "camera=()",
        "microphone=()",
        `geolocation=(${geolocation ? "self" : ""})`,
        "payment=()",
        "usb=()",
        "browsing-topics=()",
      ].join(", "),
    },
    // Google's sign-in popup must be able to message this window back.
    { key: "Cross-Origin-Opener-Policy", value: google ? "same-origin-allow-popups" : "same-origin" },
  ];
}
