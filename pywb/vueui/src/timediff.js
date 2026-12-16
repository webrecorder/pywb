// Timediff: lists the archived resources loaded by the replayed page and how
// far their capture time is from the capture time of the page itself.
//
// The list of resources comes from the browser's Performance API, which lists
// every response loaded in the replay frame. pywb adds a Server-Timing header
// to each archived response with the timestamp, HTTP status and media type of
// the capture it served (see RewriterApp._add_timediff_header).
//
// The header is read from PerformanceResourceTiming.serverTiming. That
// property is only exposed in secure contexts (HTTPS / localhost) in some
// browsers (Firefox), so when it is not available the header is read from the
// response to a HEAD request for the resource instead. The HEAD requests are
// only sent as a fallback, never when serverTiming works.

const SECOND = 1;
const MINUTE = 60 * SECOND;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;
const YEAR = 365 * DAY;

// largest unit first; months are left out since their length varies
const UNITS = [
  {seconds: YEAR, one: "{count} year", many: "{count} years"},
  {seconds: DAY, one: "{count} day", many: "{count} days"},
  {seconds: HOUR, one: "{count} hour", many: "{count} hours"},
  {seconds: MINUTE, one: "{count} minute", many: "{count} minutes"},
  {seconds: SECOND, one: "{count} second", many: "{count} seconds"},
];

// <timestamp><modifier>/<url>, as found after the collection prefix
const REPLAY_PATH_RX = /^(\d{1,14})([a-z]{2}_)?\/(.+)$/;

/**
 * Parse a pywb timestamp (up to 14 digits, UTC) to milliseconds since epoch.
 * @param {string} ts
 * @returns {number|null}
 */
export function timestampToMillis(ts) {
  if (!ts || !/^\d{4,14}$/.test(ts)) {
    return null;
  }
  // pad partial timestamps the same way pywb does (to the start of the period)
  ts = (ts + "0101000000").slice(0, 14);
  if (ts.slice(4, 6) === "00") ts = ts.slice(0, 4) + "01" + ts.slice(6);
  if (ts.slice(6, 8) === "00") ts = ts.slice(0, 6) + "01" + ts.slice(8);

  return Date.UTC(
    parseInt(ts.slice(0, 4)),
    parseInt(ts.slice(4, 6)) - 1,
    parseInt(ts.slice(6, 8)),
    parseInt(ts.slice(8, 10)),
    parseInt(ts.slice(10, 12)),
    parseInt(ts.slice(12, 14)));
}

/**
 * Difference in whole seconds between a resource and the page:
 * negative if the resource was captured before the page, positive if after.
 * @param {string} resourceTs
 * @param {string} pageTs
 * @returns {number|null}
 */
export function timeDiffSeconds(resourceTs, pageTs) {
  const resource = timestampToMillis(resourceTs);
  const page = timestampToMillis(pageTs);
  if (resource === null || page === null) {
    return null;
  }
  return Math.round((resource - page) / 1000);
}

/**
 * Format a difference in seconds as one whole unit, rounded towards zero,
 * e.g. "-3 days", "+2 hours", "0 seconds".
 * @param {number} seconds
 * @param {function} getText - i18n lookup, called as getText(id, {count})
 * @returns {string}
 */
export function formatTimeDiff(seconds, getText = defaultGetText) {
  const abs = Math.abs(seconds);
  const unit = UNITS.find(u => abs >= u.seconds) || UNITS[UNITS.length - 1];
  const count = Math.floor(abs / unit.seconds);
  const text = getText(count === 1 ? unit.one : unit.many, {count});

  if (count === 0) {
    return text;
  }
  return (seconds < 0 ? "-" : "+") + text;
}

function defaultGetText(id, vars) {
  return id.replace(/{(\w+)}/g, (match, name) => vars[name]);
}

/**
 * If url is a pywb replay URL under prefix, return its parts, else null.
 * Requests for pywb's own files (static files, cdx queries, wombat) are not
 * replay URLs and return null.
 * @param {string} url - absolute URL as listed by the Performance API
 * @param {string} prefix - absolute collection prefix, e.g. http://localhost:8080/my-coll/
 * @returns {{timestamp: string, mod: string, url: string}|null}
 */
