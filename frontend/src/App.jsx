import React, { useEffect, useMemo, useRef, useState } from 'react';
import AdvisorView from './components/AdvisorView.jsx';
import AnalyticsView from './components/AnalyticsView.jsx';
import ChampionsView from './components/ChampionsView.jsx';
import DashboardModals from './components/DashboardModals.jsx';
import DraftBracketsView from './components/DraftBracketsView.jsx';
import DynastyView from './components/DynastyView.jsx';
import FaqView from './components/FaqView.jsx';
import PlayoffsView from './components/PlayoffsView.jsx';
import RivalriesAwardsView from './components/RivalriesAwardsView.jsx';
import { Avatar, InfoTip, SkeletonCard, formatRecord, winPct } from './components/SharedUI.jsx';
import SourceBar, {
  FANTASY_SOURCES,
  SOURCE_MAP,
  buildSourceHeaders,
} from './components/SourceBar.jsx';
import TiersView from './components/TiersView.jsx';
import TradesWaiversView from './components/TradesWaiversView.jsx';
import WeeklyHistoryView from './components/WeeklyHistoryView.jsx';
import WrappedView from './components/WrappedView.jsx';
import { downloadCsv } from './utils/csv.js';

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
  'draft',
  'trades',
  'advisor',
  'tiers',
  'rivalries',
  'wrapped',
  'champions',
  'dynasty',
  'faq',
]);

function normalCdf(z) {
  const sign = z < 0 ? -1 : 1;
  const x = Math.abs(z) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * x);
  const poly =
    ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) *
    t;
  const erf = 1 - poly * Math.exp(-x * x);
  return 0.5 * (1 + sign * erf);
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

