import { SOURCE_MAP } from '../components/SourceBar.jsx';

export const DEFAULT_LEAGUE_ID = '1389533742569127936';
export const DEFAULT_DYNASTY_LEAGUE_ID = '1332078771972345856';

export const REDRAFT_SEASON_TO_ID = {
  '2025': '1234602859954184192',
  '2024': '1075862633930199040',
};

export const REDRAFT_ID_TO_SEASON = {
  '1234602859954184192': '2025',
  '1075862633930199040': '2024',
};

export const REDRAFT_SEASON_LEAGUE_IDS = new Set([
  DEFAULT_LEAGUE_ID,
  '1234602859954184192',
  '1075862633930199040',
]);

export const VALID_TABS = new Set([
  'standings',
  'matchups',
  'playoffs',
  'history',
  'players',
  'analytics',
  'compare',
  'draft',
  'trades',
  'trade-calc',
  'root-boo',
  'advisor',
  'tiers',
  'rivalries',
  'wrapped',
  'champions',
  'dynasty',
  'faq',
]);

export const NAV_HUBS = [
  {
    id: 'league',
    label: 'League',
    shortLabel: 'League',
    tabs: [
      { id: 'standings', label: 'Standings & Scoring' },
      { id: 'matchups', label: 'Weekly Matchups' },
      { id: 'playoffs', label: 'Playoff Odds & Machine' },
      { id: 'history', label: 'Weekly History' },
    ],
  },
  {
    id: 'tools',
    label: 'Weekly Tools',
    shortLabel: 'Tools',
    tabs: [
      { id: 'advisor', label: 'Start / Sit Advisor' },
      { id: 'tiers', label: 'Weekly Tiers' },
      { id: 'trades', label: 'Trades & Waivers' },
      { id: 'trade-calc', label: 'Trade Calculator' },
      { id: 'root-boo', label: 'Root & Boo Hub' },
    ],
  },
  {
    id: 'analytics',
    label: 'Analytics',
    shortLabel: 'Analytics',
    tabs: [
      { id: 'analytics', label: 'Analytics & Luck' },
      { id: 'compare', label: 'Compare Teams' },
      { id: 'players', label: 'Top Players' },
      { id: 'draft', label: 'Draft & Brackets' },
    ],
  },
  {
    id: 'lore',
    label: 'League Lore',
    shortLabel: 'Lore',
    tabs: [
      { id: 'wrapped', label: 'Season Wrapped' },
      { id: 'rivalries', label: 'H2H Rivalries' },
      { id: 'champions', label: 'Past Champions' },
      { id: 'dynasty', label: 'Dynasty Hub' },
    ],
  },
];

export function findHubForTab(tabId) {
  for (const hub of NAV_HUBS) {
    if (hub.tabs.some((t) => t.id === tabId)) return hub.id;
  }
  return 'league';
}

export function readUrlState() {
  try {
    const params = new URLSearchParams(window.location.search);
    const rawEra = (params.get('era') || '').trim().toLowerCase();
    const rawSource = (params.get('source') || (rawEra === 'espn' ? 'archive' : 'sleeper'))
      .trim()
      .toLowerCase();
    const source = SOURCE_MAP[rawSource] ? rawSource : 'sleeper';
    const rawLeague = (params.get('league') || '').trim();
    const rawSeasonStr = (params.get('season') || '').trim();
    const rawSeason = Number(rawSeasonStr);
    const rawTab = (params.get('tab') || '').trim().toLowerCase();

    let validLeague = rawLeague;
    if (source === 'sleeper') {
      if (rawLeague.toLowerCase() === 'dynasty') {
        validLeague = DEFAULT_DYNASTY_LEAGUE_ID;
      } else if (/^\d+$/.test(rawLeague)) {
        validLeague = rawLeague;
      } else if (!rawLeague && REDRAFT_SEASON_TO_ID[rawSeasonStr]) {
        validLeague = REDRAFT_SEASON_TO_ID[rawSeasonStr];
      } else {
        validLeague = DEFAULT_LEAGUE_ID;
      }
    } else if (source === 'archive') {
      validLeague = rawLeague || '384444';
    }

    const supportedTabs = SOURCE_MAP[source]?.supportedTabs;
    const resolvedTab =
      VALID_TABS.has(rawTab) && (rawTab === 'faq' || !supportedTabs || supportedTabs.has(rawTab))
        ? rawTab
        : 'standings';

    return {
      source,
      leagueId: validLeague,
      season:
        rawSeason >= 2000 && rawSeason <= 2035
          ? rawSeason
          : source === 'archive'
          ? 2023
          : 2025,
      tab: resolvedTab,
    };
  } catch {
    return { source: 'sleeper', leagueId: DEFAULT_LEAGUE_ID, season: 2025, tab: 'standings' };
  }
}

const RETRYABLE_HTTP_STATUSES = new Set([502, 503, 504]);
const RETRY_DELAYS_MS = [1400, 2800, 4500];

function sleepWithSignal(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) {
      reject(new DOMException('Aborted', 'AbortError'));
      return;
    }
    let timer = null;
    function cleanup() {
      if (signal) signal.removeEventListener('abort', onAbort);
    }
    function onAbort() {
      if (timer != null) window.clearTimeout(timer);
      cleanup();
      reject(new DOMException('Aborted', 'AbortError'));
    }
    if (signal) signal.addEventListener('abort', onAbort, { once: true });
    timer = window.setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
  });
}

export async function fetchJson(url, fallbackError, signal, headers, onRetry) {
  const opts = {};
  if (signal) opts.signal = signal;
  if (headers && Object.keys(headers).length) opts.headers = headers;

  const maxRetries = RETRY_DELAYS_MS.length;
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    let res;
    try {
      res = await fetch(url, Object.keys(opts).length ? opts : undefined);
    } catch (netErr) {
      if (netErr?.name === 'AbortError' || signal?.aborted) throw netErr;
      if (attempt < maxRetries) {
        if (onRetry) onRetry(attempt + 1, maxRetries);
        await sleepWithSignal(RETRY_DELAYS_MS[attempt], signal);
        continue;
      }
      throw new Error(`${fallbackError} (Server unreachable — check your connection or retry)`);
    }

    const contentType = (res.headers?.get('content-type') || '').toLowerCase();
    const isAppJson = contentType.includes('application/json');
    if (RETRYABLE_HTTP_STATUSES.has(res.status) && !isAppJson && attempt < maxRetries) {
      if (onRetry) onRetry(attempt + 1, maxRetries);
      await sleepWithSignal(RETRY_DELAYS_MS[attempt], signal);
      continue;
    }

    const text = await res.text();
    let data = null;
    if (text) {
      try {
        data = JSON.parse(text);
      } catch {
        data = null;
      }
    }
    if (!res.ok) {
      throw new Error(data?.error || `${fallbackError} (HTTP ${res.status})`);
    }
    if (data === null) {
      throw new Error('Unexpected empty response from backend');
    }
    return data;
  }
  throw new Error(fallbackError);
}
