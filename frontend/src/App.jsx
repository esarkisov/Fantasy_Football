import React, { Suspense, lazy, useEffect, useMemo, useRef, useState } from 'react';
import {
  Avatar,
  InfoTip,
  SkeletonCard,
  formatRecord,
} from './components/SharedUI.jsx';
import StandingsView from './components/StandingsView.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import SourceBar, {
  FANTASY_SOURCES,
  SOURCE_MAP,
  buildSourceHeaders,
} from './components/SourceBar.jsx';

const AdvisorView = lazy(() => import('./components/AdvisorView.jsx'));
const AnalyticsView = lazy(() => import('./components/AnalyticsView.jsx'));
const ChampionsView = lazy(() => import('./components/ChampionsView.jsx'));
const CommandPaletteModal = lazy(() => import('./components/CommandPaletteModal.jsx'));
const CommishDrawer = lazy(() => import('./components/CommishDrawer.jsx'));
const CompareTeamsView = lazy(() => import('./components/CompareTeamsView.jsx'));
const DashboardModals = lazy(() => import('./components/DashboardModals.jsx'));
const DraftBracketsView = lazy(() => import('./components/DraftBracketsView.jsx'));
const DynastyView = lazy(() => import('./components/DynastyView.jsx'));
const FaqView = lazy(() => import('./components/FaqView.jsx'));
const MatchupsView = lazy(() => import('./components/MatchupsView.jsx'));
const PlayoffsView = lazy(() => import('./components/PlayoffsView.jsx'));
const RivalriesAwardsView = lazy(() => import('./components/RivalriesAwardsView.jsx'));
const RootAndBooView = lazy(() => import('./components/RootAndBooView.jsx'));
const SleeperLookupModal = lazy(() => import('./components/SleeperLookupModal.jsx'));
const TiersView = lazy(() => import('./components/TiersView.jsx'));
const TopPlayersView = lazy(() => import('./components/TopPlayersView.jsx'));
const TradeCalculatorView = lazy(() => import('./components/TradeCalculatorView.jsx'));
const TradesWaiversView = lazy(() => import('./components/TradesWaiversView.jsx'));
const TuesdayRecapModal = lazy(() => import('./components/TuesdayRecapModal.jsx'));
const WeeklyHistoryView = lazy(() => import('./components/WeeklyHistoryView.jsx'));
const WrappedView = lazy(() => import('./components/WrappedView.jsx'));

const DEFAULT_LEAGUE_ID = '1389533742569127936';
const DEFAULT_DYNASTY_LEAGUE_ID = '1332078771972345856';
const REDRAFT_SEASON_TO_ID = {
  '2025': '1234602859954184192',
  '2024': '1075862633930199040',
};
const REDRAFT_ID_TO_SEASON = {
  '1234602859954184192': '2025',
  '1075862633930199040': '2024',
};
const REDRAFT_SEASON_LEAGUE_IDS = new Set([
  DEFAULT_LEAGUE_ID,
  '1234602859954184192',
  '1075862633930199040',
]);
const VALID_TABS = new Set([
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

const NAV_HUBS = [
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

function HubIcon({ id }) {
  if (id === 'league') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
        <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
        <path d="M4 22h16" />
        <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
        <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
        <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
      </svg>
    );
  }
  if (id === 'tools') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M12 20V10" />
        <path d="M18 20V4" />
        <path d="M6 20v-4" />
        <circle cx="12" cy="7" r="2" />
        <circle cx="6" cy="13" r="2" />
        <circle cx="18" cy="4" r="2" />
      </svg>
    );
  }
  if (id === 'analytics') {
    return (
      <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <path d="M3 3v18h18" />
        <path d="m19 9-5 5-4-4-3 3" />
      </svg>
    );
  }
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20" />
      <path d="M8 7h6" />
      <path d="M8 11h8" />
    </svg>
  );
}

function findHubForTab(tabId) {
  for (const hub of NAV_HUBS) {
    if (hub.tabs.some((t) => t.id === tabId)) return hub.id;
  }
  return 'league';
}

function readUrlState() {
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

    return {
      source,
      leagueId: validLeague,
      season:
        rawSeason >= 2000 && rawSeason <= 2035
          ? rawSeason
          : source === 'archive'
          ? 2023
          : 2025,
      tab: VALID_TABS.has(rawTab) ? rawTab : 'standings',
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
    const timer = window.setTimeout(() => {
      cleanup();
      resolve();
    }, ms);
    const onAbort = () => {
      window.clearTimeout(timer);
      cleanup();
      reject(new DOMException('Aborted', 'AbortError'));
    };
    const cleanup = () => {
      if (signal) signal.removeEventListener('abort', onAbort);
    };
    if (signal) signal.addEventListener('abort', onAbort, { once: true });
  });
}