export function parseReplayUrl(url, prefix) {
  if (!url || !prefix || !url.startsWith(prefix)) {
    return null;
  }
  const m = url.slice(prefix.length).match(REPLAY_PATH_RX);
  if (!m) {
    return null;
  }
  let original = m[3];
  // browsers may collapse the double slash, e.g. http:/example.com/
  original = original.replace(/^(https?:)\/(?!\/)/, "$1//");
  return {timestamp: m[1], mod: m[2] || "", url: original};
}

/**
 * Pick the pywb metrics out of a list of Server-Timing metrics:
 * capture timestamp, archived HTTP status and archived Content-Type.
 * @param {{name: string, description: string}[]} metrics
 * @returns {{timestamp: string|null, status: string|null, mime: string|null}}
 */
function readMetrics(metrics) {
  const result = {timestamp: null, status: null, mime: null};
  for (const metric of metrics) {
    if (metric.name === "replay-ts" && /^\d{14}$/.test(metric.description)) {
      result.timestamp = metric.description;
    } else if (metric.name === "replay-status") {
      result.status = metric.description;
    } else if (metric.name === "replay-mime") {
      result.mime = metric.description;
    }
  }
  return result;
}

/**
 * Read the pywb metrics from a performance entry's serverTiming list.
 * @param {PerformanceResourceTiming} entry - must have a serverTiming list
 * @returns {{timestamp: string|null, status: string|null, mime: string|null}}
 */
export function readServerTiming(entry) {
  return readMetrics(entry.serverTiming);
}

/**
 * Read the pywb metrics from a Server-Timing header value.
 * @param {string|null} header - e.g. 'replay-ts;desc="2025...", replay-status;desc="200"'
 * @returns {{timestamp: string|null, status: string|null, mime: string|null}}
 */
export function parseServerTiming(header) {
  const metrics = [];
  const rx = /([\w-]+)\s*;\s*desc="([^"]*)"/g;
  let m;
  while ((m = rx.exec(header || "")) !== null) {
    metrics.push({name: m[1], description: m[2]});
  }
  return readMetrics(metrics);
}

/**
 * Format a pywb timestamp (UTC) as "YYYY-MM-DD HH:MM:SS UTC", 24-hour clock.
 * @param {string} ts - 14-digit timestamp
 * @returns {string}
 */
export function formatTimestamp(ts) {
  if (!ts || !/^\d{14}$/.test(ts)) {
    return "";
  }
  return ts.slice(0, 4) + "-" + ts.slice(4, 6) + "-" + ts.slice(6, 8) + " " +
    ts.slice(8, 10) + ":" + ts.slice(10, 12) + ":" + ts.slice(12, 14) + " UTC";
}

/**
 * Collect the archived resources loaded by the replayed page in win, and in
 * its same-origin child frames.
 *
 * Only replay URLs under the frame's collection prefix are kept: pywb's
 * own files (banner, wombat, static files, cdx queries) and data:/blob:
 * URLs never appear.
 *
 * @param {Window} win - the replay frame's window
 * @returns {{page: object|null, resources: object[]}}
 */
