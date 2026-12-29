import { useEffect, useMemo, useRef, useState } from 'react';
import {
  DEFAULT_DYNASTY_LEAGUE_ID,
  DEFAULT_LEAGUE_ID,
  REDRAFT_SEASON_LEAGUE_IDS,
  fetchJson,
} from '../utils/dashboardConfig.js';

export function useTabData({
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
}) {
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
  const [syncingSeasons, setSyncingSeasons] = useState(false);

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

  function handleChangeDynastyLeagueId(newId) {
    setDynastyLeagueId(newId);
    try {
      window.localStorage.setItem('dynastyLeagueId', newId);
    } catch {
      // ignore storage errors
    }
  }

  function clearSourceScopedData() {
    setWeeklyHistoryError('');
    setAnalyticsError('');
    setWeeklyHistory(null);
    setAnalyticsData(null);
  }

  // Clear all league/source-scoped tab payloads when switching source, league, or season
  useEffect(() => {
    setWeeklyHistory(null);
    setWeeklyHistoryError('');
    setTopPlayersData(null);
    setTopPlayersError('');
    setAnalyticsData(null);
    setAnalyticsError('');
    setDraftData(null);
    setBracketsData(null);
    setDraftBracketsError('');
    setTradesData(null);
    setWaiversData(null);
    setBuyLowSellHighData(null);
    setTrendingData(null);
    setTradesWaiversError('');
    setAdvisorData(null);
    setAdvisorError('');
    setTiersData(null);
    setTiersError('');
    setTradeCalcData(null);
    setTradeCalcError('');
    setTradeCalcFormat(null);
    setRivalriesAwardsData(null);
    setRivalriesAwardsError('');
    setWrappedData(null);
    setWrappedError('');
  }, [source, externalSeason, leagueId]);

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
      return undefined;
    }
    const controller = new AbortController();
    fetchApi(
      `/api/seasons?league_id=${encodeURIComponent(targetSeasonsLeagueId)}`,
      'Failed to load seasons',
      controller.signal
    )
      .then((json) => setSeasonsData(json))
      .catch((err) => {
        if (err.name !== 'AbortError') setSeasonsData(null);
      });
    return () => controller.abort();
  }, [isSleeper, source, hasActiveLeague, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'analytics' || !hasActiveLeague) return undefined;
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
    if (activeTab !== 'draft' || !isSleeper || !hasActiveLeague) return undefined;
    const controller = new AbortController();
    async function loadDraftAndBrackets() {
      setDraftBracketsLoading(true);
      setDraftBracketsError('');
      try {
        const draftParams = new URLSearchParams({ league_id: leagueId });
        if (draftTargetLeagueId) draftParams.set('target_league_id', draftTargetLeagueId);
        const bracketLeagueId =
          draftTargetLeagueId && draftTargetLeagueId !== 'all' ? draftTargetLeagueId : leagueId;
        const [draftJson, bracketsJson] = await Promise.all([
          fetchApi(`/api/draft-report?${draftParams.toString()}`, 'Failed to load draft report', controller.signal),
          fetchApi(`/api/brackets?league_id=${encodeURIComponent(bracketLeagueId)}`, 'Failed to load playoff brackets', controller.signal),
        ]);
        setDraftData(draftJson);
        setBracketsData({
          ...bracketsJson,
          _leagueId: bracketLeagueId,
          _refreshTick: refreshTick,
        });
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
  }, [activeTab, isSleeper, hasActiveLeague, leagueId, draftTargetLeagueId, refreshTick]);

  // Load live playoff bracket for the Matchups Spotlight during postseason / playoff weeks
  const playoffWeekStart = Number(league?.playoff_week_start || 15);
  const isPostseasonView = Boolean(
    league?.status === 'post_season' || selectedWeek >= playoffWeekStart
  );
  useEffect(() => {
    if (activeTab !== 'matchups' || !isSleeper || !hasActiveLeague || !isPostseasonView) {
      return undefined;
    }
    if (
      bracketsData &&
      bracketsData._leagueId === leagueId &&
      bracketsData._refreshTick === refreshTick
    ) {
      return undefined;
    }
    const controller = new AbortController();
    fetchApi(
      `/api/brackets?league_id=${encodeURIComponent(leagueId)}`,
      'Failed to load playoff brackets',
      controller.signal
    )
      .then((json) => {
        if (!controller.signal.aborted) {
          setBracketsData({
            ...json,
            _leagueId: leagueId,
            _refreshTick: refreshTick,
          });
        }
      })
      .catch(() => {
        // Non-fatal: weekly matchups still render cleanly without the spotlight
      });
    return () => controller.abort();
  }, [activeTab, isSleeper, hasActiveLeague, isPostseasonView, leagueId, refreshTick]);

  useEffect(() => {
    if (standings.length && (!advisorRosterId || !standings.some((t) => t.roster_id === advisorRosterId))) {
      setAdvisorRosterId(standings[0].roster_id);
    }
  }, [standings, advisorRosterId]);

  useEffect(() => {
    if (activeTab !== 'trades' || !isSleeper || !hasActiveLeague) return undefined;
    const controller = new AbortController();
    async function loadTradesAndWaivers() {
      setTradesWaiversLoading(true);
      setTradesWaiversError('');
      try {
        const query = `?league_id=${encodeURIComponent(leagueId)}`;
        const [tradesJson, waiversJson, blshJson] = await Promise.all([
          fetchApi(`/api/trades${query}`, 'Failed to load trades', controller.signal),
          fetchApi(`/api/waivers${query}`, 'Failed to load waiver gems', controller.signal),
          fetchApi(`/api/nflverse/buy-low-sell-high${query}`, 'Failed to load buy-low/sell-high', controller.signal).catch(() => null),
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
  }, [activeTab, isSleeper, hasActiveLeague, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'trades' || !isSleeper || !hasActiveLeague) return undefined;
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
        // Non-fatal
      } finally {
        if (!controller.signal.aborted) setTrendingLoading(false);
      }
    }
    loadTrending();
    return () => controller.abort();
  }, [activeTab, isSleeper, leagueId, hasActiveLeague, trendingHours, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'advisor' || !isSleeper || !hasActiveLeague || !advisorRosterId) return undefined;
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
  }, [activeTab, isSleeper, hasActiveLeague, advisorRosterId, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'tiers') return undefined;
    const controller = new AbortController();
    async function loadTiers() {
      setTiersLoading(true);
      setTiersError('');
      try {
        const params = new URLSearchParams();
        if (isSleeper && leagueId) params.set('league_id', leagueId);
        if (tiersScoring) params.set('scoring', tiersScoring);
        const qs = params.toString() ? `?${params.toString()}` : '';
        const json = await fetchApi(`/api/tiers${qs}`, 'Failed to load Boris Chen weekly tiers', controller.signal);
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
    if (activeTab !== 'trade-calc' || !isSleeper || !hasActiveLeague) return undefined;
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
    if (activeTab !== 'rivalries' || !hasActiveLeague) return undefined;
    const controller = new AbortController();
    async function loadRivalriesAwards() {
      setRivalriesAwardsLoading(true);
      setRivalriesAwardsError('');
      try {
        const json = await fetchApi(
          `/api/rivalries-awards${sourceQueryString()}`,
          'Failed to load H2H rivalries',
          controller.signal
        );
        setRivalriesAwardsData(json);
      } catch (err) {
        if (err.name !== 'AbortError') {
          setRivalriesAwardsError(err.message || 'Unable to load H2H rivalries');
        }
      } finally {
        if (!controller.signal.aborted) setRivalriesAwardsLoading(false);
      }
    }
    loadRivalriesAwards();
    return () => controller.abort();
  }, [activeTab, source, externalSeason, leagueId, hasActiveLeague, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'wrapped' || !hasActiveLeague) return undefined;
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

  useEffect(() => {
    if (activeTab !== 'dynasty' || !dynastyLeagueId) return undefined;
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
    if (activeTab !== 'history' || !hasActiveLeague) return undefined;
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
    if (activeTab !== 'players' || !hasActiveLeague) return undefined;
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

  // Silently fetch advisor alerts for pinned team on Standings
  useEffect(() => {
    if (activeTab !== 'standings' || !isSleeper || !hasActiveLeague || myRosterId == null) return undefined;
    if (
      advisorData &&
      advisorData.roster_id === myRosterId &&
      advisorData._leagueId === leagueId &&
      advisorData._refreshTick === refreshTick
    ) {
      return undefined;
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

  return {
    weeklyHistory,
    weeklyHistoryLoading,
    weeklyHistoryError,
    selectedHistoryWeek,
    setSelectedHistoryWeek,
    activeHistoryWeekObj,
    topPlayersData,
    topPlayersLoading,
    topPlayersError,
    playerScope,
    setPlayerScope,
    playerWeek,
    setPlayerWeek,
    selectedPosition,
    setSelectedPosition,
    playerPages,
    setPlayerPages,
    syncingSeasons,
    handleSyncPastSeasons,
    analyticsData,
    analyticsLoading,
    analyticsError,
    draftData,
    bracketsData,
    draftBracketsLoading,
    draftBracketsError,
    draftTargetLeagueId,
    setDraftTargetLeagueId,
    seasonsData,
    espnArchiveData,
    tradesData,
    waiversData,
    buyLowSellHighData,
    trendingData,
    trendingLoading,
    trendingHours,
    setTrendingHours,
    tradesWaiversLoading,
    tradesWaiversError,
    advisorRosterId,
    setAdvisorRosterId,
    advisorData,
    advisorLoading,
    advisorError,
    myAdvisorAlerts,
    tiersData,
    tiersLoading,
    tiersError,
    tiersScoring,
    setTiersScoring,
    tiersHighlightRosterId,
    setTiersHighlightRosterId,
    tradeCalcData,
    tradeCalcLoading,
    tradeCalcError,
    tradeCalcFormat,
    setTradeCalcFormat,
    rivalriesAwardsData,
    rivalriesAwardsLoading,
    rivalriesAwardsError,
    wrappedData,
    wrappedLoading,
    wrappedError,
    wrappedTone,
    setWrappedTone,
    wrappedScope,
    setWrappedScope,
    onRegenerateWrappedAi: () => {
      refreshWrappedAiRef.current = true;
      setWrappedAiTick((t) => t + 1);
    },
    dynastyLeagueId,
    handleChangeDynastyLeagueId,
    dynastyData,
    dynastyLoading,
    dynastyError,
    clearSourceScopedData,
  };
}