async function fetchJson(url, fallbackError, signal, headers) {
  const opts = {};
  if (signal) opts.signal = signal;
  if (headers && Object.keys(headers).length) opts.headers = headers;
  const res = await fetch(url, Object.keys(opts).length ? opts : undefined);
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
  const forceRefreshRef = useRef(false);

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
    return fetchJson(finalUrl, fallbackError, signal, headers);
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
    setModalLeagueId(explicitLeagueId);
    setSelectedPlayer(player);
  }

  function openTeamModal(team, explicitLeagueId = null) {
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
        setAdvisorData(json);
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
  }, [source, externalSeason, leagueId]);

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
    if (activeTab !== 'matchups' || !hasActiveLeague) return;
    const controller = new AbortController();

    async function loadMatchups() {
      setMatchupsLoading(true);
      setError('');
      try {
        const json = await fetchApi(
          `/api/matchups/${selectedWeek}${sourceQueryString()}`,
          'Failed to load matchups',
          controller.signal
        );
        setMatchupsData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setError(err.message || 'Unable to load matchups');
        }
      } finally {
        if (!controller.signal.aborted) setMatchupsLoading(false);
      }
    }

    loadMatchups();
    return () => controller.abort();
  }, [activeTab, selectedWeek, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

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

        <div className="controls">
          <button
            type="button"
            className={isHomeView ? 'btn btn-secondary' : 'btn'}
            onClick={goHome}
            title="Back to Home (Sleeper Redraft Standings)"
          >
            Home
          </button>
          <select
            value={source}
            onChange={(e) => handleChangeSource(e.target.value)}
            aria-label="Select Fantasy Source"
          >
            {FANTASY_SOURCES.map((s) => (
              <option key={s.id} value={s.id}>
                Source: {s.label}
              </option>
            ))}
          </select>
          {isSleeper && (
            <div className="scope-toggle" role="group" aria-label="Quick League Switcher">
              <button
                type="button"
                className={`tab ${leagueId === DEFAULT_LEAGUE_ID ? 'active' : ''}`}
                onClick={() => setLeagueId(DEFAULT_LEAGUE_ID)}
              >
                Redraft
              </button>
              <button
                type="button"
                className={`tab ${leagueId === dynastyLeagueId ? 'active' : ''}`}
                onClick={() => setLeagueId(dynastyLeagueId)}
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
            className="btn btn-secondary"
            type="button"
            onClick={() => {
              forceRefreshRef.current = true;
              setRefreshTick((t) => t + 1);
            }}
            disabled={loading || matchupsLoading || !hasActiveLeague}
          >
            Refresh
          </button>
          <button
            className="btn btn-secondary theme-toggle"
            type="button"
            onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
            aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
          >
            {theme === 'dark' ? 'Light Mode' : 'Dark Mode'}
          </button>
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

      {error && <div className="error-banner">{error}</div>}

      <nav className="tabs">
        {[
          { id: 'standings', label: 'Standings & Scoring' },
          { id: 'matchups', label: 'Weekly Matchups' },
          { id: 'playoffs', label: 'Playoff Odds' },
          { id: 'history', label: 'History' },
          { id: 'players', label: 'Top Players' },
          { id: 'analytics', label: 'Analytics & Luck' },
          { id: 'draft', label: 'Draft & Brackets' },
          { id: 'trades', label: 'Trades & Waivers' },
          { id: 'advisor', label: 'Start / Sit' },
          { id: 'tiers', label: 'Weekly Tiers' },
          { id: 'rivalries', label: 'Rivalries & Awards' },
          { id: 'wrapped', label: 'Season Wrapped' },
          { id: 'champions', label: 'Past Champions' },
          { id: 'dynasty', label: 'Dynasty Hub' },
          { id: 'faq', label: 'FAQ' },
        ]
          .filter((tab) => activeSourceCfg.supportedTabs.has(tab.id))
          .map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`tab ${activeTab === tab.id ? 'active' : ''}`}
              onClick={() => setActiveTab(tab.id)}
            >
              {tab.label}
            </button>
          ))}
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

      {!hasActiveLeague && activeTab !== 'faq' ? (
        <div className="card empty-state">
          Enter your {activeSourceCfg.label} League ID above and click{' '}
          <strong>Load {activeSourceCfg.label}</strong> to view Standings, Matchups, Playoff Odds,
          Weekly History, and Luck Analytics.
        </div>
      ) : loading ? (
        <SkeletonCard title={`Loading ${activeSourceCfg.label} league data...`} rows={8} />
      ) : activeTab === 'standings' ? (
        <div className="dashboard-grid">
          <section className="card">
            <div className="card-header">
              <h2>League Standings</h2>
              {standings.length > 0 && (
                <div className="controls">
                  {activeSourceCfg.supportedTabs.has('players') && (
                    <button
                      type="button"
                      className="btn btn-secondary modal-close"
                      onClick={() => setActiveTab('players')}
                    >
                      Player Totals by Position &rarr;
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    onClick={() =>
                      downloadCsv(
                        `standings-${league?.season || 'league'}-${leagueId}.csv`,
                        ['Rank', 'Team', 'Manager', 'Wins', 'Losses', 'Ties', 'PF', 'PA', 'Playoff %'],
                        sortedStandings.map((t) => [
                          t.rank,
                          t.team_name,
                          t.display_name,
                          t.wins,
                          t.losses,
                          t.ties,
                          t.fpts.toFixed(2),
                          t.fpts_against.toFixed(2),
                          playoffByRosterId[t.roster_id]?.playoff_pct ?? '',
                        ])
                      )
                    }
                  >
                    Export CSV
                  </button>
                </div>
              )}
            </div>
            {standings.length === 0 ? (
              <div className="empty-state">No rosters found for this league.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th><button type="button" onClick={() => handleSort('rank')}>#</button></th>
                      <th>Team</th>
                      <th className="num"><button type="button" onClick={() => handleSort('wins')}>Record</button></th>
                      <th className="num">
                        Win %
                        <InfoTip
                          label="About Win %"
                          text="Actual winning percentage: (Wins + 0.5 × Ties) ÷ Games Played."
                        />
                      </th>
                      <th className="num"><button type="button" onClick={() => handleSort('fpts')}>PF</button></th>
                      <th className="num"><button type="button" onClick={() => handleSort('fpts_against')}>PA</button></th>
                      <th className="num"><button type="button" onClick={() => handleSort('diff')}>Diff</button></th>
                      <th className="num">
                        <button type="button" onClick={() => handleSort('playoff_pct')}>Playoff %</button>
                        <InfoTip
                          label="About Playoff %"
                          text="Share of 2,000 Monte Carlo simulations of the remaining regular season where this team finishes in a playoff spot."
                        />
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {sortedStandings.map((team) => {
                      const diff = team.fpts - team.fpts_against;
                      const odds = playoffByRosterId[team.roster_id];
                      const pct = odds?.playoff_pct;
                      const oddsClass =
                        pct == null
                          ? ''
                          : pct >= 75
                          ? 'odds-high'
                          : pct >= 25
                          ? 'odds-mid'
                          : 'odds-low';
                      return (
                        <tr key={team.roster_id}>
                          <td>
                            <span className={`rank-pill ${team.rank === 1 ? 'rank-1' : ''}`}>
                              {team.rank}
                            </span>
                          </td>
                          <td>
                            <div className="team-cell">
                              <Avatar src={team.avatar_url} name={team.team_name} />
                              <div>
                                <button
                                  type="button"
                                  className="player-link-btn"
                                  onClick={() => setSelectedTeam(team)}
                                >
                                  {team.team_name}
                                </button>
                                <div className="manager-name">{team.display_name}</div>
                              </div>
                            </div>
                          </td>
                          <td className="num">{formatRecord(team)}</td>
                          <td className="num">{winPct(team)}</td>
                          <td className="num">{team.fpts.toFixed(2)}</td>
                          <td className="num">{team.fpts_against.toFixed(2)}</td>
                          <td className={`num ${diff >= 0 ? 'positive' : 'negative'}`}>
                            {diff >= 0 ? `+${diff.toFixed(2)}` : diff.toFixed(2)}
                          </td>
                          <td className="num">
                            {playoffsLoading && pct == null ? (
                              <span className="manager-name">...</span>
                            ) : pct == null ? (
                              <span className="manager-name">—</span>
                            ) : (
                              <span className={`odds-pill ${oddsClass}`}>{pct.toFixed(1)}%</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className="card">
            <div className="card-header">
              <h2>Points For vs. Against</h2>
              <div className="chart-legend">
                <span><i className="legend-dot" style={{ background: 'var(--accent)' }} />PF</span>
                <span><i className="legend-dot" style={{ background: 'var(--secondary)' }} />PA</span>
              </div>
            </div>
            <div className="bar-list">
              {standings.map((team) => (
                <div key={team.roster_id}>
                  <div className="bar-row-header">
                    <span>{team.team_name}</span>
                    <span>{team.fpts.toFixed(1)} / {team.fpts_against.toFixed(1)}</span>
                  </div>
                  <div className="bar-track">
                    <div
                      className="bar-fill-pf"
                      style={{ width: `${(team.fpts / maxPoints) * 100}%` }}
                    />
                  </div>
                  <div className="bar-track">
                    <div
                      className="bar-fill-pa"
                      style={{ width: `${(team.fpts_against / maxPoints) * 100}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </section>
        </div>
      ) : activeTab === 'matchups' ? (
        <section className="card">
          <div className="card-header">
            <h2>Week {selectedWeek} Matchups</h2>
            <select
              value={selectedWeek}
              onChange={(e) => setSelectedWeek(Number(e.target.value))}
              aria-label="Select Week"
            >
              {Array.from({ length: 18 }, (_, idx) => idx + 1).map((week) => (
                <option key={week} value={week}>
                  Week {week}
                </option>
              ))}
            </select>
          </div>

          {matchupsLoading ? (
            <SkeletonCard title={`Loading Week ${selectedWeek} matchups...`} rows={6} />
          ) : !matchupsData?.matchups?.length ? (
            <div className="empty-state">No matchups scheduled for Week {selectedWeek}.</div>
          ) : (
            <div className="matchups-grid">
              {matchupsData.matchups.map((matchup) => {
                const topScore = matchup.teams[0]?.points ?? 0;
                const secondScore = matchup.teams[1]?.points ?? 0;
                const hasActualScores = matchup.teams.some((t) => (t.points ?? 0) > 0);
                const hasWinner = hasActualScores && matchup.teams.length > 1 && topScore > secondScore;

                let winProbA = null;
                let winProbB = null;
                if (
                  !hasActualScores &&
                  matchup.teams.length === 2 &&
                  matchup.teams[0]?.projected_points != null &&
                  matchup.teams[1]?.projected_points != null
                ) {
                  const tA = matchup.teams[0];
                  const tB = matchup.teams[1];
                  const sdA = playoffByRosterId[tA.roster_id]?.weekly_stdev || 22;
                  const sdB = playoffByRosterId[tB.roster_id]?.weekly_stdev || 22;
                  const sigma = Math.hypot(sdA, sdB) || 31.1;
                  const z = (tA.projected_points - tB.projected_points) / sigma;
                  winProbA = Math.max(5, Math.min(95, Math.round(normalCdf(z) * 100)));
                  winProbB = 100 - winProbA;
                }

                return (
                  <div className="matchup-card" key={matchup.matchup_id}>
                    <div className="matchup-header">
                      <span>Matchup #{matchup.matchup_id}</span>
                      {hasWinner ? (
                        <span>
                          Margin: {(topScore - secondScore).toFixed(2)} pts
                          {matchup.projected_total != null
                            ? ` · Proj O/U: ${matchup.projected_total.toFixed(1)}`
                            : ''}
                        </span>
                      ) : matchup.projected_total != null ? (
                        <span>
                          Proj Total: {matchup.projected_total.toFixed(1)} pts
                          {matchup.projected_margin != null
                            ? ` · Spread: ${matchup.projected_margin.toFixed(1)}`
                            : ''}
                        </span>
                      ) : null}
                    </div>
                    {matchup.teams.map((team, idx) => (
                      <div
                        className={`matchup-team ${hasWinner && idx === 0 ? 'winner' : ''}`}
                        key={team.roster_id}
                      >
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <button
                              type="button"
                              className="player-link-btn"
                              onClick={() => openTeamModal(team)}
                            >
                              {team.team_name}
                            </button>
                            <div className="manager-name">
                              {team.display_name}
                              {team.wins != null ? ` (${team.wins}-${team.losses})` : ''}
                            </div>
                          </div>
                        </div>
                        <div className="matchup-score-col">
                          {hasActualScores ? (
                            <>
                              <div className="matchup-score">{team.points.toFixed(2)}</div>
                              {team.projected_points != null && (
                                <div className="matchup-proj-sub">
                                  Proj {team.projected_points.toFixed(1)}
                                </div>
                              )}
                            </>
                          ) : team.projected_points != null ? (
                            <>
                              <div className="matchup-score matchup-score-proj">
                                {team.projected_points.toFixed(2)}
                              </div>
                              <div className="matchup-proj-sub">Proj Total</div>
                            </>
                          ) : (
                            <div className="matchup-score">{team.points.toFixed(2)}</div>
                          )}
                        </div>
                      </div>
                    ))}
                    {winProbA != null && winProbB != null && (
                      <div className="matchup-prob-wrap" title="Pre-game win probability from projected totals and team scoring volatility">
                        <div className="matchup-prob-labels">
                          <span className={winProbA >= winProbB ? 'positive' : 'manager-name'}>
                            {matchup.teams[0].team_name}: <strong>{winProbA}%</strong>
                          </span>
                          <span className={winProbB > winProbA ? 'positive' : 'manager-name'}>
                            <strong>{winProbB}%</strong> · {matchup.teams[1].team_name}
                          </span>
                        </div>
                        <div className="matchup-prob-track">
                          <div
                            className="matchup-prob-fill-a"
                            style={{ width: `${winProbA}%` }}
                          />
                          <div
                            className="matchup-prob-fill-b"
                            style={{ width: `${winProbB}%` }}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      ) : activeTab === 'playoffs' ? (
        <PlayoffsView
          playoffOdds={playoffOdds}
          loading={playoffsLoading}
          error={playoffsError}
          standings={standings}
          onSelectTeam={openTeamModal}
        />
      ) : activeTab === 'history' ? (
        <WeeklyHistoryView
          leagueId={leagueId}
          weeklyHistory={weeklyHistory}
          loading={weeklyHistoryLoading}
          error={weeklyHistoryError}
          activeWeekObj={activeHistoryWeekObj}
          selectedWeek={selectedHistoryWeek}
          onSelectWeek={setSelectedHistoryWeek}
          onSelectTeam={openTeamModal}
          seasonsData={isSleeper ? seasonsData : null}
        />
      ) : activeTab === 'analytics' ? (
        <AnalyticsView
          analyticsData={analyticsData}
          standings={standings}
          loading={analyticsLoading}
          error={analyticsError}
          Avatar={Avatar}
          onSelectTeam={(team) => setSelectedTeam(team)}
        />
      ) : activeTab === 'draft' ? (
        <DraftBracketsView
          draftData={draftData}
          bracketsData={bracketsData}
          loading={draftBracketsLoading}
          error={draftBracketsError}
          selectedDraftLeagueId={draftTargetLeagueId || draftData?.target_league_id || leagueId}
          onChangeDraftSeason={(val) => setDraftTargetLeagueId(val)}
          Avatar={Avatar}
          onSelectPlayer={(player) => setSelectedPlayer(player)}
        />
      ) : activeTab === 'trades' ? (
        <TradesWaiversView
          tradesData={tradesData}
          waiversData={waiversData}
          buyLowSellHighData={buyLowSellHighData}
          loading={tradesWaiversLoading}
          error={tradesWaiversError}
          Avatar={Avatar}
          onSelectPlayer={(player) => setSelectedPlayer(player)}
        />
      ) : activeTab === 'advisor' ? (
        <AdvisorView
          standings={standings}
          selectedRosterId={advisorRosterId}
          onChangeRosterId={(rid) => setAdvisorRosterId(rid)}
          advisorData={advisorData}
          loading={advisorLoading}
          error={advisorError}
          onSelectPlayer={(player) => setSelectedPlayer(player)}
        />
      ) : activeTab === 'tiers' ? (
        <TiersView
          tiersData={tiersData}
          loading={tiersLoading}
          error={tiersError}
          scoring={tiersScoring}
          onChangeScoring={setTiersScoring}
          standings={standings}
          highlightRosterId={tiersHighlightRosterId}
          onChangeHighlightRosterId={setTiersHighlightRosterId}
          onSelectPlayer={(player) => setSelectedPlayer(player)}
        />
      ) : activeTab === 'rivalries' ? (
        <RivalriesAwardsView
          data={rivalriesAwardsData}
          loading={rivalriesAwardsLoading}
          error={rivalriesAwardsError}
          Avatar={Avatar}
          source={source}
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
      ) : activeTab === 'wrapped' ? (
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
          Avatar={Avatar}
        />
      ) : activeTab === 'champions' ? (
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
      ) : activeTab === 'dynasty' ? (
        <DynastyView
          dynastyLeagueId={dynastyLeagueId}
          onChangeDynastyLeagueId={handleChangeDynastyLeagueId}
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
      ) : activeTab === 'faq' ? (
        <FaqView />
      ) : (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Highest Scoring Players by Position</h2>
              <div className="manager-name">
                {topPlayersData
                  ? playerScope === 'season'
                    ? `League scoring leaders across ${topPlayersData.weeks_evaluated} scored week(s)${
                        topPlayersData.synced_seasons?.length > 1
                          ? ` · ${topPlayersData.synced_seasons.length} seasons stored`
                          : ''
                      }`
                    : `Week ${topPlayersData.week ?? playerWeek} positional leaders`
                  : 'Calculated from your league scoring rules'}
              </div>
            </div>
            <div className="controls">
              {topPlayersData?.positions?.length > 0 && (
                <button
                  type="button"
                  className="btn btn-secondary modal-close"
                  onClick={() => {
                    const groups = topPlayersData.positions.filter(
                      (group) => selectedPosition === 'ALL' || group.position === selectedPosition
                    );
                    const scopeTag =
                      playerScope === 'season'
                        ? 'season'
                        : `week-${topPlayersData.week ?? playerWeek}`;
                    const headers =
                      playerScope === 'season'
                        ? [
                            'Position',
                            'Rank',
                            'Player',
                            'NFL Team',
                            'Fantasy Team',
                            'Games',
                            'Avg PPG',
                            'Proj PPG',
                            'Total Points',
                            'YoY %',
                          ]
                        : [
                            'Position',
                            'Rank',
                            'Player',
                            'NFL Team',
                            'Fantasy Team',
                            'Role',
                            'Proj PPG',
                            'Week Points',
                          ];
                    const rows = groups.flatMap((group) =>
                      group.players.map((p) =>
                        playerScope === 'season'
                          ? [
                              group.position,
                              p.rank,
                              p.name,
                              p.nfl_team || '',
                              p.fantasy_team || '',
                              p.games ?? '',
                              p.avg_points != null ? p.avg_points.toFixed(2) : '',
                              p.projected_ppg != null ? p.projected_ppg.toFixed(2) : '',
                              p.total_points.toFixed(2),
                              p.yoy_delta_pct != null ? `${p.yoy_delta_pct.toFixed(1)}%` : '',
                            ]
                          : [
                              group.position,
                              p.rank,
                              p.name,
                              p.nfl_team || '',
                              p.fantasy_team || '',
                              p.starter_weeks > 0 ? 'Starter' : 'Bench',
                              p.projected_ppg != null ? p.projected_ppg.toFixed(2) : '',
                              p.total_points.toFixed(2),
                            ]
                      )
                    );
                    downloadCsv(
                      `top-players-${league?.season || leagueId}-${scopeTag}-${selectedPosition.toLowerCase()}.csv`,
                      headers,
                      rows
                    );
                  }}
                >
                  Export CSV
                </button>
              )}
              {isSleeper && (
                <>
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    onClick={handleSyncPastSeasons}
                    disabled={syncingSeasons || topPlayersLoading}
                  >
                    {syncingSeasons ? 'Syncing...' : 'Sync Past Seasons'}
                  </button>
                  <div className="scope-toggle">
                    <button
                      type="button"
                      className={`tab ${playerScope === 'season' ? 'active' : ''}`}
                      onClick={() => setPlayerScope('season')}
                    >
                      Season
                    </button>
                    <button
                      type="button"
                      className={`tab ${playerScope === 'week' ? 'active' : ''}`}
                      onClick={() => setPlayerScope('week')}
                    >
                      Single Week
                    </button>
                  </div>
                  {playerScope === 'week' && (
                    <select
                      value={playerWeek}
                      onChange={(e) => setPlayerWeek(Number(e.target.value))}
                      aria-label="Select Player Stats Week"
                    >
                      {Array.from({ length: 18 }, (_, idx) => idx + 1).map((wk) => (
                        <option key={wk} value={wk}>
                          Week {wk}
                        </option>
                      ))}
                    </select>
                  )}
                </>
              )}
            </div>
          </div>

          {topPlayersData?.positions?.length > 0 && (
            <div className="position-filters">
              <button
                type="button"
                className={`badge filter-pill ${selectedPosition === 'ALL' ? 'active' : ''}`}
                onClick={() => setSelectedPosition('ALL')}
              >
                All Positions
              </button>
              {topPlayersData.positions.map((group) => (
                <button
                  type="button"
                  key={group.position}
                  className={`badge filter-pill ${selectedPosition === group.position ? 'active' : ''}`}
                  onClick={() => setSelectedPosition(group.position)}
                >
                  {group.position}
                </button>
              ))}
            </div>
          )}

          {topPlayersError ? (
            <div className="error-banner">{topPlayersError}</div>
          ) : topPlayersLoading && !topPlayersData ? (
            <div className="empty-state">Loading positional player leaders...</div>
          ) : !topPlayersData?.positions?.length ? (
            <div className="empty-state">No player scoring data found for this selection.</div>
          ) : (
            <div className="positions-grid">
              {topPlayersData.positions
                .filter((group) => selectedPosition === 'ALL' || group.position === selectedPosition)
                .map((group) => {
                  const pageSize = 10;
                  const totalPlayers = group.players.length;
                  const totalPages = Math.max(1, Math.ceil(totalPlayers / pageSize));
                  const currentPage = Math.min(playerPages[group.position] || 1, totalPages);
                  const startIdx = (currentPage - 1) * pageSize;
                  const visiblePlayers = group.players.slice(startIdx, startIdx + pageSize);
                  const rangeLabel = `${startIdx + 1}–${startIdx + visiblePlayers.length} of ${totalPlayers}`;

                  return (
                    <div className="position-card" key={group.position}>
                      <div className="position-card-header">
                        <span className="badge badge-accent">{group.position}</span>
                        <span className="manager-name">{rangeLabel}</span>
                      </div>
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>#</th>
                              <th>Player</th>
                              <th className="num">{playerScope === 'season' ? 'Avg' : 'Role'}</th>
                              <th className="num">
                                Proj
                                <InfoTip
                                  label="About Projected PPG"
                                  text="Weighted rolling projection: 20% prior season + 30% current season + 50% last 4 active games (40%/60% if no prior season)."
                                />
                              </th>
                              <th className="num">Pts</th>
                            </tr>
                          </thead>
                          <tbody>
                            {visiblePlayers.map((player) => (
                              <tr key={player.player_id}>
                                <td>
                                  <span className={`rank-pill ${player.rank === 1 ? 'rank-1' : ''}`}>
                                    {player.rank}
                                  </span>
                                </td>
                                <td>
                                  <div className="team-name">
                                    {isSleeper ? (
                                      <button
                                        type="button"
                                        className="player-link-btn"
                                        onClick={() => setSelectedPlayer(player)}
                                      >
                                        {player.name}
                                      </button>
                                    ) : (
                                      <span>{player.name}</span>
                                    )}
                                    {player.nfl_team ? (
                                      <span className="nfl-team-tag"> · {player.nfl_team}</span>
                                    ) : null}
                                  </div>
                                  <div className="manager-name">
                                    {player.fantasy_team}
                                    {playerScope === 'season' && player.games > 0
                                      ? ` · ${player.games} gm`
                                      : ''}
                                    {player.yoy_delta_pct != null && (
                                      <span className={player.yoy_delta_pct >= 0 ? ' positive' : ' negative'}>
                                        {' '}
                                        · {player.yoy_delta_pct >= 0 ? '▲' : '▼'}
                                        {Math.abs(player.yoy_delta_pct).toFixed(0)}% YoY
                                      </span>
                                    )}
                                  </div>
                                </td>
                                <td className="num">
                                  {playerScope === 'season'
                                    ? player.avg_points.toFixed(1)
                                    : player.starter_weeks > 0
                                    ? 'Starter'
                                    : 'Bench'}
                                </td>
                                <td className="num">
                                  {player.projected_ppg != null ? player.projected_ppg.toFixed(1) : '—'}
                                </td>
                                <td className="num player-pts">{player.total_points.toFixed(2)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>

                      {totalPages > 1 && (
                        <div className="pagination-bar">
                          <button
                            type="button"
                            className="page-btn"
                            disabled={currentPage <= 1}
                            onClick={() =>
                              setPlayerPages((prev) => ({
                                ...prev,
                                [group.position]: currentPage - 1,
                              }))
                            }
                          >
                            Prev
                          </button>
                          <div className="page-numbers">
                            {Array.from({ length: totalPages }, (_, idx) => idx + 1).map((pageNum) => (
                              <button
                                type="button"
                                key={pageNum}
                                className={`page-btn ${pageNum === currentPage ? 'active' : ''}`}
                                onClick={() =>
                                  setPlayerPages((prev) => ({
                                    ...prev,
                                    [group.position]: pageNum,
                                  }))
                                }
                              >
                                {pageNum}
                              </button>
                            ))}
                          </div>
                          <button
                            type="button"
                            className="page-btn"
                            disabled={currentPage >= totalPages}
                            onClick={() =>
                              setPlayerPages((prev) => ({
                                ...prev,
                                [group.position]: currentPage + 1,
                              }))
                            }
                          >
                            Next
                          </button>
                        </div>
                      )}
                    </div>
                  );
                })}
            </div>
          )}
        </section>
      )}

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
    </div>
  );
}