export function collectResources(win) {
  const resources = [];
  const seen = new Map();
  let page = null;

  const visit = (w, depth) => {
    let perf, wbinfo;
    try {
      perf = w.performance;
      wbinfo = w.wbinfo;
    } catch {
      return; // cross-origin frame
    }
    if (!perf || !perf.getEntriesByType || !wbinfo || !wbinfo.prefix) {
      return;
    }
    const prefix = new URL(wbinfo.prefix, w.location.href).href;

    const entries = perf.getEntriesByType("navigation").concat(perf.getEntriesByType("resource"));

    for (const entry of entries) {
      const replay = parseReplayUrl(entry.name, prefix);
      if (!replay) {
        continue;
      }
      // serverTiming is missing when the browser does not expose it (e.g.
      // Firefox outside a secure context): the resource then needs a HEAD request
      const hasServerTiming = Array.isArray(entry.serverTiming);
      const timing = hasServerTiming
        ? readServerTiming(entry)
        : {timestamp: null, status: null, mime: null};

      // the document of the frame itself: its timestamp is also known from
      // wbinfo.timestamp, which pywb sets to the capture it served
      if (entry.entryType === "navigation" && !timing.timestamp && /^\d{14}$/.test(wbinfo.timestamp)) {
        timing.timestamp = wbinfo.timestamp;
      }

      // the same response can be listed twice, e.g. an iframe both as a
      // resource of its parent and as the navigation of its own frame
      const existing = seen.get(entry.name);
      if (existing) {
        if (!existing.timestamp && timing.timestamp) {
          Object.assign(existing, {timestamp: timing.timestamp, status: timing.status, mime: timing.mime});
        }
        existing.needsLookup = existing.needsLookup && !hasServerTiming;
        continue;
      }

      const resource = {
        url: replay.url,
        replayUrl: entry.name,
        timestamp: timing.timestamp,
        status: timing.status,
        // archived Content-Type (type/subtype), exactly as sent by pywb
        mime: timing.mime,
        // pywb answered, but not from a WARC record: the resource is not archived
        notArchived: hasServerTiming && !timing.timestamp && entry.responseStatus >= 400,
        // serverTiming is unavailable: read the header with a HEAD request
        needsLookup: !hasServerTiming,
        isPage: depth === 0 && entry.entryType === "navigation",
      };

      seen.set(entry.name, resource);

      if (resource.isPage) {
        page = resource;
      } else {
        resources.push(resource);
      }
    }

    for (let i = 0; i < w.frames.length; i++) {
      visit(w.frames[i], depth + 1);
    }
  };

  visit(win, 0);

  return {page, resources};
}

/**
 * Fallback for browsers that do not expose serverTiming: look up the capture
 * timestamp, status and media type of each resource flagged needsLookup by
 * sending it a HEAD request and reading pywb's Server-Timing response header.
 * Resources whose serverTiming was read are never requested. The resources are
 * updated in place. A failed request leaves the resource with no timestamp.
 *
 * @param {object[]} resources - as returned by collectResources
 * @param {function} fetchFn - fetch implementation, for tests
 * @param {number} concurrency - maximum number of requests in flight
 * @returns {Promise<void>}
 */
export async function fillTimings(resources, fetchFn = (...args) => window.fetch(...args), concurrency = 6) {
  const pending = resources.filter((res) => res.needsLookup);
  let next = 0;

  const worker = async () => {
    while (next < pending.length) {
      const res = pending[next++];
      try {
        const resp = await fetchFn(res.replayUrl, {method: "HEAD", credentials: "same-origin"});
        const timing = parseServerTiming(resp.headers.get("Server-Timing"));
        res.timestamp = timing.timestamp || res.timestamp;
        res.status = timing.status;
        res.mime = timing.mime;
        res.notArchived = !timing.timestamp && resp.status >= 400;
      } catch {
        // network error: leave the timestamp unknown
      }
    }
  };

  const count = Math.min(concurrency, pending.length);
  await Promise.all(Array.from({length: count}, worker));
}

/**
 * Add the time difference to each resource and sort the list: resources
 * with a known difference first, from most negative to most positive.
 * @param {{page: object|null, resources: object[]}} data
 * @returns {{page: object|null, resources: object[], maxBackward: number|null, maxForward: number|null}}
 */
export function computeTimeDiffs({page, resources}) {
  const pageTs = page ? page.timestamp : null;
  let maxBackward = null;
  let maxForward = null;

  for (const res of resources) {
    res.diff = (pageTs && res.timestamp) ? timeDiffSeconds(res.timestamp, pageTs) : null;
    if (res.diff !== null) {
      if (res.diff < 0 && (maxBackward === null || res.diff < maxBackward)) maxBackward = res.diff;
      if (res.diff > 0 && (maxForward === null || res.diff > maxForward)) maxForward = res.diff;
    }
  }

  resources.sort((a, b) => {
    if (a.diff === null && b.diff === null) return a.url.localeCompare(b.url);
    if (a.diff === null) return 1;
    if (b.diff === null) return -1;
    return (a.diff - b.diff) || a.url.localeCompare(b.url);
  });

  return {page, resources, maxBackward, maxForward};
}