async function fetchJson(url, fallbackError, signal, headers, onRetry) {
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

    if (RETRYABLE_HTTP_STATUSES.has(res.status) && attempt < maxRetries) {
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

export default function App() {
  const initialUrl = useMemo(() => readUrlState(), []);
  const [source, setSource] = useState(initialUrl.source);
  const [leagueId, setLeagueId] = useState(initialUrl.leagueId);
  const [externalLeagueInput, setExternalLeagueInput] = useState(
    initialUrl.source === 'sleeper' ? '' : initialUrl.leagueId
  );
  const [externalSeason, setExternalSeason] = useState(initialUrl.season);
  const [sourceAuth, setSourceAuth] = useState({});
  const [league, setLeague] = useState(null);
  const [standings, setStandings] = useState([]);
  const [matchupsData, setMatchupsData] = useState(null);
  const [selectedWeek, setSelectedWeek] = useState(1);
  const [activeTab, setActiveTab] = useState(initialUrl.tab);
  const [sortBy, setSortBy] = useState({ key: 'rank', dir: 'asc' });
  const [loading, setLoading] = useState(true);
  const [matchupsLoading, setMatchupsLoading] = useState(false);
  const [error, setError] = useState('');
  const [refreshTick, setRefreshTick] = useState(0);
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [playoffOdds, setPlayoffOdds] = useState(null);
  const [playoffsLoading, setPlayoffsLoading] = useState(true);
  const [playoffsError, setPlayoffsError] = useState('');
  const [weeklyHistory, setWeeklyHistory] = useState(null);
  const [weeklyHistoryLoading, setWeeklyHistoryLoading] = useState(false);
  const [weeklyHistoryError, setWeeklyHistoryError] = useState('');
  const [selectedHistoryWeek, setSelectedHistoryWeek] = useState(1);
  const [topPlayersData, setTopPlayersData] = useState(null);
  const [topPlayersLoading, setTopPlayersLoading] = useState(false);
  const [topPlayersError, setTopPlayersError] = useState('');
  const [playerScope, setPlayerScope] = useState('season');
  const [playerWeek, setPlayerWeek] = useState(1);
  const [selectedPosition, setSelectedPosition] = useState('ALL');
  const [playerPages, setPlayerPages] = useState({});
  const [selectedPlayer, setSelectedPlayer] = useState(null);
  const [playerHistory, setPlayerHistory] = useState(null);
  const [playerHistoryLoading, setPlayerHistoryLoading] = useState(false);
  const [playerHistoryError, setPlayerHistoryError] = useState('');
  const [selectedTeam, setSelectedTeam] = useState(null);
  const [teamProfile, setTeamProfile] = useState(null);
  const [teamProfileLoading, setTeamProfileLoading] = useState(false);
  const [teamProfileError, setTeamProfileError] = useState('');
  const [analyticsData, setAnalyticsData] = useState(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [analyticsError, setAnalyticsError] = useState('');
  const [draftData, setDraftData] = useState(null);
  const [bracketsData, setBracketsData] = useState(null);
  const [draftBracketsLoading, setDraftBracketsLoading] = useState(false);
  const [draftBracketsError, setDraftBracketsError] = useState('');
  const [draftTargetLeagueId, setDraftTargetLeagueId] = useState('');
  const [seasonsData, setSeasonsData] = useState(null);
  const [espnArchiveData, setEspnArchiveData] = useState(null);
  const [syncingSeasons, setSyncingSeasons] = useState(false);
  const [tradesData, setTradesData] = useState(null);
  const [waiversData, setWaiversData] = useState(null);
  const [buyLowSellHighData, setBuyLowSellHighData] = useState(null);
  const [trendingData, setTrendingData] = useState(null);
  const [trendingLoading, setTrendingLoading] = useState(false);
  const [trendingHours, setTrendingHours] = useState(24);
  const [tradesWaiversLoading, setTradesWaiversLoading] = useState(false);
  const [tradesWaiversError, setTradesWaiversError] = useState('');
  const [advisorRosterId, setAdvisorRosterId] = useState(null);
  const [advisorData, setAdvisorData] = useState(null);
  const [advisorLoading, setAdvisorLoading] = useState(false);
  const [advisorError, setAdvisorError] = useState('');
  const [tiersData, setTiersData] = useState(null);
  const [tiersLoading, setTiersLoading] = useState(false);
  const [tiersError, setTiersError] = useState('');
  const [tiersScoring, setTiersScoring] = useState('');
  const [tiersHighlightRosterId, setTiersHighlightRosterId] = useState(null);
  const [tradeCalcData, setTradeCalcData] = useState(null);
  const [tradeCalcLoading, setTradeCalcLoading] = useState(false);
  const [tradeCalcError, setTradeCalcError] = useState('');
  const [tradeCalcFormat, setTradeCalcFormat] = useState(null);
  const [sleeperLookupOpen, setSleeperLookupOpen] = useState(false);
  const [recapModalOpen, setRecapModalOpen] = useState(false);
  const [savedSleeperUser, setSavedSleeperUser] = useState(() => {
    try {
      const raw = window.localStorage.getItem('ff_sleeper_user');
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  });
  const [myRosterId, setMyRosterId] = useState(null);
  const [lastTabByHub, setLastTabByHub] = useState({});
  const [rivalriesAwardsData, setRivalriesAwardsData] = useState(null);
  const [rivalriesAwardsLoading, setRivalriesAwardsLoading] = useState(false);
  const [rivalriesAwardsError, setRivalriesAwardsError] = useState('');
  const [wrappedData, setWrappedData] = useState(null);
  const [wrappedLoading, setWrappedLoading] = useState(false);
  const [wrappedError, setWrappedError] = useState('');
  const [wrappedTone, setWrappedTone] = useState('roast');
  const [wrappedScope, setWrappedScope] = useState('regular');
  const [wrappedAiTick, setWrappedAiTick] = useState(0);
  const refreshWrappedAiRef = useRef(false);
  const [modalLeagueId, setModalLeagueId] = useState(null);
  const [dynastyLeagueId, setDynastyLeagueId] = useState(() => {
    try {
      return window.localStorage.getItem('dynastyLeagueId') || DEFAULT_DYNASTY_LEAGUE_ID;
    } catch {
      return DEFAULT_DYNASTY_LEAGUE_ID;
    }
  });
  const [dynastyData, setDynastyData] = useState(null);
  const [dynastyLoading, setDynastyLoading] = useState(false);
  const [dynastyError, setDynastyError] = useState('');
  const [theme, setTheme] = useState(() => {
    try {
      const saved = window.localStorage.getItem('sleeper-dashboard-theme');
      return saved === 'light' || saved === 'dark' ? saved : 'dark';
    } catch {
      return 'dark';
    }
  });
  const [commishOpen, setCommishOpen] = useState(false);
  const [commishPrompt, setCommishPrompt] = useState(null);
  const [comparePair, setComparePair] = useState(null);
  const [cmdPaletteOpen, setCmdPaletteOpen] = useState(false);
  const [leagueMenuOpen, setLeagueMenuOpen] = useState(false);
  const [wakingMessage, setWakingMessage] = useState('');
  const [toast, setToast] = useState(null);
  const toastTimerRef = useRef(null);
  const leagueMenuRef = useRef(null);
  const forceRefreshRef = useRef(false);
  const commishPromptSeqRef = useRef(0);
  const retrySeqRef = useRef(0);
  const retryingRequestsRef = useRef(new Set());

  function handleAskCommish(promptText) {
    setCommishOpen(true);
    if (promptText) {
      setCommishPrompt({ id: ++commishPromptSeqRef.current, text: promptText });
    }
  }

  async function handleCopyShareLink() {
    try {
      await navigator.clipboard.writeText(window.location.href);
      showToast('Shareable link copied to clipboard');
    } catch {
      showToast('Copy failed — copy the URL from your address bar');
    }
  }

  function showToast(message) {
    if (!message) return;
    if (toastTimerRef.current) {
      window.clearTimeout(toastTimerRef.current);
    }
    setToast({ id: Date.now(), message });
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 2600);
  }

  useEffect(() => {
    return () => {
      if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    };
  }, []);

  // Global ⌘K / Ctrl+K shortcut for Command Palette
  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setCmdPaletteOpen((prev) => !prev);
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, []);

  // Close Switch League popover on outside click or Escape
  useEffect(() => {
    if (!leagueMenuOpen) return undefined;
    const onPointerDown = (e) => {
      if (leagueMenuRef.current && !leagueMenuRef.current.contains(e.target)) {
        setLeagueMenuOpen(false);
      }
    };
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setLeagueMenuOpen(false);
    };
    document.addEventListener('mousedown', onPointerDown);
    window.addEventListener('keydown', onKeyDown);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      window.removeEventListener('keydown', onKeyDown);
    };
  }, [leagueMenuOpen]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem('sleeper-dashboard-theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  const isSleeper = source === 'sleeper';
  const activeSourceCfg = SOURCE_MAP[source] || SOURCE_MAP.sleeper;
  const hasActiveLeague = Boolean(leagueId && leagueId.trim());

  function sourceQueryString(targetLeagueId = leagueId) {
    const params = new URLSearchParams({ league_id: targetLeagueId });
    if (!isSleeper) {
      params.set('source', source);
      params.set('season', String(externalSeason));
    }
    return `?${params.toString()}`;
  }

  function fetchApi(url, fallbackError, signal) {
    const finalUrl = forceRefreshRef.current
      ? `${url}${url.includes('?') ? '&' : '?'}refresh=1`
      : url;
    const headers = isSleeper ? undefined : buildSourceHeaders(source, sourceAuth);
    const reqId = ++retrySeqRef.current;
    return fetchJson(finalUrl, fallbackError, signal, headers, (attempt, total) => {
      retryingRequestsRef.current.add(reqId);
      setWakingMessage(`Waking up server — retrying automatically (${attempt}/${total})...`);
    }).finally(() => {
      if (retryingRequestsRef.current.delete(reqId) && retryingRequestsRef.current.size === 0) {
        setWakingMessage('');
      }
    });
  }

  function handleChangeSource(nextSource) {
    if (nextSource === source) return;
    setSource(nextSource);
    setError('');
    setPlayoffsError('');
    setWeeklyHistoryError('');
    setAnalyticsError('');
    setLeague(null);
    setStandings([]);
    setMatchupsData(null);
    setPlayoffOdds(null);
    setWeeklyHistory(null);
    setAnalyticsData(null);
    if (nextSource === 'sleeper') {
      setLeagueId(DEFAULT_LEAGUE_ID);
    } else if (nextSource === 'archive') {
      setLeagueId('384444');
      setExternalLeagueInput('384444');
      setExternalSeason((prev) => (prev >= 2013 && prev <= 2023 ? prev : 2023));
      const supported = SOURCE_MAP.archive?.supportedTabs;
      if (supported && !supported.has(activeTab)) {
        setActiveTab('standings');
      }
    } else {
      setLeagueId('');
      setExternalLeagueInput('');
      setLoading(false);
      setPlayoffsLoading(false);
      const supported = SOURCE_MAP[nextSource]?.supportedTabs;
      if (supported && !supported.has(activeTab)) {
        setActiveTab('standings');
      }
    }
  }

  useEffect(() => {
    try {
      const params = new URLSearchParams();
      if (source === 'archive') {
        params.set('era', 'espn');
        if (externalSeason !== 2023) {
          params.set('season', String(externalSeason));
        }
      } else if (!isSleeper) {
        params.set('source', source);
        if (leagueId) params.set('league', leagueId);
        params.set('season', String(externalSeason));
      } else {
        if (leagueId === DEFAULT_DYNASTY_LEAGUE_ID) {
          params.set('league', 'dynasty');
        } else if (REDRAFT_ID_TO_SEASON[leagueId]) {
          params.set('season', REDRAFT_ID_TO_SEASON[leagueId]);
        } else if (leagueId && leagueId !== DEFAULT_LEAGUE_ID) {
          params.set('league', leagueId);
        }
      }
      if (activeTab && activeTab !== 'standings') {
        params.set('tab', activeTab);
      }
      const qs = params.toString();
      const nextSearch = qs ? `?${qs}` : '';
      if (window.location.search !== nextSearch) {
        window.history.replaceState(null, '', `${window.location.pathname}${nextSearch}`);
      }
    } catch {
      // ignore history errors
    }
  }, [source, isSleeper, leagueId, externalSeason, activeTab]);

  useEffect(() => {
    function onPopState() {
      const next = readUrlState();
      setSource(next.source);
      setLeagueId(next.leagueId);
      setExternalSeason(next.season);
      setActiveTab(next.tab);
    }
    window.addEventListener('popstate', onPopState);
    return () => window.removeEventListener('popstate', onPopState);
  }, []);

  function openPlayerModal(player, explicitLeagueId = null) {
    setScheduleModalOpen(false);
    setSelectedTeam(null);
    setModalLeagueId(explicitLeagueId);
    setSelectedPlayer(player);
  }

  function openTeamModal(team, explicitLeagueId = null) {
    setScheduleModalOpen(false);
    setSelectedPlayer(null);
    setModalLeagueId(explicitLeagueId);
    setSelectedTeam(team);
  }

  function handleChangeDynastyLeagueId(newId) {
    setDynastyLeagueId(newId);
    try {
      window.localStorage.setItem('dynastyLeagueId', newId);
    } catch {
      // ignore storage errors
    }
  }

  useEffect(() => {
    if (!selectedPlayer && !selectedTeam && modalLeagueId !== null) {
      setModalLeagueId(null);
    }
  }, [selectedPlayer, selectedTeam, modalLeagueId]);

  useEffect(() => {
    if (!scheduleModalOpen && !selectedPlayer && !selectedTeam) return;
    function onKeyDown(e) {
      if (e.key === 'Escape') {
        setScheduleModalOpen(false);
        setSelectedPlayer(null);
        setSelectedTeam(null);
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [scheduleModalOpen, selectedPlayer, selectedTeam]);

  useEffect(() => {
    if (!selectedTeam) return;
    const controller = new AbortController();

    async function loadTeamProfile() {
      setTeamProfileLoading(true);
      setTeamProfileError('');
      setTeamProfile(null);
      try {
        const targetLeague = modalLeagueId || leagueId;
        const json = await fetchApi(
          `/api/teams/${selectedTeam.roster_id}?league_id=${encodeURIComponent(targetLeague)}`,
          'Failed to load team profile',
          controller.signal
        );
        setTeamProfile(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setTeamProfileError(err.message || 'Unable to load team profile');
        }
      } finally {
        if (!controller.signal.aborted) setTeamProfileLoading(false);
      }
    }

    loadTeamProfile();
    return () => controller.abort();
  }, [selectedTeam, leagueId, modalLeagueId, refreshTick]);

  useEffect(() => {
    const controller = new AbortController();
    fetchJson('/api/espn-archive', 'Failed to load ESPN archive', controller.signal)
      .then((json) => setEspnArchiveData(json))
      .catch(() => {});
    return () => controller.abort();
  }, []);

  useEffect(() => {
    const targetSeasonsLeagueId =
      source === 'archive' || (isSleeper && REDRAFT_SEASON_LEAGUE_IDS.has(leagueId))
        ? DEFAULT_LEAGUE_ID
        : isSleeper && hasActiveLeague
        ? leagueId
        : null;
    if (!targetSeasonsLeagueId) {
      setSeasonsData(null);
      return;
    }
    const controller = new AbortController();
    fetchApi(
      `/api/seasons?league_id=${encodeURIComponent(targetSeasonsLeagueId)}`,
      'Failed to load seasons',
      controller.signal
    )
      .then((json) => {
        setSeasonsData(json);
      })
      .catch((err) => {
        if (err.name !== 'AbortError') setSeasonsData(null);
      });
    return () => controller.abort();
  }, [isSleeper, source, hasActiveLeague, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'analytics' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadAnalytics() {
      setAnalyticsLoading(true);
      setAnalyticsError('');
      try {
        const json = await fetchApi(
          `/api/analytics${sourceQueryString()}`,
          'Failed to load manager analytics',
          controller.signal
        );
        setAnalyticsData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setAnalyticsError(err.message || 'Unable to load manager analytics');
        }
      } finally {
        if (!controller.signal.aborted) setAnalyticsLoading(false);
      }
    }

    loadAnalytics();
    return () => controller.abort();
  }, [activeTab, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    setDraftTargetLeagueId('');
  }, [leagueId]);

  useEffect(() => {
    if (activeTab !== 'draft') return;
    const controller = new AbortController();

    async function loadDraftAndBrackets() {
      setDraftBracketsLoading(true);
      setDraftBracketsError('');
      try {
        const draftParams = new URLSearchParams({ league_id: leagueId });
        if (draftTargetLeagueId) {
          draftParams.set('target_league_id', draftTargetLeagueId);
        }
        const bracketLeagueId =
          draftTargetLeagueId && draftTargetLeagueId !== 'all' ? draftTargetLeagueId : leagueId;
        const [draftJson, bracketsJson] = await Promise.all([
          fetchApi(
            `/api/draft-report?${draftParams.toString()}`,
            'Failed to load draft report',
            controller.signal
          ),
          fetchApi(
            `/api/brackets?league_id=${encodeURIComponent(bracketLeagueId)}`,
            'Failed to load playoff brackets',
            controller.signal
          ),
        ]);
        setDraftData(draftJson);
        setBracketsData(bracketsJson);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setDraftBracketsError(err.message || 'Unable to load draft and brackets');
        }
      } finally {
        if (!controller.signal.aborted) setDraftBracketsLoading(false);
      }
    }

    loadDraftAndBrackets();
    return () => controller.abort();
  }, [activeTab, leagueId, draftTargetLeagueId, refreshTick]);

  useEffect(() => {
    if (standings.length && (!advisorRosterId || !standings.some((t) => t.roster_id === advisorRosterId))) {
      setAdvisorRosterId(standings[0].roster_id);
    }
  }, [standings, advisorRosterId]);

  useEffect(() => {
    if (activeTab !== 'trades') return;
    const controller = new AbortController();

    async function loadTradesAndWaivers() {
      setTradesWaiversLoading(true);
      setTradesWaiversError('');
      try {
        const query = `?league_id=${encodeURIComponent(leagueId)}`;
        const [tradesJson, waiversJson, blshJson] = await Promise.all([
          fetchApi(`/api/trades${query}`, 'Failed to load trades', controller.signal),
          fetchApi(`/api/waivers${query}`, 'Failed to load waiver gems', controller.signal),
          fetchApi(
            `/api/nflverse/buy-low-sell-high${query}`,
            'Failed to load buy-low/sell-high',
            controller.signal
          ).catch(() => null),
        ]);
        setTradesData(tradesJson);
        setWaiversData(waiversJson);
        setBuyLowSellHighData(blshJson);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setTradesWaiversError(err.message || 'Unable to load trades and waivers');
        }
      } finally {
        if (!controller.signal.aborted) setTradesWaiversLoading(false);
      }
    }

    loadTradesAndWaivers();
    return () => controller.abort();
  }, [activeTab, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'advisor' || !advisorRosterId) return;
    const controller = new AbortController();

    async function loadAdvisor() {
      setAdvisorLoading(true);
      setAdvisorError('');
      try {
        const json = await fetchApi(
          `/api/advisor/${advisorRosterId}?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load lineup advisor',
          controller.signal
        );
        setAdvisorData({
          ...json,
          roster_id: advisorRosterId,
          _leagueId: leagueId,
          _refreshTick: refreshTick,
        });
      } catch (err) {
        if (err.name !== 'AbortError') {
          setAdvisorError(err.message || 'Unable to load lineup advisor');
        }
      } finally {
        if (!controller.signal.aborted) setAdvisorLoading(false);
      }
    }

    loadAdvisor();
    return () => controller.abort();
  }, [activeTab, advisorRosterId, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'tiers') return;
    const controller = new AbortController();

    async function loadTiers() {
      setTiersLoading(true);
      setTiersError('');
      try {
        const params = new URLSearchParams();
        if (isSleeper && leagueId) params.set('league_id', leagueId);
        if (tiersScoring) params.set('scoring', tiersScoring);
        const qs = params.toString() ? `?${params.toString()}` : '';
        const json = await fetchApi(
          `/api/tiers${qs}`,
          'Failed to load Boris Chen weekly tiers',
          controller.signal
        );
        setTiersData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setTiersError(err.message || 'Unable to load Boris Chen weekly tiers');
        }
      } finally {
        if (!controller.signal.aborted) setTiersLoading(false);
      }
    }

    loadTiers();
    return () => controller.abort();
  }, [activeTab, isSleeper, leagueId, tiersScoring, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'rivalries' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadRivalriesAwards() {
      setRivalriesAwardsLoading(true);
      setRivalriesAwardsError('');
      try {
        const json = await fetchApi(
          `/api/rivalries-awards${sourceQueryString()}`,
          'Failed to load rivalries and awards',
          controller.signal
        );
        setRivalriesAwardsData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setRivalriesAwardsError(err.message || 'Unable to load rivalries and awards');
        }
      } finally {
        if (!controller.signal.aborted) setRivalriesAwardsLoading(false);
      }
    }

    loadRivalriesAwards();
    return () => controller.abort();
  }, [activeTab, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'wrapped' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadWrapped() {
      setWrappedLoading(true);
      setWrappedError('');
      try {
        const baseQs = sourceQueryString();
        const sep = baseQs.includes('?') ? '&' : '?';
        const refreshAiParam = refreshWrappedAiRef.current ? '&refresh_ai=1' : '';
        refreshWrappedAiRef.current = false;
        const json = await fetchApi(
          `/api/wrapped${baseQs}${sep}tone=${encodeURIComponent(wrappedTone)}&scope=${encodeURIComponent(wrappedScope)}${refreshAiParam}`,
          'Failed to load Season Wrapped',
          controller.signal
        );
        setWrappedData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setWrappedError(err.message || 'Unable to load Season Wrapped');
        }
      } finally {
        if (!controller.signal.aborted) setWrappedLoading(false);
      }
    }

    loadWrapped();
    return () => controller.abort();
  }, [activeTab, source, externalSeason, leagueId, hasActiveLeague, wrappedTone, wrappedScope, wrappedAiTick, refreshTick]);

  // Clear cached tab payloads when switching source, league, or season
  useEffect(() => {
    setAnalyticsData(null);
    setWrappedData(null);
    setTradeCalcData(null);
    setTradeCalcFormat(null);
    setTrendingData(null);
    setAdvisorData(null);
    setCommishPrompt(null);
    setComparePair(null);
  }, [source, externalSeason, leagueId]);

  // Restore or auto-pin "My Team" for the active league (from localStorage or Sleeper user match)
  useEffect(() => {
    if (!standings.length || !leagueId) {
      setMyRosterId(null);
      return;
    }
    const validIds = new Set(standings.map((t) => t.roster_id));
    let resolved = null;
    try {
      const saved = window.localStorage.getItem(`ff_my_team_${leagueId}`);
      if (saved && validIds.has(Number(saved))) {
        resolved = Number(saved);
      }
    } catch {
      // ignore storage errors
    }
    if (resolved == null && savedSleeperUser?.user_id) {
      const byOwner = standings.find(
        (t) =>
          (t.owner_id && String(t.owner_id) === String(savedSleeperUser.user_id)) ||
          (t.username &&
            savedSleeperUser.username &&
            t.username.toLowerCase() === savedSleeperUser.username.toLowerCase())
      );
      if (byOwner) resolved = byOwner.roster_id;
    }
    setMyRosterId(resolved);
    if (resolved != null) {
      setAdvisorRosterId(resolved);
      setTiersHighlightRosterId(resolved);
    }
  }, [standings, leagueId, savedSleeperUser]);

  function handleChangeMyRosterId(nextRid) {
    const val = nextRid ? Number(nextRid) : null;
    setMyRosterId(val);
    if (val != null) {
      setAdvisorRosterId(val);
      setTiersHighlightRosterId(val);
      const picked = standings.find((t) => t.roster_id === val);
      if (picked) showToast(`Pinned ${picked.team_name} as My Team`);
    } else {
      setTiersHighlightRosterId(null);
      showToast('Unpinned My Team');
    }
    try {
      if (val != null) {
        window.localStorage.setItem(`ff_my_team_${leagueId}`, String(val));
      } else {
        window.localStorage.removeItem(`ff_my_team_${leagueId}`);
      }
    } catch {
      // ignore storage errors
    }
  }

  function handleSelectSleeperUserLeague(lg, userObj) {
    if (userObj) {
      setSavedSleeperUser(userObj);
      try {
        window.localStorage.setItem('ff_sleeper_user', JSON.stringify(userObj));
      } catch {
        // ignore storage errors
      }
    }
    setSource('sleeper');
    setLeagueId(String(lg.league_id));
    if (lg.league_type === 'dynasty') {
      handleChangeDynastyLeagueId(String(lg.league_id));
    }
    setActiveTab('standings');
  }

  useEffect(() => {
    if (activeTab !== 'trade-calc' || !isSleeper || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadTradeCalc() {
      setTradeCalcLoading(true);
      setTradeCalcError('');
      try {
        const params = new URLSearchParams({ league_id: leagueId });
        if (tradeCalcFormat) {
          params.set('is_dynasty', tradeCalcFormat.is_dynasty ? 'true' : 'false');
          params.set('num_qbs', String(tradeCalcFormat.num_qbs));
          params.set('ppr', String(tradeCalcFormat.ppr));
        }
        const json = await fetchApi(
          `/api/trade-calculator?${params.toString()}`,
          'Failed to load Trade Calculator',
          controller.signal
        );
        setTradeCalcData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setTradeCalcError(err.message || 'Unable to load FantasyCalc trade values');
        }
      } finally {
        if (!controller.signal.aborted) setTradeCalcLoading(false);
      }
    }

    loadTradeCalc();
    return () => controller.abort();
  }, [activeTab, isSleeper, leagueId, hasActiveLeague, tradeCalcFormat, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'trades' || !isSleeper || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadTrending() {
      setTrendingLoading(true);
      try {
        const json = await fetchApi(
          `/api/trending-waivers?league_id=${encodeURIComponent(leagueId)}&hours=${trendingHours}`,
          'Failed to load trending waivers',
          controller.signal
        );
        setTrendingData(json);
      } catch {
        // Non-fatal: rest of Trades & Waivers tab continues cleanly
      } finally {
        if (!controller.signal.aborted) setTrendingLoading(false);
      }
    }

    loadTrending();
    return () => controller.abort();
  }, [activeTab, isSleeper, leagueId, hasActiveLeague, trendingHours, refreshTick]);

  // Silently prefetch Analytics & Season Wrapped after initial Standings load so tab switches feel instant
  useEffect(() => {
    if (loading || !standings.length || !hasActiveLeague) return;
    if (!isSleeper && source !== 'archive') return;
    if (analyticsData && wrappedData) return;

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      const baseQs = sourceQueryString();
      const sep = baseQs.includes('?') ? '&' : '?';
      if (!analyticsData && activeTab !== 'analytics') {
        fetchApi(`/api/analytics${baseQs}`, 'Prefetch analytics', controller.signal)
          .then((json) => {
            if (!controller.signal.aborted) setAnalyticsData((prev) => prev || json);
          })
          .catch(() => {});
      }
      if (!wrappedData && activeTab !== 'wrapped') {
        fetchApi(
          `/api/wrapped${baseQs}${sep}tone=${encodeURIComponent(wrappedTone)}&scope=${encodeURIComponent(wrappedScope)}`,
          'Prefetch wrapped',
          controller.signal
        )
          .then((json) => {
            if (!controller.signal.aborted) setWrappedData((prev) => prev || json);
          })
          .catch(() => {});
      }
    }, 450);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loading, standings.length, hasActiveLeague, isSleeper, source, leagueId, externalSeason]);

  useEffect(() => {
    if (activeTab !== 'dynasty' || !dynastyLeagueId) return;
    const controller = new AbortController();

    async function loadDynasty() {
      setDynastyLoading(true);
      setDynastyError('');
      try {
        const json = await fetchApi(
          `/api/dynasty?league_id=${encodeURIComponent(dynastyLeagueId)}`,
          'Failed to load dynasty league',
          controller.signal
        );
        setDynastyData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setDynastyError(err.message || 'Unable to load dynasty league');
        }
      } finally {
        if (!controller.signal.aborted) setDynastyLoading(false);
      }
    }

    loadDynasty();
    return () => controller.abort();
  }, [activeTab, dynastyLeagueId, refreshTick]);

  useEffect(() => {
    if (!selectedPlayer) return;
    const controller = new AbortController();

    async function loadPlayerHistory() {
      setPlayerHistoryLoading(true);
      setPlayerHistoryError('');
      setPlayerHistory(null);
      try {
        const targetLeague = modalLeagueId || leagueId;
        const json = await fetchApi(
          `/api/players/${encodeURIComponent(selectedPlayer.player_id)}/history?league_id=${encodeURIComponent(targetLeague)}`,
          'Failed to load player history',
          controller.signal
        );
        setPlayerHistory(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setPlayerHistoryError(err.message || 'Unable to load player history');
        }
      } finally {
        if (!controller.signal.aborted) setPlayerHistoryLoading(false);
      }
    }

    loadPlayerHistory();
    return () => controller.abort();
  }, [selectedPlayer, leagueId, modalLeagueId, refreshTick]);

  useEffect(() => {
    if (!hasActiveLeague) {
      setLoading(false);
      return;
    }
    const controller = new AbortController();

    async function loadOverview() {
      setLoading(true);
      setError('');
      try {
        const query = sourceQueryString();
        const [leagueJson, standingsJson] = await Promise.all([
          fetchApi(`/api/league${query}`, 'Failed to load league', controller.signal),
          fetchApi(`/api/standings${query}`, 'Failed to load standings', controller.signal),
        ]);

        setLeague(leagueJson);
        setStandings(standingsJson);

        const defaultWeek = leagueJson.leg || leagueJson.nfl_state?.week || 1;
        setSelectedWeek(Math.min(18, Math.max(1, Number(defaultWeek) || 1)));
      } catch (err) {
        if (err.name !== 'AbortError') {
          setError(err.message || 'Unable to connect to backend');
        }
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }

    loadOverview();
    return () => controller.abort();
  }, [source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    if (!hasActiveLeague) {
      setPlayoffsLoading(false);
      return;
    }
    const controller = new AbortController();

    async function loadPlayoffs() {
      setPlayoffsLoading(true);
      setPlayoffsError('');
      try {
        const json = await fetchApi(
          `/api/playoffs${sourceQueryString()}`,
          'Failed to load playoff odds',
          controller.signal
        );
        setPlayoffOdds(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setPlayoffsError(err.message || 'Unable to calculate playoff odds');
        }
      } finally {
        if (!controller.signal.aborted) setPlayoffsLoading(false);
      }
    }

    loadPlayoffs();
    return () => controller.abort();
  }, [source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'history' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadWeeklyHistory() {
      setWeeklyHistoryLoading(true);
      setWeeklyHistoryError('');
      try {
        const json = await fetchApi(
          `/api/weekly-history${sourceQueryString()}`,
          'Failed to load weekly history',
          controller.signal
        );
        setWeeklyHistory(json);
        const weeks = json?.weeks || [];
        if (weeks.length) {
          setSelectedHistoryWeek((prev) =>
            prev === 'eos' || weeks.some((w) => w.week === prev)
              ? prev
              : weeks[weeks.length - 1].week
          );
        } else {
          setSelectedHistoryWeek(1);
        }
      } catch (err) {
        if (err.name !== 'AbortError') {
          setWeeklyHistoryError(err.message || 'Unable to load weekly history');
        }
      } finally {
        if (!controller.signal.aborted) setWeeklyHistoryLoading(false);
      }
    }

    loadWeeklyHistory();
    return () => controller.abort();
  }, [activeTab, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'players' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadTopPlayers() {
      setTopPlayersLoading(true);
      setTopPlayersError('');
      try {
        const effectiveScope = isSleeper ? playerScope : 'season';
        const params = new URLSearchParams({
          league_id: leagueId,
          scope: effectiveScope,
          limit: '500',
        });
        if (!isSleeper) {
          params.set('source', source);
          params.set('season', String(externalSeason));
        } else if (effectiveScope === 'week') {
          params.set('week', String(playerWeek));
        }
        const json = await fetchApi(
          `/api/top-players?${params.toString()}`,
          'Failed to load top players',
          controller.signal
        );
        setTopPlayersData(json);
        setPlayerPages({});
      } catch (err) {
        if (err.name !== 'AbortError') {
          setTopPlayersError(err.message || 'Unable to load top players');
        }
      } finally {
        if (!controller.signal.aborted) setTopPlayersLoading(false);
      }
    }

    loadTopPlayers();
    return () => controller.abort();
  }, [activeTab, source, isSleeper, externalSeason, leagueId, hasActiveLeague, playerScope, playerWeek, refreshTick]);

  useEffect(() => {
    if (!hasActiveLeague) return;
    const needForStandingsBanner = activeTab === 'standings' && myRosterId != null;
    if (activeTab !== 'matchups' && !needForStandingsBanner) return;
    const controller = new AbortController();

    async function loadMatchups() {
      if (activeTab === 'matchups') {
        setMatchupsLoading(true);
        setError('');
      }
      try {
        const json = await fetchApi(
          `/api/matchups/${selectedWeek}${sourceQueryString()}`,
          'Failed to load matchups',
          controller.signal
        );
        setMatchupsData(json);
      } catch (err) {
        if (err.name !== 'AbortError' && activeTab === 'matchups') {
          setError(err.message || 'Unable to load matchups');
        }
      } finally {
        if (!controller.signal.aborted && activeTab === 'matchups') {
          setMatchupsLoading(false);
        }
      }
    }

    loadMatchups();
    return () => controller.abort();
  }, [activeTab, myRosterId, selectedWeek, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  // Silently fetch advisor alerts for pinned team on Standings so BYE/OUT warnings appear immediately
  useEffect(() => {
    if (activeTab !== 'standings' || !isSleeper || !hasActiveLeague || myRosterId == null) return;
    if (
      advisorData &&
      advisorData.roster_id === myRosterId &&
      advisorData._leagueId === leagueId &&
      advisorData._refreshTick === refreshTick
    ) {
      return;
    }
    const controller = new AbortController();

    fetchApi(
      `/api/advisor/${myRosterId}?league_id=${encodeURIComponent(leagueId)}`,
      'Prefetch advisor alerts',
      controller.signal
    )
      .then((json) => {
        if (!controller.signal.aborted) {
          setAdvisorData({
            ...json,
            roster_id: myRosterId,
            _leagueId: leagueId,
            _refreshTick: refreshTick,
          });
        }
      })
      .catch(() => {});

    return () => controller.abort();
  }, [activeTab, isSleeper, hasActiveLeague, myRosterId, leagueId, refreshTick]);

  useEffect(() => {
    forceRefreshRef.current = false;
  }, [refreshTick]);

  const playoffByRosterId = useMemo(() => {
    const map = {};
    for (const item of playoffOdds?.teams || []) {
      map[item.roster_id] = item;
    }
    return map;
  }, [playoffOdds]);

  const sortedStandings = useMemo(() => {
    const copy = [...standings];
    const dir = sortBy.dir === 'asc' ? 1 : -1;
    copy.sort((a, b) => {
      if (sortBy.key === 'diff') {
        return ((a.fpts - a.fpts_against) - (b.fpts - b.fpts_against)) * dir;
      }
      if (sortBy.key === 'playoff_pct') {
        const pctA = playoffByRosterId[a.roster_id]?.playoff_pct ?? -1;
        const pctB = playoffByRosterId[b.roster_id]?.playoff_pct ?? -1;
        return (pctA - pctB) * dir;
      }
      return ((a[sortBy.key] ?? 0) - (b[sortBy.key] ?? 0)) * dir;
    });
    return copy;
  }, [standings, sortBy, playoffByRosterId]);

  const maxPoints = useMemo(() => {
    return standings.reduce(
      (max, team) => Math.max(max, team.fpts || 0, team.fpts_against || 0),
      1
    );
  }, [standings]);

  const kpis = useMemo(() => {
    if (!standings.length) return null;
    const leader = standings[0];
    const topScorer = [...standings].sort((a, b) => b.fpts - a.fpts)[0];
    const byPA = [...standings].sort((a, b) => a.fpts_against - b.fpts_against);
    const easiestSchedule = byPA[0];
    const toughestSchedule = byPA[byPA.length - 1];
    return { leader, topScorer, toughestSchedule, easiestSchedule };
  }, [standings]);

  const scheduleModel = useMemo(() => {
    if (!standings.length) return { teams: [], avgPA: 0 };
    const totalPA = standings.reduce((sum, team) => sum + (team.fpts_against || 0), 0);
    const avgPA = totalPA / standings.length;
    const teams = [...standings]
      .sort((a, b) => (a.fpts_against - b.fpts_against) || (a.rank - b.rank))
      .map((team, idx) => {
        const games = team.wins + team.losses + team.ties;
        return {
          ...team,
          scheduleRank: idx + 1,
          paPerGame: games > 0 ? team.fpts_against / games : 0,
          vsAvgPA: team.fpts_against - avgPA,
        };
      });
    return { teams, avgPA };
  }, [standings]);

  async function handleSyncPastSeasons() {
    setSyncingSeasons(true);
    setTopPlayersError('');
    try {
      const res = await fetch(
        `/api/player-stats/sync?league_id=${encodeURIComponent(leagueId)}`,
        { method: 'POST' }
      );
      const json = await res.json();
      if (!res.ok) throw new Error(json.error || 'Failed to sync past seasons');
      setRefreshTick((t) => t + 1);
      showToast('Past seasons synced');
    } catch (err) {
      setTopPlayersError(err.message || 'Failed to sync past seasons');
    } finally {
      setSyncingSeasons(false);
    }
  }

  const activeHistoryWeekObj = useMemo(() => {
    const weeks = weeklyHistory?.weeks || [];
    if (!weeks.length) return null;
    return weeks.find((w) => w.week === selectedHistoryWeek) || weeks[weeks.length - 1];
  }, [weeklyHistory, selectedHistoryWeek]);

  function goHome() {
    setSource('sleeper');
    setLeagueId(DEFAULT_LEAGUE_ID);
    setActiveTab('standings');
  }

  const isHomeView =
    source === 'sleeper' &&
    leagueId === DEFAULT_LEAGUE_ID &&
    activeTab === 'standings';

  function handleSort(key) {
    setSortBy((prev) => ({
      key,
      dir: prev.key === key && prev.dir === 'desc' ? 'asc' : key === 'rank' ? 'asc' : 'desc',
    }));
  }

  const visibleHubs = useMemo(
    () =>
      NAV_HUBS.map((hub) => ({
        ...hub,
        tabs: hub.tabs.filter((t) => activeSourceCfg.supportedTabs.has(t.id)),
      })).filter((hub) => hub.tabs.length > 0),
    [activeSourceCfg]
  );

  const flatVisibleTabs = useMemo(
    () =>
      visibleHubs.flatMap((hub) =>
        hub.tabs.map((tab) => ({ ...tab, hubId: hub.id, hubLabel: hub.label }))
      ),
    [visibleHubs]
  );

  const myMatchup = useMemo(() => {
    if (myRosterId == null || !matchupsData?.matchups?.length) return null;
    for (const m of matchupsData.matchups) {
      const mine = (m.teams || []).find((t) => t.roster_id === myRosterId);
      if (mine) {
        const opp = (m.teams || []).find((t) => t.roster_id !== myRosterId) || null;
        const myPoints = Number(mine.points ?? 0);
        const oppPoints = Number(opp?.points ?? 0);
        return {
          week: matchupsData.week || selectedWeek,
          opponent: opp,
          myPoints,
          oppPoints,
          hasScores: myPoints > 0 || oppPoints > 0,
          myProj: mine.projected_points ?? null,
          oppProj: opp?.projected_points ?? null,
        };
      }
    }
    return null;
  }, [myRosterId, matchupsData, selectedWeek]);

  const myAdvisorAlerts = useMemo(() => {
    if (myRosterId == null || !advisorData?.starters?.length) return [];
    if (advisorData._leagueId && advisorData._leagueId !== leagueId) return [];
    if (advisorData.roster_id != null && advisorData.roster_id !== myRosterId) return [];
    return advisorData.starters
      .filter((p) => p.on_bye || p.is_out)
      .map((p) => ({
        player_id: p.player_id,
        name: p.name,
        reason: p.on_bye ? 'BYE' : p.injury_status || 'OUT',
      }));
  }, [myRosterId, advisorData, leagueId]);

  function handleForceRefresh() {
    forceRefreshRef.current = true;
    setRefreshTick((t) => t + 1);
    showToast('Refreshing live league data...');
  }

  function handleToggleTheme() {
    setTheme((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      showToast(`Switched to ${next === 'light' ? 'Light' : 'Dark'} Mode`);
      return next;
    });
  }

  function handleSelectHub(hub) {
    const remembered = lastTabByHub[hub.id];
    const nextTab =
      remembered && hub.tabs.some((t) => t.id === remembered)
        ? remembered
        : hub.tabs[0].id;
    setActiveTab(nextTab);
  }

  const currentHubId = activeTab === 'faq' ? null : findHubForTab(activeTab);
  const activeHub = visibleHubs.find((h) => h.id === currentHubId) || visibleHubs[0];

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="league-identity">
          <button
            type="button"
            className="player-link-btn"
            onClick={goHome}
            title="Return to Home (Sleeper Redraft Standings)"
            aria-label="Return to Home"
            style={{ padding: 0, lineHeight: 0 }}
          >
            <Avatar src={league?.avatar_url} name={league?.name || activeSourceCfg.label} size="lg" />
          </button>
          <div>
            <button
              type="button"
              className="player-link-btn"
              onClick={goHome}
              title="Return to Home (Sleeper Redraft Standings)"
              style={{ textAlign: 'left', padding: 0 }}
            >
              <h1>{league?.name || `${activeSourceCfg.label} Fantasy Dashboard`}</h1>
            </button>
            <div className="badges">
              <span className="badge badge-accent">{activeSourceCfg.label}</span>
              {league?.season && <span className="badge">{league.season} Season</span>}
              {league?.league_type && <span className="badge">{league.league_type}</span>}
              {league?.status && <span className="badge">{league.status.replace('_', ' ')}</span>}
              {league?.nfl_state?.week && (
                <span className="badge">NFL Week {league.nfl_state.week}</span>
              )}
              {league?.total_rosters && <span className="badge">{league.total_rosters} Teams</span>}
            </div>
          </div>
        </div>

        <div className="controls topbar-controls">
          {standings.length > 0 && (
            <select
              className="my-team-select"
              value={myRosterId || ''}
              onChange={(e) => handleChangeMyRosterId(e.target.value)}
              aria-label="Pin My Team"
              title="Pin your team to highlight it across Standings, Matchups, Tiers, Advisor, Playoffs, and Trade Calculator"
            >
              <option value="">My Team: None</option>
              {standings.map((t) => (
                <option key={t.roster_id} value={t.roster_id}>
                  ★ {t.team_name}
                </option>
              ))}
            </select>
          )}
          {isSleeper && (
            <div className="scope-toggle" role="group" aria-label="Quick League Switcher">
              <button
                type="button"
                className={`tab ${leagueId === DEFAULT_LEAGUE_ID ? 'active' : ''}`}
                onClick={() => {
                  setLeagueId(DEFAULT_LEAGUE_ID);
                  showToast('Switched to Redraft');
                }}
              >
                Redraft
              </button>
              <button
                type="button"
                className={`tab ${leagueId === dynastyLeagueId ? 'active' : ''}`}
                onClick={() => {
                  setLeagueId(dynastyLeagueId);
                  showToast('Switched to Dynasty');
                }}
              >
                Dynasty
              </button>
            </div>
          )}
          {isSleeper && seasonsData?.seasons?.length > 1 && (
            <select
              value={leagueId}
              onChange={(e) => setLeagueId(e.target.value)}
              aria-label="Select Season"
            >
              {seasonsData.seasons.map((s) => (
                <option key={s.league_id} value={s.league_id}>
                  {s.season} Season
                </option>
              ))}
            </select>
          )}

          <button
            type="button"
            className="btn btn-secondary cmd-k-trigger"
            onClick={() => setCmdPaletteOpen(true)}
            title="Quick Search (⌘K or Ctrl+K)"
            aria-label="Quick Search"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <circle cx="11" cy="11" r="8" />
              <path d="m21 21-4.3-4.3" />
            </svg>
            <span className="cmd-k-label">Search</span>
            <kbd className="cmd-kbd">⌘K</kbd>
          </button>

          <div className="league-menu-wrap" ref={leagueMenuRef}>
            <button
              type="button"
              className={`btn btn-secondary league-menu-btn ${leagueMenuOpen ? 'open' : ''}`}
              onClick={() => setLeagueMenuOpen((prev) => !prev)}
              aria-expanded={leagueMenuOpen}
              aria-haspopup="menu"
              title="Switch fantasy platform or look up Sleeper leagues"
            >
              <span>Switch League</span>
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m6 9 6 6 6-6" />
              </svg>
            </button>
            {leagueMenuOpen && (
              <div className="league-popover" role="menu">
                <div className="league-popover-section">
                  <label htmlFor="topbar-source-select" className="league-popover-label">
                    Platform / Archive
                  </label>
                  <select
                    id="topbar-source-select"
                    value={source}
                    onChange={(e) => {
                      handleChangeSource(e.target.value);
                      setLeagueMenuOpen(false);
                    }}
                    aria-label="Select Fantasy Source"
                  >
                    {FANTASY_SOURCES.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </div>
                {isSleeper && (
                  <button
                    type="button"
                    className="btn league-popover-action"
                    onClick={() => {
                      setLeagueMenuOpen(false);
                      setSleeperLookupOpen(true);
                    }}
                  >
                    Find My Sleeper Leagues
                  </button>
                )}
                <button
                  type="button"
                  className="btn btn-secondary league-popover-action"
                  onClick={() => {
                    setLeagueMenuOpen(false);
                    handleCopyShareLink();
                  }}
                >
                  Copy Shareable Link
                </button>
                {!isHomeView && (
                  <button
                    type="button"
                    className="btn btn-secondary league-popover-action"
                    onClick={() => {
                      setLeagueMenuOpen(false);
                      goHome();
                    }}
                  >
                    Back to Default League
                  </button>
                )}
              </div>
            )}
          </div>

          <div className="topbar-icon-group">
            <button
              className="btn btn-secondary btn-icon"
              type="button"
              onClick={handleForceRefresh}
              disabled={loading || matchupsLoading || !hasActiveLeague}
              aria-label="Refresh live data"
              title="Refresh live data"
            >
              <svg
                className={loading || matchupsLoading ? 'spin-icon' : ''}
                width="15"
                height="15"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2.2"
                strokeLinecap="round"
                strokeLinejoin="round"
                aria-hidden="true"
              >
                <path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8" />
                <path d="M3 3v5h5" />
                <path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16" />
                <path d="M16 16h5v5" />
              </svg>
            </button>
            <button
              className={`btn btn-compact-faq ${activeTab === 'faq' ? '' : 'btn-secondary'}`}
              type="button"
              onClick={() => setActiveTab((prev) => (prev === 'faq' ? 'standings' : 'faq'))}
              aria-label="FAQ and Metric Glossary"
              title="FAQ & Metric Glossary"
            >
              FAQ
            </button>
            <button
              className="btn btn-secondary btn-icon"
              type="button"
              onClick={handleToggleTheme}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              {theme === 'dark' ? (
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <circle cx="12" cy="12" r="4" />
                  <path d="M12 2v2" />
                  <path d="M12 20v2" />
                  <path d="m4.93 4.93 1.41 1.41" />
                  <path d="m17.66 17.66 1.41 1.41" />
                  <path d="M2 12h2" />
                  <path d="M20 12h2" />
                  <path d="m6.34 17.66-1.41 1.41" />
                  <path d="m19.07 4.93-1.41 1.41" />
                </svg>
              ) : (
                <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                  <path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z" />
                </svg>
              )}
            </button>
          </div>
        </div>
      </header>

      <SourceBar
        source={source}
        leagueInput={externalLeagueInput}
        onChangeLeagueInput={setExternalLeagueInput}
        season={externalSeason}
        onChangeSeason={setExternalSeason}
        authValues={sourceAuth}
        onChangeAuth={(key, val) => setSourceAuth((prev) => ({ ...prev, [key]: val }))}
        onSubmit={(e) => {
          e.preventDefault();
          const trimmed = externalLeagueInput.trim();
          if (!trimmed) return;
          setLeagueId(trimmed);
          setRefreshTick((t) => t + 1);
        }}
        loading={loading}
      />

      {wakingMessage && (
        <div className="waking-banner" role="status" aria-live="polite">
          <span className="waking-spinner" aria-hidden="true" />
          <span>{wakingMessage}</span>
        </div>
      )}

      {error && (
        <div className="error-banner error-banner-row" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="btn btn-secondary btn-xs"
            onClick={() => {
              setError('');
              setWakingMessage('');
              handleForceRefresh();
            }}
          >
            Retry
          </button>
        </div>
      )}

      <nav className="nav-grouped" aria-label="Primary Navigation">
        <div className="nav-hub-bar" role="tablist">
          {visibleHubs.map((hub) => {
            const isSelected = currentHubId === hub.id;
            return (
              <button
                key={hub.id}
                type="button"
                role="tab"
                aria-selected={isSelected}
                className={`nav-hub-btn ${isSelected ? 'active' : ''}`}
                onClick={() => handleSelectHub(hub)}
              >
                <HubIcon id={hub.id} />
                <span>{hub.label}</span>
              </button>
            );
          })}
        </div>
        {activeTab !== 'faq' && activeHub && activeHub.tabs.length > 0 && (
          <div className="nav-sub-bar" role="tablist" aria-label={`${activeHub.label} views`}>
            {activeHub.tabs.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={activeTab === tab.id}
                className={`nav-sub-pill ${activeTab === tab.id ? 'active' : ''}`}
                onClick={() => {
                  setLastTabByHub((prev) => ({ ...prev, [activeHub.id]: tab.id }));
                  setActiveTab(tab.id);
                }}
              >
                {tab.label}
              </button>
            ))}
          </div>
        )}
      </nav>

      {kpis && activeTab === 'standings' && (
        <section className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">1st Place</div>
            <div className="kpi-value" title={kpis.leader.team_name}>
              {kpis.leader.team_name}
            </div>
            <div className="kpi-sub">
              {formatRecord(kpis.leader)} · {kpis.leader.fpts.toFixed(2)} PF
            </div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Points Leader</div>
            <div className="kpi-value" title={kpis.topScorer.team_name}>
              {kpis.topScorer.team_name}
            </div>
            <div className="kpi-sub">{kpis.topScorer.fpts.toFixed(2)} pts scored</div>
          </div>
          <button
            type="button"
            className="kpi-card kpi-card-interactive"
            onClick={() => setScheduleModalOpen(true)}
          >
            <div className="kpi-label">Toughest Schedule</div>
            <div className="kpi-value" title={kpis.toughestSchedule.team_name}>
              {kpis.toughestSchedule.team_name}
            </div>
            <div className="kpi-sub">{kpis.toughestSchedule.fpts_against.toFixed(2)} pts against</div>
          </button>
          <button
            type="button"
            className="kpi-card kpi-card-interactive"
            onClick={() => setScheduleModalOpen(true)}
          >
            <div className="kpi-label">Easiest Schedule</div>
            <div className="kpi-value" title={kpis.easiestSchedule.team_name}>
              {kpis.easiestSchedule.team_name}
            </div>
            <div className="kpi-sub">{kpis.easiestSchedule.fpts_against.toFixed(2)} pts against</div>
          </button>
          <div className="kpi-card">
            <div className="kpi-label">Playoffs Start</div>
            <div className="kpi-value">
              {league?.playoff_week_start ? `Week ${league.playoff_week_start}` : '—'}
            </div>
            <div className="kpi-sub">
              {league?.playoff_teams ? `${league.playoff_teams} Playoff Teams` : `${league?.total_rosters || standings.length} Teams`}
              {playoffOdds?.remaining_weeks != null
                ? playoffOdds.remaining_weeks === 0
                  ? ' · Regular Season Final'
                  : ` · ${playoffOdds.remaining_weeks} Wk${playoffOdds.remaining_weeks === 1 ? '' : 's'} Left`
                : ''}
            </div>
          </div>
        </section>
      )}

      <ErrorBoundary resetKey={`${activeTab}-${leagueId}-${source}`} onReset={handleForceRefresh}>
      {!hasActiveLeague && activeTab !== 'faq' ? (
        <div className="card empty-state">
          Enter your {activeSourceCfg.label} League ID above and click{' '}
          <strong>Load {activeSourceCfg.label}</strong> to view Standings, Matchups, Playoff Odds,
          Weekly History, and Luck Analytics.
        </div>
      ) : loading ? (
        <SkeletonCard title={`Loading ${activeSourceCfg.label} league data...`} rows={8} />
      ) : activeTab === 'standings' ? (
        <StandingsView
          standings={standings}
          sortedStandings={sortedStandings}
          league={league}
          leagueId={leagueId}
          activeSourceCfg={activeSourceCfg}
          playoffByRosterId={playoffByRosterId}
          playoffsLoading={playoffsLoading}
          myRosterId={myRosterId}
          maxPoints={maxPoints}
          sortBy={sortBy}
          myMatchup={myMatchup}
          myAdvisorAlerts={myAdvisorAlerts}
          selectedWeek={selectedWeek}
          onSort={handleSort}
          onSelectTeam={(team) => openTeamModal(team)}
          onOpenRecap={() => setRecapModalOpen(true)}
          onOpenPlayers={() => setActiveTab('players')}
          onOpenAdvisor={() => {
            if (myRosterId != null) setAdvisorRosterId(myRosterId);
            setActiveTab('advisor');
          }}
          onOpenTradeCalc={() => setActiveTab('trade-calc')}
          onOpenCommish={() => setCommishOpen(true)}
          onOpenMatchups={() => setActiveTab('matchups')}
          onToast={showToast}
        />
      ) : activeTab === 'matchups' ? (
        <Suspense fallback={<SkeletonCard title="Loading Weekly Matchups..." rows={6} />}>
          <MatchupsView
            selectedWeek={selectedWeek}
            onChangeWeek={setSelectedWeek}
            matchupsLoading={matchupsLoading}
            matchupsData={matchupsData}
            playoffByRosterId={playoffByRosterId}
            myRosterId={myRosterId}
            onOpenTeam={openTeamModal}
            onOpenRecap={() => setRecapModalOpen(true)}
            onSelectPlayer={isSleeper ? (player) => openPlayerModal(player) : null}
            onAskCommish={handleAskCommish}
            onCompareTeams={
              isSleeper
                ? (ridA, ridB) => {
                    setComparePair({ rosterA: ridA, rosterB: ridB });
                    setActiveTab('compare');
                  }
                : null
            }
          />
        </Suspense>
      ) : activeTab === 'playoffs' ? (
        <Suspense fallback={<SkeletonCard title="Loading Playoff Odds & Machine..." rows={6} />}>
          <PlayoffsView
            playoffOdds={playoffOdds}
            loading={playoffsLoading}
            error={playoffsError}
            standings={standings}
            myRosterId={myRosterId}
            apiQuery={sourceQueryString().slice(1)}
            sourceHeaders={isSleeper ? {} : buildSourceHeaders(source, sourceAuth)}
            onSelectTeam={openTeamModal}
          />
        </Suspense>
      ) : activeTab === 'history' ? (
        <Suspense fallback={<SkeletonCard title="Loading Weekly History..." rows={6} />}>
          <WeeklyHistoryView
            leagueId={leagueId}
            weeklyHistory={weeklyHistory}
            loading={weeklyHistoryLoading}
            error={weeklyHistoryError}
            activeWeekObj={activeHistoryWeekObj}
            selectedWeek={selectedHistoryWeek}
            onSelectWeek={setSelectedHistoryWeek}
            onSelectTeam={openTeamModal}
            onOpenChampions={isSleeper ? () => setActiveTab('champions') : null}
          />
        </Suspense>
      ) : activeTab === 'analytics' ? (
        <Suspense fallback={<SkeletonCard title="Loading Analytics & Luck..." rows={6} />}>
          <AnalyticsView
            analyticsData={analyticsData}
            standings={standings}
            loading={analyticsLoading}
            error={analyticsError}
            Avatar={Avatar}
            onSelectTeam={(team) => openTeamModal(team)}
            onOpenTradeCalc={isSleeper ? () => setActiveTab('trade-calc') : null}
          />
        </Suspense>
      ) : activeTab === 'compare' ? (
        <Suspense fallback={<SkeletonCard title="Loading Head-to-Head Comparison..." rows={6} />}>
          <CompareTeamsView
            leagueId={leagueId}
            standings={standings}
            myRosterId={myRosterId}
            initialRosterA={comparePair?.rosterA ?? null}
            initialRosterB={comparePair?.rosterB ?? null}
            onSelectPlayer={(player) => openPlayerModal(player)}
            onSelectTeam={(team) => openTeamModal(team)}
            onOpenTradeCalc={() => setActiveTab('trade-calc')}
            onAskCommish={handleAskCommish}
          />
        </Suspense>
      ) : activeTab === 'draft' ? (
        <Suspense fallback={<SkeletonCard title="Loading Draft & Brackets..." rows={6} />}>
          <DraftBracketsView
            draftData={draftData}
            bracketsData={bracketsData}
            loading={draftBracketsLoading}
            error={draftBracketsError}
            selectedDraftLeagueId={draftTargetLeagueId || draftData?.target_league_id || leagueId}
            onChangeDraftSeason={(val) => setDraftTargetLeagueId(val)}
            Avatar={Avatar}
            onSelectPlayer={(player) => openPlayerModal(player)}
          />
        </Suspense>
      ) : activeTab === 'trades' ? (
        <Suspense fallback={<SkeletonCard title="Loading Trades & Waivers..." rows={6} />}>
          <TradesWaiversView
            tradesData={tradesData}
            waiversData={waiversData}
            buyLowSellHighData={buyLowSellHighData}
            trendingData={trendingData}
            trendingLoading={trendingLoading}
            trendingHours={trendingHours}
            onChangeTrendingHours={setTrendingHours}
            myRosterId={myRosterId}
            loading={tradesWaiversLoading}
            error={tradesWaiversError}
            Avatar={Avatar}
            onSelectPlayer={(player) => openPlayerModal(player)}
          />
        </Suspense>
      ) : activeTab === 'trade-calc' ? (
        <Suspense fallback={<SkeletonCard title="Loading Trade Calculator..." rows={6} />}>
          <TradeCalculatorView
            data={tradeCalcData}
            loading={tradeCalcLoading}
            error={tradeCalcError}
            leagueId={leagueId}
            myRosterId={myRosterId}
            formatOverrides={tradeCalcFormat}
            onChangeFormat={setTradeCalcFormat}
            onSelectPlayer={(player) => openPlayerModal(player)}
            onAskCommish={handleAskCommish}
            onToast={showToast}
          />
        </Suspense>
      ) : activeTab === 'root-boo' ? (
        <Suspense fallback={<SkeletonCard title="Loading Root & Boo Sunday Hub..." rows={6} />}>
          <RootAndBooView
            savedSleeperUser={savedSleeperUser}
            onSaveSleeperUser={(userObj) => {
              setSavedSleeperUser(userObj);
              try {
                window.localStorage.setItem('ff_sleeper_user', JSON.stringify(userObj));
              } catch {
                // ignore storage errors
              }
            }}
            onOpenLeague={(targetLid, userObj) => {
              handleSelectSleeperUserLeague({ league_id: targetLid }, userObj);
            }}
          />
        </Suspense>
      ) : activeTab === 'advisor' ? (
        <Suspense fallback={<SkeletonCard title="Loading Start / Sit Advisor..." rows={6} />}>
          <AdvisorView
            standings={standings}
            selectedRosterId={advisorRosterId}
            onChangeRosterId={(rid) => setAdvisorRosterId(rid)}
            advisorData={advisorData}
            loading={advisorLoading}
            error={advisorError}
            onSelectPlayer={(player) => openPlayerModal(player)}
            onAskCommish={handleAskCommish}
          />
        </Suspense>
      ) : activeTab === 'tiers' ? (
        <Suspense fallback={<SkeletonCard title="Loading Weekly Tiers..." rows={6} />}>
          <TiersView
            tiersData={tiersData}
            loading={tiersLoading}
            error={tiersError}
            scoring={tiersScoring}
            onChangeScoring={setTiersScoring}
            standings={standings}
            highlightRosterId={tiersHighlightRosterId}
            onChangeHighlightRosterId={setTiersHighlightRosterId}
            onSelectPlayer={(player) => openPlayerModal(player)}
          />
        </Suspense>
      ) : activeTab === 'rivalries' ? (
        <Suspense fallback={<SkeletonCard title="Loading H2H Rivalries..." rows={6} />}>
          <RivalriesAwardsView
            data={rivalriesAwardsData}
            loading={rivalriesAwardsLoading}
            error={rivalriesAwardsError}
            Avatar={Avatar}
            source={source}
            onOpenWrapped={() => setActiveTab('wrapped')}
            onSelectSleeperEra={() => {
              setSource('sleeper');
              setLeagueId(DEFAULT_LEAGUE_ID);
            }}
            onSelectEspnArchiveEra={() => {
              setSource('archive');
              setLeagueId('384444');
              setExternalLeagueInput('384444');
              setExternalSeason((prev) => (prev >= 2013 && prev <= 2023 ? prev : 2023));
            }}
          />
        </Suspense>
      ) : activeTab === 'wrapped' ? (
        <Suspense fallback={<SkeletonCard title="Loading Season Wrapped..." rows={6} />}>
          <WrappedView
            data={wrappedData}
            loading={wrappedLoading}
            error={wrappedError}
            tone={wrappedTone}
            scope={wrappedScope}
            onChangeTone={setWrappedTone}
            onChangeScope={setWrappedScope}
            onRegenerateAi={() => {
              refreshWrappedAiRef.current = true;
              setWrappedAiTick((t) => t + 1);
            }}
            onOpenRecap={() => setRecapModalOpen(true)}
            Avatar={Avatar}
          />
        </Suspense>
      ) : activeTab === 'champions' ? (
        <Suspense fallback={<SkeletonCard title="Loading Past Champions..." rows={6} />}>
          <ChampionsView
            league={league}
            leagueId={leagueId}
            seasonsData={seasonsData}
            espnArchiveData={espnArchiveData}
            loading={loading}
            onSelectSeason={(id) => {
              setSource('sleeper');
              setLeagueId(id);
              setActiveTab('standings');
            }}
            onSelectSeasonPlayers={(id) => {
              setSource('sleeper');
              setLeagueId(id);
              setActiveTab('players');
            }}
            onSelectArchiveSeason={(yr) => {
              setSource('archive');
              setLeagueId('384444');
              setExternalLeagueInput('384444');
              setExternalSeason(Number(yr));
              setActiveTab('standings');
            }}
            onSelectArchivePlayers={(yr) => {
              setSource('archive');
              setLeagueId('384444');
              setExternalLeagueInput('384444');
              setExternalSeason(Number(yr));
              setActiveTab('players');
            }}
            onSelectTeam={(team, lgId) => openTeamModal(team, lgId)}
          />
        </Suspense>
      ) : activeTab === 'dynasty' ? (
        <Suspense fallback={<SkeletonCard title="Loading Dynasty Hub..." rows={6} />}>
          <DynastyView
            dynastyLeagueId={dynastyLeagueId}
            onChangeDynastyLeagueId={handleChangeDynastyLeagueId}
            onOpenLeagueLookup={() => setSleeperLookupOpen(true)}
            onOpenInMainDashboard={(id) => {
              handleChangeDynastyLeagueId(id);
              setLeagueId(id);
              setActiveTab('standings');
            }}
            dynastyData={dynastyData}
            loading={dynastyLoading}
            error={dynastyError}
            Avatar={Avatar}
            onSelectPlayer={(player, lgId) => openPlayerModal(player, lgId)}
            onSelectTeam={(team, lgId) => openTeamModal(team, lgId)}
          />
        </Suspense>
      ) : activeTab === 'faq' ? (
        <Suspense fallback={<SkeletonCard title="Loading FAQ..." rows={6} />}>
          <FaqView />
        </Suspense>
      ) : (
        <Suspense fallback={<SkeletonCard title="Loading Top Players..." rows={6} />}>
          <TopPlayersView
            topPlayersData={topPlayersData}
            topPlayersLoading={topPlayersLoading}
            topPlayersError={topPlayersError}
            playerScope={playerScope}
            onChangeScope={setPlayerScope}
            playerWeek={playerWeek}
            onChangeWeek={setPlayerWeek}
            selectedPosition={selectedPosition}
            onChangePosition={setSelectedPosition}
            playerPages={playerPages}
            onChangePage={(pos, pageNum) =>
              setPlayerPages((prev) => ({ ...prev, [pos]: pageNum }))
            }
            isSleeper={isSleeper}
            syncingSeasons={syncingSeasons}
            onSyncPastSeasons={handleSyncPastSeasons}
            league={league}
            leagueId={leagueId}
            onSelectPlayer={(player) => openPlayerModal(player)}
          />
        </Suspense>
      )}
      </ErrorBoundary>

      <Suspense fallback={null}>
        {(scheduleModalOpen || selectedPlayer || selectedTeam) && (
          <DashboardModals
            scheduleModalOpen={scheduleModalOpen}
            onCloseSchedule={() => setScheduleModalOpen(false)}
            scheduleModel={scheduleModel}
            selectedPlayer={selectedPlayer}
            onClosePlayer={() => setSelectedPlayer(null)}
            playerHistory={playerHistory}
            playerHistoryLoading={playerHistoryLoading}
            playerHistoryError={playerHistoryError}
            selectedTeam={selectedTeam}
            onCloseTeam={() => setSelectedTeam(null)}
            teamProfile={teamProfile}
            teamProfileLoading={teamProfileLoading}
            teamProfileError={teamProfileError}
            onSwitchToPlayer={(player) => {
              setSelectedTeam(null);
              setSelectedPlayer(player);
            }}
          />
        )}

        {sleeperLookupOpen && (
          <SleeperLookupModal
            open={sleeperLookupOpen}
            onClose={() => setSleeperLookupOpen(false)}
            initialUsername={savedSleeperUser?.username || ''}
            onSelectLeague={handleSelectSleeperUserLeague}
            onOpenRootAndBoo={(userObj) => {
              if (userObj) {
                setSavedSleeperUser(userObj);
                try {
                  window.localStorage.setItem('ff_sleeper_user', JSON.stringify(userObj));
                } catch {
                  // ignore storage errors
                }
              }
              setSource('sleeper');
              setActiveTab('root-boo');
            }}
          />
        )}

        {recapModalOpen && (
          <TuesdayRecapModal
            open={recapModalOpen}
            onClose={() => setRecapModalOpen(false)}
            apiQuery={sourceQueryString().slice(1)}
            sourceHeaders={isSleeper ? {} : buildSourceHeaders(source, sourceAuth)}
            initialWeek=""
          />
        )}

        {cmdPaletteOpen && (
          <CommandPaletteModal
            open={cmdPaletteOpen}
            onClose={() => setCmdPaletteOpen(false)}
            tabs={flatVisibleTabs}
            standings={standings}
            topPlayersData={topPlayersData}
            isSleeper={isSleeper}
            leagueId={leagueId}
            theme={theme}
            onNavigateTab={(tabId) => setActiveTab(tabId)}
            onSelectTeam={(team) => openTeamModal(team)}
            onSelectPlayer={(player) => openPlayerModal(player)}
            onOpenCommish={() => setCommishOpen(true)}
            onOpenRecap={() => setRecapModalOpen(true)}
            onOpenSleeperLookup={() => setSleeperLookupOpen(true)}
            onToggleTheme={handleToggleTheme}
            onRefresh={handleForceRefresh}
            onCopyLink={handleCopyShareLink}
            onSwitchRedraft={() => {
              setLeagueId(DEFAULT_LEAGUE_ID);
              showToast('Switched to Redraft');
            }}
            onSwitchDynasty={() => {
              setLeagueId(dynastyLeagueId);
              showToast('Switched to Dynasty');
            }}
          />
        )}

        <CommishDrawer
          source={source}
          leagueId={leagueId}
          leagueName={league?.name || ''}
          season={league?.season || externalSeason || ''}
          sourceHeaders={isSleeper ? {} : buildSourceHeaders(source, sourceAuth)}
          standings={standings}
          myRosterId={myRosterId}
          myTeamName={
            standings.find((t) => t.roster_id === myRosterId)?.team_name || ''
          }
          onSelectMyRosterId={handleChangeMyRosterId}
          week={league?.current_week || selectedWeek}
          open={commishOpen}
          onOpenChange={setCommishOpen}
          onToast={showToast}
          pendingPrompt={commishPrompt}
          onConsumedPrompt={() => setCommishPrompt(null)}
        />
      </Suspense>

      <nav className="mobile-bottom-nav" aria-label="Mobile Navigation">
        {visibleHubs.map((hub) => {
          const isSelected = currentHubId === hub.id;
          return (
            <button
              key={hub.id}
              type="button"
              className={`mobile-bottom-btn ${isSelected ? 'active' : ''}`}
              aria-current={isSelected ? 'page' : undefined}
              onClick={() => handleSelectHub(hub)}
            >
              <HubIcon id={hub.id} />
              <span>{hub.shortLabel || hub.label}</span>
            </button>
          );
        })}
      </nav>

      {toast && (
        <div className="toast-banner" role="status" aria-live="polite" key={toast.id}>
          <span className="toast-dot" aria-hidden="true" />
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
}
