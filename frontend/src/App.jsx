import React, { Suspense, lazy, useEffect, useMemo, useRef, useState } from 'react';
import { Avatar, SkeletonCard } from './components/SharedUI.jsx';
import StandingsView from './components/StandingsView.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import AppHeader, { MobileBottomNav, PrimaryNav } from './components/AppHeader.jsx';
import StandingsKpiStrip from './components/StandingsKpiStrip.jsx';
import SourceBar, { SOURCE_MAP, buildSourceHeaders } from './components/SourceBar.jsx';
import {
  DEFAULT_DYNASTY_LEAGUE_ID,
  DEFAULT_LEAGUE_ID,
  NAV_HUBS,
  REDRAFT_ID_TO_SEASON,
  fetchJson,
  findHubForTab,
  readUrlState,
} from './utils/dashboardConfig.js';
import { useModalData } from './hooks/useModalData.js';
import { useTabData } from './hooks/useTabData.js';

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
  const [playoffOdds, setPlayoffOdds] = useState(null);
  const [playoffsLoading, setPlayoffsLoading] = useState(true);
  const [playoffsError, setPlayoffsError] = useState('');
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
  const [wakingMessage, setWakingMessage] = useState('');
  const [toast, setToast] = useState(null);

  const toastTimerRef = useRef(null);
  const forceRefreshRef = useRef(false);
  const commishPromptSeqRef = useRef(0);
  const retrySeqRef = useRef(0);
  const retryingRequestsRef = useRef(new Set());

  const isSleeper = source === 'sleeper';
  const activeSourceCfg = SOURCE_MAP[source] || SOURCE_MAP.sleeper;
  const hasActiveLeague = Boolean(leagueId && leagueId.trim());

  function showToast(message) {
    if (!message) return;
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
    setToast({ id: Date.now(), message });
    toastTimerRef.current = window.setTimeout(() => {
      setToast(null);
      toastTimerRef.current = null;
    }, 2600);
  }

  function handleAskCommish(promptText, weekOverride = null) {
    setCommishOpen(true);
    if (promptText) {
      setCommishPrompt({
        id: ++commishPromptSeqRef.current,
        text: promptText,
        week: weekOverride ?? undefined,
      });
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

  const modal = useModalData({ leagueId, isSleeper, refreshTick, fetchApi, showToast });
  const tabs = useTabData({
    activeTab,
    source,
    isSleeper,
    league,
    leagueId,
    externalSeason,
    selectedWeek,
    hasActiveLeague,
    refreshTick,
    setRefreshTick,
    standings,
    myRosterId,
    sourceQueryString,
    fetchApi,
    showToast,
  });

  useEffect(() => () => {
    if (toastTimerRef.current) window.clearTimeout(toastTimerRef.current);
  }, []);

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

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem('sleeper-dashboard-theme', theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    setCommishPrompt(null);
    setComparePair(null);
  }, [source, externalSeason, leagueId]);

  // Sync URL query params
  useEffect(() => {
    try {
      const params = new URLSearchParams();
      if (source === 'archive') {
        params.set('era', 'espn');
        if (externalSeason !== 2023) params.set('season', String(externalSeason));
      } else if (!isSleeper) {
        params.set('source', source);
        if (leagueId) params.set('league', leagueId);
        params.set('season', String(externalSeason));
      } else if (leagueId === DEFAULT_DYNASTY_LEAGUE_ID) {
        params.set('league', 'dynasty');
      } else if (REDRAFT_ID_TO_SEASON[leagueId]) {
        params.set('season', REDRAFT_ID_TO_SEASON[leagueId]);
      } else if (leagueId && leagueId !== DEFAULT_LEAGUE_ID) {
        params.set('league', leagueId);
      }
      if (activeTab && activeTab !== 'standings') params.set('tab', activeTab);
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

  // Restore or auto-pin "My Team"
  useEffect(() => {
    if (!standings.length || !leagueId) {
      setMyRosterId(null);
      return;
    }
    const validIds = new Set(standings.map((t) => t.roster_id));
    let resolved = null;
    try {
      const saved = window.localStorage.getItem(`ff_my_team_${leagueId}`);
      if (saved && validIds.has(Number(saved))) resolved = Number(saved);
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
      tabs.setAdvisorRosterId(resolved);
      tabs.setTiersHighlightRosterId(resolved);
    }
  }, [standings, leagueId, savedSleeperUser]);

  // Core overview (league + standings)
  useEffect(() => {
    if (!hasActiveLeague) {
      setLoading(false);
      return undefined;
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
        if (err.name !== 'AbortError') setError(err.message || 'Unable to connect to backend');
      } finally {
        if (!controller.signal.aborted) setLoading(false);
      }
    }
    loadOverview();
    return () => controller.abort();
  }, [source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  // Playoff odds
  useEffect(() => {
    if (!hasActiveLeague) {
      setPlayoffsLoading(false);
      return undefined;
    }
    const controller = new AbortController();
    async function loadPlayoffs() {
      setPlayoffsLoading(true);
      setPlayoffsError('');
      try {
        const json = await fetchApi(`/api/playoffs${sourceQueryString()}`, 'Failed to load playoff odds', controller.signal);
        setPlayoffOdds(json);
      } catch (err) {
        if (err.name !== 'AbortError') setPlayoffsError(err.message || 'Unable to calculate playoff odds');
      } finally {
        if (!controller.signal.aborted) setPlayoffsLoading(false);
      }
    }
    loadPlayoffs();
    return () => controller.abort();
  }, [source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  // Weekly matchups (also prefetched on Standings when a team is pinned)
  useEffect(() => {
    if (!hasActiveLeague) return undefined;
    const needForStandingsBanner = activeTab === 'standings' && myRosterId != null;
    if (activeTab !== 'matchups' && !needForStandingsBanner) return undefined;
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
        if (!controller.signal.aborted && activeTab === 'matchups') setMatchupsLoading(false);
      }
    }
    loadMatchups();
    return () => controller.abort();
  }, [activeTab, myRosterId, selectedWeek, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    forceRefreshRef.current = false;
  }, [refreshTick]);

  function handleChangeSource(nextSource) {
    if (nextSource === source) return;
    setSource(nextSource);
    setError('');
    setPlayoffsError('');
    setLeague(null);
    setStandings([]);
    setMatchupsData(null);
    setPlayoffOdds(null);
    tabs.clearSourceScopedData();
    if (nextSource === 'sleeper') {
      setLeagueId(DEFAULT_LEAGUE_ID);
    } else if (nextSource === 'archive') {
      setLeagueId('384444');
      setExternalLeagueInput('384444');
      setExternalSeason((prev) => (prev >= 2013 && prev <= 2023 ? prev : 2023));
      const supported = SOURCE_MAP.archive?.supportedTabs;
      if (supported && !supported.has(activeTab)) setActiveTab('standings');
    } else {
      setLeagueId('');
      setExternalLeagueInput('');
      setLoading(false);
      setPlayoffsLoading(false);
      const supported = SOURCE_MAP[nextSource]?.supportedTabs;
      if (supported && !supported.has(activeTab)) setActiveTab('standings');
    }
  }

  function handleChangeMyRosterId(nextRid) {
    const val = nextRid ? Number(nextRid) : null;
    setMyRosterId(val);
    if (val != null) {
      tabs.setAdvisorRosterId(val);
      tabs.setTiersHighlightRosterId(val);
      const picked = standings.find((t) => t.roster_id === val);
      if (picked) showToast(`Pinned ${picked.team_name} as My Team`);
    } else {
      tabs.setTiersHighlightRosterId(null);
      showToast('Unpinned My Team');
    }
    try {
      if (val != null) window.localStorage.setItem(`ff_my_team_${leagueId}`, String(val));
      else window.localStorage.removeItem(`ff_my_team_${leagueId}`);
    } catch {
      // ignore storage errors
    }
  }

  function persistSleeperUser(userObj) {
    if (!userObj) return;
    setSavedSleeperUser(userObj);
    try {
      window.localStorage.setItem('ff_sleeper_user', JSON.stringify(userObj));
    } catch {
      // ignore storage errors
    }
  }

  function handleSelectSleeperUserLeague(lg, userObj) {
    persistSleeperUser(userObj);
    setSource('sleeper');
    setLeagueId(String(lg.league_id));
    if (lg.league_type === 'dynasty') {
      tabs.handleChangeDynastyLeagueId(String(lg.league_id));
    }
    setActiveTab('standings');
  }

  function goHome() {
    setSource('sleeper');
    setLeagueId(DEFAULT_LEAGUE_ID);
    setActiveTab('standings');
  }

  function handleSort(key) {
    setSortBy((prev) => ({
      key,
      dir: prev.key === key && prev.dir === 'desc' ? 'asc' : key === 'rank' ? 'asc' : 'desc',
    }));
  }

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

  const playoffByRosterId = useMemo(() => {
    const map = {};
    for (const item of playoffOdds?.teams || []) map[item.roster_id] = item;
    return map;
  }, [playoffOdds]);

  const sortedStandings = useMemo(() => {
    const copy = [...standings];
    const dir = sortBy.dir === 'asc' ? 1 : -1;
    copy.sort((a, b) => {
      if (sortBy.key === 'diff') return ((a.fpts - a.fpts_against) - (b.fpts - b.fpts_against)) * dir;
      if (sortBy.key === 'playoff_pct') {
        const pctA = playoffByRosterId[a.roster_id]?.playoff_pct ?? -1;
        const pctB = playoffByRosterId[b.roster_id]?.playoff_pct ?? -1;
        return (pctA - pctB) * dir;
      }
      return ((a[sortBy.key] ?? 0) - (b[sortBy.key] ?? 0)) * dir;
    });
    return copy;
  }, [standings, sortBy, playoffByRosterId]);

  const maxPoints = useMemo(
    () => standings.reduce((max, t) => Math.max(max, t.fpts || 0, t.fpts_against || 0), 1),
    [standings]
  );

  const kpis = useMemo(() => {
    if (!standings.length) return null;
    const leader = standings[0];
    const topScorer = [...standings].sort((a, b) => b.fpts - a.fpts)[0];
    const byPA = [...standings].sort((a, b) => a.fpts_against - b.fpts_against);
    return {
      leader,
      topScorer,
      easiestSchedule: byPA[0],
      toughestSchedule: byPA[byPA.length - 1],
    };
  }, [standings]);

  const scheduleModel = useMemo(() => {
    if (!standings.length) return { teams: [], avgPA: 0 };
    const totalPA = standings.reduce((sum, t) => sum + (t.fpts_against || 0), 0);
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

  const isHomeView =
    source === 'sleeper' && leagueId === DEFAULT_LEAGUE_ID && activeTab === 'standings';
  const currentHubId = activeTab === 'faq' ? null : findHubForTab(activeTab);
  const activeHub = visibleHubs.find((h) => h.id === currentHubId) || visibleHubs[0];
  const sourceHeaders = isSleeper ? {} : buildSourceHeaders(source, sourceAuth);

  return (
    <div className="app-shell">
      <AppHeader
        league={league}
        activeSourceCfg={activeSourceCfg}
        source={source}
        isSleeper={isSleeper}
        leagueId={leagueId}
        dynastyLeagueId={tabs.dynastyLeagueId}
        seasonsData={tabs.seasonsData}
        standings={standings}
        myRosterId={myRosterId}
        isHomeView={isHomeView}
        loading={loading}
        matchupsLoading={matchupsLoading}
        hasActiveLeague={hasActiveLeague}
        activeTab={activeTab}
        theme={theme}
        onGoHome={goHome}
        onChangeMyRosterId={handleChangeMyRosterId}
        onSelectLeagueId={setLeagueId}
        onChangeSource={handleChangeSource}
        onOpenCmdPalette={() => setCmdPaletteOpen(true)}
        onOpenSleeperLookup={() => setSleeperLookupOpen(true)}
        onCopyShareLink={handleCopyShareLink}
        onForceRefresh={handleForceRefresh}
        onToggleFaq={() => setActiveTab((prev) => (prev === 'faq' ? 'standings' : 'faq'))}
        onToggleTheme={handleToggleTheme}
        onToast={showToast}
      />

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

      <PrimaryNav
        visibleHubs={visibleHubs}
        currentHubId={currentHubId}
        activeHub={activeHub}
        activeTab={activeTab}
        onSelectHub={handleSelectHub}
        onSelectTab={(hubId, tabId) => {
          setLastTabByHub((prev) => ({ ...prev, [hubId]: tabId }));
          setActiveTab(tabId);
        }}
      />

      {activeTab === 'standings' && (
        <StandingsKpiStrip
          kpis={kpis}
          league={league}
          standingsCount={standings.length}
          playoffOdds={playoffOdds}
          onOpenScheduleModal={() => modal.setScheduleModalOpen(true)}
        />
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
            myAdvisorAlerts={tabs.myAdvisorAlerts}
            selectedWeek={selectedWeek}
            onSort={handleSort}
            onSelectTeam={(team) => modal.openTeamModal(team)}
            onOpenRecap={() => setRecapModalOpen(true)}
            onOpenPlayers={() => setActiveTab('players')}
            onOpenAdvisor={() => {
              if (myRosterId != null) tabs.setAdvisorRosterId(myRosterId);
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
              league={league}
              bracketsData={
                isSleeper && tabs.bracketsData?._leagueId === leagueId
                  ? tabs.bracketsData
                  : null
              }
              onOpenTeam={modal.openTeamModal}
              onOpenRecap={() => setRecapModalOpen(true)}
              onSelectPlayer={isSleeper ? (player) => modal.openPlayerModal(player) : null}
              onAskCommish={handleAskCommish}
              onCompareTeams={
                isSleeper
                  ? (ridA, ridB) => {
                      setComparePair({ rosterA: ridA, rosterB: ridB });
                      setActiveTab('compare');
                    }
                  : null
              }
              onOpenFullBrackets={isSleeper ? () => setActiveTab('draft') : null}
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
              sourceHeaders={sourceHeaders}
              onSelectTeam={modal.openTeamModal}
            />
          </Suspense>
        ) : activeTab === 'history' ? (
          <Suspense fallback={<SkeletonCard title="Loading Weekly History..." rows={6} />}>
            <WeeklyHistoryView
              leagueId={leagueId}
              weeklyHistory={tabs.weeklyHistory}
              loading={tabs.weeklyHistoryLoading}
              error={tabs.weeklyHistoryError}
              activeWeekObj={tabs.activeHistoryWeekObj}
              selectedWeek={tabs.selectedHistoryWeek}
              onSelectWeek={tabs.setSelectedHistoryWeek}
              onSelectTeam={modal.openTeamModal}
              onOpenChampions={isSleeper ? () => setActiveTab('champions') : null}
            />
          </Suspense>
        ) : activeTab === 'analytics' ? (
          <Suspense fallback={<SkeletonCard title="Loading Analytics & Luck..." rows={6} />}>
            <AnalyticsView
              analyticsData={tabs.analyticsData}
              standings={standings}
              loading={tabs.analyticsLoading}
              error={tabs.analyticsError}
              Avatar={Avatar}
              onSelectTeam={(team) => modal.openTeamModal(team)}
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
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
              onSelectTeam={(team) => modal.openTeamModal(team)}
              onOpenTradeCalc={() => setActiveTab('trade-calc')}
              onAskCommish={handleAskCommish}
            />
          </Suspense>
        ) : activeTab === 'draft' ? (
          <Suspense fallback={<SkeletonCard title="Loading Draft & Brackets..." rows={6} />}>
            <DraftBracketsView
              draftData={tabs.draftData}
              bracketsData={tabs.bracketsData}
              loading={tabs.draftBracketsLoading}
              error={tabs.draftBracketsError}
              selectedDraftLeagueId={tabs.draftTargetLeagueId || tabs.draftData?.target_league_id || leagueId}
              onChangeDraftSeason={(val) => tabs.setDraftTargetLeagueId(val)}
              Avatar={Avatar}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
            />
          </Suspense>
        ) : activeTab === 'trades' ? (
          <Suspense fallback={<SkeletonCard title="Loading Trades & Waivers..." rows={6} />}>
            <TradesWaiversView
              tradesData={tabs.tradesData}
              waiversData={tabs.waiversData}
              buyLowSellHighData={tabs.buyLowSellHighData}
              trendingData={tabs.trendingData}
              trendingLoading={tabs.trendingLoading}
              trendingHours={tabs.trendingHours}
              onChangeTrendingHours={tabs.setTrendingHours}
              myRosterId={myRosterId}
              loading={tabs.tradesWaiversLoading}
              error={tabs.tradesWaiversError}
              Avatar={Avatar}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
            />
          </Suspense>
        ) : activeTab === 'trade-calc' ? (
          <Suspense fallback={<SkeletonCard title="Loading Trade Calculator..." rows={6} />}>
            <TradeCalculatorView
              data={tabs.tradeCalcData}
              loading={tabs.tradeCalcLoading}
              error={tabs.tradeCalcError}
              leagueId={leagueId}
              myRosterId={myRosterId}
              formatOverrides={tabs.tradeCalcFormat}
              onChangeFormat={tabs.setTradeCalcFormat}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
              onAskCommish={handleAskCommish}
              onToast={showToast}
            />
          </Suspense>
        ) : activeTab === 'root-boo' ? (
          <Suspense fallback={<SkeletonCard title="Loading Root & Boo Sunday Hub..." rows={6} />}>
            <RootAndBooView
              savedSleeperUser={savedSleeperUser}
              onSaveSleeperUser={persistSleeperUser}
              onOpenLeague={(targetLid, userObj) =>
                handleSelectSleeperUserLeague({ league_id: targetLid }, userObj)
              }
            />
          </Suspense>
        ) : activeTab === 'advisor' ? (
          <Suspense fallback={<SkeletonCard title="Loading Start / Sit Advisor..." rows={6} />}>
            <AdvisorView
              standings={standings}
              selectedRosterId={tabs.advisorRosterId}
              onChangeRosterId={(rid) => tabs.setAdvisorRosterId(rid)}
              advisorData={tabs.advisorData}
              loading={tabs.advisorLoading}
              error={tabs.advisorError}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
              onAskCommish={handleAskCommish}
            />
          </Suspense>
        ) : activeTab === 'tiers' ? (
          <Suspense fallback={<SkeletonCard title="Loading Weekly Tiers..." rows={6} />}>
            <TiersView
              tiersData={tabs.tiersData}
              loading={tabs.tiersLoading}
              error={tabs.tiersError}
              scoring={tabs.tiersScoring}
              onChangeScoring={tabs.setTiersScoring}
              standings={standings}
              highlightRosterId={tabs.tiersHighlightRosterId}
              onChangeHighlightRosterId={tabs.setTiersHighlightRosterId}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
            />
          </Suspense>
        ) : activeTab === 'rivalries' ? (
          <Suspense fallback={<SkeletonCard title="Loading H2H Rivalries..." rows={6} />}>
            <RivalriesAwardsView
              data={tabs.rivalriesAwardsData}
              loading={tabs.rivalriesAwardsLoading}
              error={tabs.rivalriesAwardsError}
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
              data={tabs.wrappedData}
              loading={tabs.wrappedLoading}
              error={tabs.wrappedError}
              tone={tabs.wrappedTone}
              scope={tabs.wrappedScope}
              onChangeTone={tabs.setWrappedTone}
              onChangeScope={tabs.setWrappedScope}
              onRegenerateAi={tabs.onRegenerateWrappedAi}
              onOpenRecap={() => setRecapModalOpen(true)}
              Avatar={Avatar}
            />
          </Suspense>
        ) : activeTab === 'champions' ? (
          <Suspense fallback={<SkeletonCard title="Loading Past Champions..." rows={6} />}>
            <ChampionsView
              league={league}
              leagueId={leagueId}
              seasonsData={tabs.seasonsData}
              espnArchiveData={tabs.espnArchiveData}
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
              onSelectTeam={(team, lgId) => modal.openTeamModal(team, lgId)}
            />
          </Suspense>
        ) : activeTab === 'dynasty' ? (
          <Suspense fallback={<SkeletonCard title="Loading Dynasty Hub..." rows={6} />}>
            <DynastyView
              dynastyLeagueId={tabs.dynastyLeagueId}
              onChangeDynastyLeagueId={tabs.handleChangeDynastyLeagueId}
              onOpenLeagueLookup={() => setSleeperLookupOpen(true)}
              onOpenInMainDashboard={(id) => {
                tabs.handleChangeDynastyLeagueId(id);
                setLeagueId(id);
                setActiveTab('standings');
              }}
              dynastyData={tabs.dynastyData}
              loading={tabs.dynastyLoading}
              error={tabs.dynastyError}
              Avatar={Avatar}
              onSelectPlayer={(player, lgId) => modal.openPlayerModal(player, lgId)}
              onSelectTeam={(team, lgId) => modal.openTeamModal(team, lgId)}
            />
          </Suspense>
        ) : activeTab === 'faq' ? (
          <Suspense fallback={<SkeletonCard title="Loading FAQ..." rows={6} />}>
            <FaqView />
          </Suspense>
        ) : (
          <Suspense fallback={<SkeletonCard title="Loading Top Players..." rows={6} />}>
            <TopPlayersView
              topPlayersData={tabs.topPlayersData}
              topPlayersLoading={tabs.topPlayersLoading}
              topPlayersError={tabs.topPlayersError}
              playerScope={tabs.playerScope}
              onChangeScope={tabs.setPlayerScope}
              playerWeek={tabs.playerWeek}
              onChangeWeek={tabs.setPlayerWeek}
              selectedPosition={tabs.selectedPosition}
              onChangePosition={tabs.setSelectedPosition}
              playerPages={tabs.playerPages}
              onChangePage={(pos, pageNum) =>
                tabs.setPlayerPages((prev) => ({ ...prev, [pos]: pageNum }))
              }
              isSleeper={isSleeper}
              syncingSeasons={tabs.syncingSeasons}
              onSyncPastSeasons={tabs.handleSyncPastSeasons}
              league={league}
              leagueId={leagueId}
              onSelectPlayer={(player) => modal.openPlayerModal(player)}
            />
          </Suspense>
        )}
      </ErrorBoundary>

      <Suspense fallback={null}>
        {(modal.scheduleModalOpen || modal.selectedPlayer || modal.selectedTeam) && (
          <DashboardModals
            scheduleModalOpen={modal.scheduleModalOpen}
            onCloseSchedule={() => modal.setScheduleModalOpen(false)}
            scheduleModel={scheduleModel}
            selectedPlayer={modal.selectedPlayer}
            onClosePlayer={() => modal.setSelectedPlayer(null)}
            playerHistory={modal.playerHistory}
            playerHistoryLoading={modal.playerHistoryLoading}
            playerHistoryError={modal.playerHistoryError}
            selectedTeam={modal.selectedTeam}
            onCloseTeam={() => modal.setSelectedTeam(null)}
            teamProfile={modal.teamProfile}
            teamProfileLoading={modal.teamProfileLoading}
            teamProfileError={modal.teamProfileError}
            onSwitchToPlayer={(player) => {
              modal.setSelectedTeam(null);
              modal.setSelectedPlayer(player);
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
              persistSleeperUser(userObj);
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
            sourceHeaders={sourceHeaders}
            initialWeek=""
          />
        )}

        {cmdPaletteOpen && (
          <CommandPaletteModal
            open={cmdPaletteOpen}
            onClose={() => setCmdPaletteOpen(false)}
            tabs={flatVisibleTabs}
            standings={standings}
            topPlayersData={tabs.topPlayersData}
            isSleeper={isSleeper}
            leagueId={leagueId}
            theme={theme}
            onNavigateTab={(tabId) => setActiveTab(tabId)}
            onSelectTeam={(team) => modal.openTeamModal(team)}
            onSelectPlayer={(player) => modal.openPlayerModal(player)}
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
              setLeagueId(tabs.dynastyLeagueId);
              showToast('Switched to Dynasty');
            }}
          />
        )}

        <CommishDrawer
          source={source}
          leagueId={leagueId}
          leagueName={league?.name || ''}
          season={league?.season || externalSeason || ''}
          sourceHeaders={sourceHeaders}
          standings={standings}
          myRosterId={myRosterId}
          myTeamName={standings.find((t) => t.roster_id === myRosterId)?.team_name || ''}
          onSelectMyRosterId={handleChangeMyRosterId}
          week={league?.current_week || selectedWeek}
          open={commishOpen}
          onOpenChange={setCommishOpen}
          onToast={showToast}
          pendingPrompt={commishPrompt}
          onConsumedPrompt={() => setCommishPrompt(null)}
        />
      </Suspense>

      <MobileBottomNav
        visibleHubs={visibleHubs}
        currentHubId={currentHubId}
        onSelectHub={handleSelectHub}
      />

      {toast && (
        <div className="toast-banner" role="status" aria-live="polite" key={toast.id}>
          <span className="toast-dot" aria-hidden="true" />
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
}
