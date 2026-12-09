import React, { useEffect, useMemo, useRef, useState } from 'react';
import AdvisorView from './components/AdvisorView.jsx';
import AnalyticsView from './components/AnalyticsView.jsx';
import DraftBracketsView from './components/DraftBracketsView.jsx';
import DynastyView from './components/DynastyView.jsx';
import FaqView from './components/FaqView.jsx';
import PlayoffTrendChart from './components/PlayoffTrendChart.jsx';
import RivalriesAwardsView from './components/RivalriesAwardsView.jsx';
import TradesWaiversView from './components/TradesWaiversView.jsx';
import { downloadCsv } from './utils/csv.js';

const DEFAULT_LEAGUE_ID = '1389533742569127936';
const DEFAULT_DYNASTY_LEAGUE_ID = '1332078771972345856';

function Avatar({ src, name, size = 'md' }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
  }, [src]);

  const initials = (name || '?')
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('');

  const sizeClass = size === 'lg' ? 'avatar avatar-lg' : 'avatar';

  if (!src || failed) {
    return <span className={`${sizeClass} avatar-fallback`}>{initials || '?'}</span>;
  }

  return <img className={sizeClass} src={src} alt={name} onError={() => setFailed(true)} />;
}

function formatRecord(team) {
  return team.ties > 0
    ? `${team.wins}-${team.losses}-${team.ties}`
    : `${team.wins}-${team.losses}`;
}

function winPct(team) {
  const games = team.wins + team.losses + team.ties;
  if (games === 0) return '0.0%';
  return `${(((team.wins + team.ties * 0.5) / games) * 100).toFixed(1)}%`;
}

async function fetchJson(url, fallbackError) {
  const res = await fetch(url);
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
  const [leagueId, setLeagueId] = useState(DEFAULT_LEAGUE_ID);
  const [leagueInput, setLeagueInput] = useState(DEFAULT_LEAGUE_ID);
  const [league, setLeague] = useState(null);
  const [standings, setStandings] = useState([]);
  const [matchupsData, setMatchupsData] = useState(null);
  const [selectedWeek, setSelectedWeek] = useState(1);
  const [activeTab, setActiveTab] = useState('standings');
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
  const [syncingSeasons, setSyncingSeasons] = useState(false);
  const [tradesData, setTradesData] = useState(null);
  const [waiversData, setWaiversData] = useState(null);
  const [tradesWaiversLoading, setTradesWaiversLoading] = useState(false);
  const [tradesWaiversError, setTradesWaiversError] = useState('');
  const [advisorRosterId, setAdvisorRosterId] = useState(null);
  const [advisorData, setAdvisorData] = useState(null);
  const [advisorLoading, setAdvisorLoading] = useState(false);
  const [advisorError, setAdvisorError] = useState('');
  const [rivalriesAwardsData, setRivalriesAwardsData] = useState(null);
  const [rivalriesAwardsLoading, setRivalriesAwardsLoading] = useState(false);
  const [rivalriesAwardsError, setRivalriesAwardsError] = useState('');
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

  function fetchApi(url, fallbackError) {
    const finalUrl = forceRefreshRef.current
      ? `${url}${url.includes('?') ? '&' : '?'}refresh=1`
      : url;
    return fetchJson(finalUrl, fallbackError);
  }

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
    let ignore = false;

    async function loadTeamProfile() {
      setTeamProfileLoading(true);
      setTeamProfileError('');
      setTeamProfile(null);
      try {
        const targetLeague = modalLeagueId || leagueId;
        const json = await fetchJson(
          `/api/teams/${selectedTeam.roster_id}?league_id=${encodeURIComponent(targetLeague)}`,
          'Failed to load team profile'
        );
        if (!ignore) setTeamProfile(json);
      } catch (err) {
        if (!ignore) setTeamProfileError(err.message || 'Unable to load team profile');
      } finally {
        if (!ignore) setTeamProfileLoading(false);
      }
    }

    loadTeamProfile();
    return () => {
      ignore = true;
    };
  }, [selectedTeam, leagueId, modalLeagueId]);

  useEffect(() => {
    let ignore = false;
    fetchJson(`/api/seasons?league_id=${encodeURIComponent(leagueId)}`, 'Failed to load seasons')
      .then((json) => {
        if (!ignore) setSeasonsData(json);
      })
      .catch(() => {
        if (!ignore) setSeasonsData(null);
      });
    return () => {
      ignore = true;
    };
  }, [leagueId]);

  useEffect(() => {
    if (activeTab !== 'analytics') return;
    let ignore = false;

    async function loadAnalytics() {
      setAnalyticsLoading(true);
      setAnalyticsError('');
      try {
        const json = await fetchApi(
          `/api/analytics?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load manager analytics'
        );
        if (!ignore) setAnalyticsData(json);
      } catch (err) {
        if (!ignore) setAnalyticsError(err.message || 'Unable to load manager analytics');
      } finally {
        if (!ignore) setAnalyticsLoading(false);
      }
    }

    loadAnalytics();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, refreshTick]);

  useEffect(() => {
    setDraftTargetLeagueId('');
  }, [leagueId]);

  useEffect(() => {
    if (activeTab !== 'draft') return;
    let ignore = false;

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
          fetchApi(`/api/draft-report?${draftParams.toString()}`, 'Failed to load draft report'),
          fetchApi(
            `/api/brackets?league_id=${encodeURIComponent(bracketLeagueId)}`,
            'Failed to load playoff brackets'
          ),
        ]);
        if (!ignore) {
          setDraftData(draftJson);
          setBracketsData(bracketsJson);
        }
      } catch (err) {
        if (!ignore) setDraftBracketsError(err.message || 'Unable to load draft and brackets');
      } finally {
        if (!ignore) setDraftBracketsLoading(false);
      }
    }

    loadDraftAndBrackets();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, draftTargetLeagueId, refreshTick]);

  useEffect(() => {
    if (standings.length && (!advisorRosterId || !standings.some((t) => t.roster_id === advisorRosterId))) {
      setAdvisorRosterId(standings[0].roster_id);
    }
  }, [standings, advisorRosterId]);

  useEffect(() => {
    if (activeTab !== 'trades') return;
    let ignore = false;

    async function loadTradesAndWaivers() {
      setTradesWaiversLoading(true);
      setTradesWaiversError('');
      try {
        const query = `?league_id=${encodeURIComponent(leagueId)}`;
        const [tradesJson, waiversJson] = await Promise.all([
          fetchApi(`/api/trades${query}`, 'Failed to load trades'),
          fetchApi(`/api/waivers${query}`, 'Failed to load waiver gems'),
        ]);
        if (!ignore) {
          setTradesData(tradesJson);
          setWaiversData(waiversJson);
        }
      } catch (err) {
        if (!ignore) setTradesWaiversError(err.message || 'Unable to load trades and waivers');
      } finally {
        if (!ignore) setTradesWaiversLoading(false);
      }
    }

    loadTradesAndWaivers();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'advisor' || !advisorRosterId) return;
    let ignore = false;

    async function loadAdvisor() {
      setAdvisorLoading(true);
      setAdvisorError('');
      try {
        const json = await fetchApi(
          `/api/advisor/${advisorRosterId}?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load lineup advisor'
        );
        if (!ignore) setAdvisorData(json);
      } catch (err) {
        if (!ignore) setAdvisorError(err.message || 'Unable to load lineup advisor');
      } finally {
        if (!ignore) setAdvisorLoading(false);
      }
    }

    loadAdvisor();
    return () => {
      ignore = true;
    };
  }, [activeTab, advisorRosterId, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'rivalries') return;
    let ignore = false;

    async function loadRivalriesAwards() {
      setRivalriesAwardsLoading(true);
      setRivalriesAwardsError('');
      try {
        const json = await fetchApi(
          `/api/rivalries-awards?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load rivalries and awards'
        );
        if (!ignore) setRivalriesAwardsData(json);
      } catch (err) {
        if (!ignore) setRivalriesAwardsError(err.message || 'Unable to load rivalries and awards');
      } finally {
        if (!ignore) setRivalriesAwardsLoading(false);
      }
    }

    loadRivalriesAwards();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'dynasty' || !dynastyLeagueId) return;
    let ignore = false;

    async function loadDynasty() {
      setDynastyLoading(true);
      setDynastyError('');
      try {
        const json = await fetchApi(
          `/api/dynasty?league_id=${encodeURIComponent(dynastyLeagueId)}`,
          'Failed to load dynasty league'
        );
        if (!ignore) setDynastyData(json);
      } catch (err) {
        if (!ignore) setDynastyError(err.message || 'Unable to load dynasty league');
      } finally {
        if (!ignore) setDynastyLoading(false);
      }
    }

    loadDynasty();
    return () => {
      ignore = true;
    };
  }, [activeTab, dynastyLeagueId, refreshTick]);

  useEffect(() => {
    if (!selectedPlayer) return;
    let ignore = false;

    async function loadPlayerHistory() {
      setPlayerHistoryLoading(true);
      setPlayerHistoryError('');
      setPlayerHistory(null);
      try {
        const targetLeague = modalLeagueId || leagueId;
        const json = await fetchJson(
          `/api/players/${encodeURIComponent(selectedPlayer.player_id)}/history?league_id=${encodeURIComponent(targetLeague)}`,
          'Failed to load player history'
        );
        if (!ignore) setPlayerHistory(json);
      } catch (err) {
        if (!ignore) setPlayerHistoryError(err.message || 'Unable to load player history');
      } finally {
        if (!ignore) setPlayerHistoryLoading(false);
      }
    }

    loadPlayerHistory();
    return () => {
      ignore = true;
    };
  }, [selectedPlayer, leagueId, modalLeagueId]);

  useEffect(() => {
    let ignore = false;

    async function loadOverview() {
      setLoading(true);
      setError('');
      try {
        const query = `?league_id=${encodeURIComponent(leagueId)}`;
        const [leagueJson, standingsJson] = await Promise.all([
          fetchApi(`/api/league${query}`, 'Failed to load league'),
          fetchApi(`/api/standings${query}`, 'Failed to load standings'),
        ]);

        if (ignore) return;
        setLeague(leagueJson);
        setStandings(standingsJson);

        const defaultWeek = leagueJson.leg || leagueJson.nfl_state?.week || 1;
        setSelectedWeek(Math.min(18, Math.max(1, Number(defaultWeek) || 1)));
      } catch (err) {
        if (!ignore) setError(err.message || 'Unable to connect to backend');
      } finally {
        if (!ignore) setLoading(false);
      }
    }

    loadOverview();
    return () => {
      ignore = true;
    };
  }, [leagueId, refreshTick]);

  useEffect(() => {
    let ignore = false;

    async function loadPlayoffs() {
      setPlayoffsLoading(true);
      setPlayoffsError('');
      try {
        const json = await fetchApi(
          `/api/playoffs?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load playoff odds'
        );
        if (!ignore) setPlayoffOdds(json);
      } catch (err) {
        if (!ignore) setPlayoffsError(err.message || 'Unable to calculate playoff odds');
      } finally {
        if (!ignore) setPlayoffsLoading(false);
      }
    }

    loadPlayoffs();
    return () => {
      ignore = true;
    };
  }, [leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'history') return;
    let ignore = false;

    async function loadWeeklyHistory() {
      setWeeklyHistoryLoading(true);
      setWeeklyHistoryError('');
      try {
        const json = await fetchApi(
          `/api/weekly-history?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load weekly history'
        );
        if (ignore) return;
        setWeeklyHistory(json);
        const weeks = json?.weeks || [];
        if (weeks.length) {
          setSelectedHistoryWeek((prev) =>
            weeks.some((w) => w.week === prev) ? prev : weeks[weeks.length - 1].week
          );
        } else {
          setSelectedHistoryWeek(1);
        }
      } catch (err) {
        if (!ignore) setWeeklyHistoryError(err.message || 'Unable to load weekly history');
      } finally {
        if (!ignore) setWeeklyHistoryLoading(false);
      }
    }

    loadWeeklyHistory();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'players') return;
    let ignore = false;

    async function loadTopPlayers() {
      setTopPlayersLoading(true);
      setTopPlayersError('');
      try {
        const params = new URLSearchParams({
          league_id: leagueId,
          scope: playerScope,
          limit: '500',
        });
        if (playerScope === 'week') {
          params.set('week', String(playerWeek));
        }
        const json = await fetchApi(
          `/api/top-players?${params.toString()}`,
          'Failed to load top players'
        );
        if (!ignore) {
          setTopPlayersData(json);
          setPlayerPages({});
        }
      } catch (err) {
        if (!ignore) setTopPlayersError(err.message || 'Unable to load top players');
      } finally {
        if (!ignore) setTopPlayersLoading(false);
      }
    }

    loadTopPlayers();
    return () => {
      ignore = true;
    };
  }, [activeTab, leagueId, playerScope, playerWeek, refreshTick]);

  useEffect(() => {
    if (activeTab !== 'matchups') return;
    let ignore = false;

    async function loadMatchups() {
      setMatchupsLoading(true);
      setError('');
      try {
        const json = await fetchApi(
          `/api/matchups/${selectedWeek}?league_id=${encodeURIComponent(leagueId)}`,
          'Failed to load matchups'
        );
        if (!ignore) setMatchupsData(json);
      } catch (err) {
        if (!ignore) setError(err.message || 'Unable to load matchups');
      } finally {
        if (!ignore) setMatchupsLoading(false);
      }
    }

    loadMatchups();
    return () => {
      ignore = true;
    };
  }, [activeTab, selectedWeek, leagueId, refreshTick]);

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

  const historyTrend = weeklyHistory?.trend || { weekKeys: [], teams: [] };

  function handleSort(key) {
    setSortBy((prev) => ({
      key,
      dir: prev.key === key && prev.dir === 'desc' ? 'asc' : key === 'rank' ? 'asc' : 'desc',
    }));
  }

  function handleLeagueSubmit(e) {
    e.preventDefault();
    const trimmed = leagueInput.trim();
    if (!trimmed) return;
    setLeagueId(trimmed);
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="league-identity">
          <Avatar src={league?.avatar_url} name={league?.name || 'SL'} size="lg" />
          <div>
            <h1>{league?.name || 'Sleeper League Dashboard'}</h1>
            <div className="badges">
              {league?.season && <span className="badge">{league.season} Season</span>}
              {league?.league_type && <span className="badge">{league.league_type}</span>}
              {league?.status && <span className="badge badge-accent">{league.status.replace('_', ' ')}</span>}
              {league?.nfl_state?.week && (
                <span className="badge">NFL Week {league.nfl_state.week}</span>
              )}
              {league?.total_rosters && <span className="badge">{league.total_rosters} Teams</span>}
            </div>
          </div>
        </div>

        <div className="controls">
          <div className="scope-toggle" role="group" aria-label="Quick League Switcher">
            <button
              type="button"
              className={`tab ${leagueId === DEFAULT_LEAGUE_ID ? 'active' : ''}`}
              onClick={() => {
                setLeagueId(DEFAULT_LEAGUE_ID);
                setLeagueInput(DEFAULT_LEAGUE_ID);
              }}
            >
              Redraft
            </button>
            <button
              type="button"
              className={`tab ${leagueId === dynastyLeagueId ? 'active' : ''}`}
              onClick={() => {
                setLeagueId(dynastyLeagueId);
                setLeagueInput(dynastyLeagueId);
              }}
            >
              Dynasty
            </button>
          </div>
          <form className="league-form" onSubmit={handleLeagueSubmit}>
            <input
              type="text"
              value={leagueInput}
              onChange={(e) => setLeagueInput(e.target.value)}
              placeholder="Sleeper League ID"
              aria-label="Sleeper League ID"
            />
            <button className="btn" type="submit" disabled={loading}>
              Load League
            </button>
          </form>
          {seasonsData?.seasons?.length > 1 && (
            <select
              value={leagueId}
              onChange={(e) => {
                setLeagueId(e.target.value);
                setLeagueInput(e.target.value);
              }}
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
            disabled={loading || matchupsLoading}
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

      {error && <div className="error-banner">{error}</div>}

      {kpis && (
        <section className="kpi-grid">
          <div className="kpi-card">
            <div className="kpi-label">1st Place</div>
            <div className="kpi-value">{kpis.leader.team_name}</div>
            <div className="kpi-sub">
              {formatRecord(kpis.leader)} · {kpis.leader.fpts.toFixed(2)} PF
            </div>
          </div>
          <div className="kpi-card">
            <div className="kpi-label">Points Leader</div>
            <div className="kpi-value">{kpis.topScorer.team_name}</div>
            <div className="kpi-sub">{kpis.topScorer.fpts.toFixed(2)} pts scored</div>
          </div>
          <button
            type="button"
            className="kpi-card kpi-card-interactive"
            onClick={() => setScheduleModalOpen(true)}
          >
            <div className="kpi-label">Toughest Schedule</div>
            <div className="kpi-value">{kpis.toughestSchedule.team_name}</div>
            <div className="kpi-sub">{kpis.toughestSchedule.fpts_against.toFixed(2)} pts against</div>
          </button>
          <button
            type="button"
            className="kpi-card kpi-card-interactive"
            onClick={() => setScheduleModalOpen(true)}
          >
            <div className="kpi-label">Easiest Schedule</div>
            <div className="kpi-value">{kpis.easiestSchedule.team_name}</div>
            <div className="kpi-sub">{kpis.easiestSchedule.fpts_against.toFixed(2)} pts against</div>
          </button>
          <div className="kpi-card">
            <div className="kpi-label">Playoffs Start</div>
            <div className="kpi-value">
              {league?.playoff_week_start ? `Week ${league.playoff_week_start}` : '—'}
            </div>
            <div className="kpi-sub">League ID: {league?.league_id || leagueId}</div>
          </div>
        </section>
      )}

      <nav className="tabs">
        <button
          type="button"
          className={`tab ${activeTab === 'standings' ? 'active' : ''}`}
          onClick={() => setActiveTab('standings')}
        >
          Standings &amp; Scoring
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'matchups' ? 'active' : ''}`}
          onClick={() => setActiveTab('matchups')}
        >
          Weekly Matchups
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'playoffs' ? 'active' : ''}`}
          onClick={() => setActiveTab('playoffs')}
        >
          Playoff Odds
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'history' ? 'active' : ''}`}
          onClick={() => setActiveTab('history')}
        >
          History
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'players' ? 'active' : ''}`}
          onClick={() => setActiveTab('players')}
        >
          Top Players
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'analytics' ? 'active' : ''}`}
          onClick={() => setActiveTab('analytics')}
        >
          Analytics &amp; Luck
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'draft' ? 'active' : ''}`}
          onClick={() => setActiveTab('draft')}
        >
          Draft &amp; Brackets
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'trades' ? 'active' : ''}`}
          onClick={() => setActiveTab('trades')}
        >
          Trades &amp; Waivers
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'advisor' ? 'active' : ''}`}
          onClick={() => setActiveTab('advisor')}
        >
          Start / Sit
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'rivalries' ? 'active' : ''}`}
          onClick={() => setActiveTab('rivalries')}
        >
          Rivalries &amp; Awards
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'dynasty' ? 'active' : ''}`}
          onClick={() => setActiveTab('dynasty')}
        >
          Dynasty Hub
        </button>
        <button
          type="button"
          className={`tab ${activeTab === 'faq' ? 'active' : ''}`}
          onClick={() => setActiveTab('faq')}
        >
          FAQ
        </button>
      </nav>

      {loading ? (
        <div className="card empty-state">Loading Sleeper league data...</div>
      ) : activeTab === 'standings' ? (
        <div className="dashboard-grid">
          <section className="card">
            <div className="card-header">
              <h2>League Standings</h2>
              {standings.length > 0 && (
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
                      <th className="num">Win %</th>
                      <th className="num"><button type="button" onClick={() => handleSort('fpts')}>PF</button></th>
                      <th className="num"><button type="button" onClick={() => handleSort('fpts_against')}>PA</button></th>
                      <th className="num"><button type="button" onClick={() => handleSort('diff')}>Diff</button></th>
                      <th className="num"><button type="button" onClick={() => handleSort('playoff_pct')}>Playoff %</button></th>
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
            <div className="empty-state">Loading Week {selectedWeek} matchups...</div>
          ) : !matchupsData?.matchups?.length ? (
            <div className="empty-state">No matchups scheduled for Week {selectedWeek}.</div>
          ) : (
            <div className="matchups-grid">
              {matchupsData.matchups.map((matchup) => {
                const topScore = matchup.teams[0]?.points ?? 0;
                const secondScore = matchup.teams[1]?.points ?? 0;
                const hasWinner = matchup.teams.length > 1 && topScore > secondScore;

                return (
                  <div className="matchup-card" key={matchup.matchup_id}>
                    <div className="matchup-header">
                      <span>Matchup #{matchup.matchup_id}</span>
                      {hasWinner && <span>Margin: {(topScore - secondScore).toFixed(2)} pts</span>}
                    </div>
                    {matchup.teams.map((team, idx) => (
                      <div
                        className={`matchup-team ${hasWinner && idx === 0 ? 'winner' : ''}`}
                        key={team.roster_id}
                      >
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <div className="team-name">{team.team_name}</div>
                            <div className="manager-name">
                              {team.display_name}
                              {team.wins != null ? ` (${team.wins}-${team.losses})` : ''}
                            </div>
                          </div>
                        </div>
                        <div className="matchup-score">{team.points.toFixed(2)}</div>
                      </div>
                    ))}
                  </div>
                );
              })}
            </div>
          )}
        </section>
      ) : activeTab === 'playoffs' ? (
        <section className="card">
          <div className="card-header">
            <div>
              <h2>Playoff Probability</h2>
              <div className="manager-name">
                {playoffOdds
                  ? playoffOdds.remaining_weeks > 0
                    ? `${playoffOdds.simulations.toLocaleString()} Monte Carlo simulations across ${playoffOdds.remaining_weeks} remaining regular-season week(s) · Top ${playoffOdds.playoff_teams} qualify`
                    : `Regular season complete (${playoffOdds.regular_season_weeks} weeks) · Top ${playoffOdds.playoff_teams} qualify`
                  : 'Simulating remaining regular-season matchups...'}
              </div>
            </div>
          </div>

          {playoffsError ? (
            <div className="error-banner">{playoffsError}</div>
          ) : playoffsLoading && !playoffOdds ? (
            <div className="empty-state">Running playoff simulations...</div>
          ) : !playoffOdds?.teams?.length ? (
            <div className="empty-state">No playoff projection data available.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Team</th>
                    <th className="num">Record</th>
                    <th className="num">Avg / Wk</th>
                    <th className="num">StDev</th>
                    <th className="num">Proj. Wins</th>
                    <th className="num">Proj. PF</th>
                    <th className="num">1st Seed %</th>
                    <th>Playoff Chance</th>
                  </tr>
                </thead>
                <tbody>
                  {[...playoffOdds.teams]
                    .sort((a, b) => (b.playoff_pct - a.playoff_pct) || (a.rank - b.rank))
                    .map((team) => {
                      const oddsClass =
                        team.playoff_pct >= 75
                          ? 'odds-high'
                          : team.playoff_pct >= 25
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
                          <td className="num">
                            {team.wins != null
                              ? formatRecord(team)
                              : standings.find((s) => s.roster_id === team.roster_id)
                              ? formatRecord(standings.find((s) => s.roster_id === team.roster_id))
                              : '—'}
                          </td>
                          <td className="num">{team.avg_weekly_points.toFixed(1)}</td>
                          <td className="num">±{team.weekly_stdev.toFixed(1)}</td>
                          <td className="num">{team.projected_wins.toFixed(1)}</td>
                          <td className="num">{team.projected_fpts.toFixed(1)}</td>
                          <td className="num">{team.top_seed_pct.toFixed(1)}%</td>
                          <td>
                            <div className="odds-bar-cell">
                              <div className="bar-track odds-track">
                                <div
                                  className={`bar-fill-odds ${oddsClass}`}
                                  style={{ width: `${team.playoff_pct}%` }}
                                />
                              </div>
                              <span className={`odds-pill ${oddsClass}`}>
                                {team.playoff_pct.toFixed(1)}%
                              </span>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : activeTab === 'history' ? (
        <div className="history-stack">
          <section className="card">
            <div className="card-header">
              <div>
                <h2>Weekly History &amp; Standings Progression</h2>
                <div className="manager-name">
                  {weeklyHistory?.season ? `${weeklyHistory.season} Season · ` : ''}
                  Toggle any completed week to inspect weekly scores, matchups, and standings
                </div>
              </div>
              {weeklyHistory?.weeks?.length > 0 && activeHistoryWeekObj && (
                <div className="controls">
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    disabled={activeHistoryWeekObj.week <= weeklyHistory.weeks[0].week}
                    onClick={() => {
                      const idx = weeklyHistory.weeks.findIndex(
                        (w) => w.week === activeHistoryWeekObj.week
                      );
                      if (idx > 0) setSelectedHistoryWeek(weeklyHistory.weeks[idx - 1].week);
                    }}
                  >
                    &larr; Prev Week
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    disabled={
                      activeHistoryWeekObj.week >=
                      weeklyHistory.weeks[weeklyHistory.weeks.length - 1].week
                    }
                    onClick={() => {
                      const idx = weeklyHistory.weeks.findIndex(
                        (w) => w.week === activeHistoryWeekObj.week
                      );
                      if (idx >= 0 && idx < weeklyHistory.weeks.length - 1) {
                        setSelectedHistoryWeek(weeklyHistory.weeks[idx + 1].week);
                      }
                    }}
                  >
                    Next Week &rarr;
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary modal-close"
                    onClick={() =>
                      downloadCsv(
                        `weekly-history-${weeklyHistory.season || leagueId}-week-${activeHistoryWeekObj.week}.csv`,
                        [
                          'Rank',
                          'Team',
                          'Manager',
                          `Week ${activeHistoryWeekObj.week} Pts`,
                          'Matchup Result',
                          'Opponent',
                          'Wins',
                          'Losses',
                          'Ties',
                          'Cumulative PF',
                          'Cumulative PA',
                          'Playoff %',
                        ],
                        activeHistoryWeekObj.teams.map((t) => [
                          t.rank,
                          t.team_name,
                          t.display_name,
                          t.week_points.toFixed(2),
                          t.week_result,
                          t.opponent_name || 'BYE',
                          t.wins,
                          t.losses,
                          t.ties,
                          t.fpts.toFixed(2),
                          t.fpts_against.toFixed(2),
                          t.playoff_pct ?? '',
                        ])
                      )
                    }
                  >
                    Export CSV
                  </button>
                </div>
              )}
            </div>

            {weeklyHistoryError && <div className="error-banner">{weeklyHistoryError}</div>}

            {weeklyHistoryLoading ? (
              <div className="empty-state">Loading week-by-week history...</div>
            ) : !weeklyHistory?.weeks?.length ? (
              <div className="empty-state">No completed regular-season weeks found yet.</div>
            ) : (
              <>
                <div className="position-filters">
                  {weeklyHistory.weeks.map((wk) => (
                    <button
                      type="button"
                      key={wk.week}
                      className={`badge filter-pill ${
                        activeHistoryWeekObj?.week === wk.week ? 'active' : ''
                      }`}
                      onClick={() => setSelectedHistoryWeek(wk.week)}
                    >
                      Week {wk.week}
                    </button>
                  ))}
                </div>

                {activeHistoryWeekObj && (
                  <>
                    <div className="badges" style={{ marginBottom: 14 }}>
                      <span className="badge badge-accent">
                        Standings Through Week {activeHistoryWeekObj.week}
                      </span>
                      {activeHistoryWeekObj.leader_name && (
                        <span className="badge">
                          1st Place: {activeHistoryWeekObj.leader_name}
                        </span>
                      )}
                      {activeHistoryWeekObj.top_scorer && (
                        <span className="badge">
                          Week {activeHistoryWeekObj.week} High Score:{' '}
                          {activeHistoryWeekObj.top_scorer.team_name} (
                          {activeHistoryWeekObj.top_scorer.points.toFixed(2)})
                        </span>
                      )}
                    </div>

                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>#</th>
                            <th>Team</th>
                            <th className="num">Wk {activeHistoryWeekObj.week} Pts</th>
                            <th>Wk {activeHistoryWeekObj.week} Matchup</th>
                            <th className="num">Record</th>
                            <th className="num">PF</th>
                            <th className="num">PA</th>
                            <th className="num">Playoff %</th>
                          </tr>
                        </thead>
                        <tbody>
                          {activeHistoryWeekObj.teams.map((team) => {
                            const oddsClass =
                              team.playoff_pct == null
                                ? ''
                                : team.playoff_pct >= 70
                                ? 'odds-high'
                                : team.playoff_pct >= 30
                                ? 'odds-mid'
                                : 'odds-low';
                            return (
                              <tr key={team.roster_id}>
                                <td>
                                  <span
                                    className={`rank-pill ${team.rank === 1 ? 'rank-1' : ''}`}
                                  >
                                    {team.rank}
                                  </span>
                                  {team.rank_change !== 0 && (
                                    <span
                                      className={`manager-name ${
                                        team.rank_change > 0 ? 'positive' : 'negative'
                                      }`}
                                      style={{ marginLeft: 6, fontWeight: 700 }}
                                    >
                                      {team.rank_change > 0
                                        ? `▲${team.rank_change}`
                                        : `▼${Math.abs(team.rank_change)}`}
                                    </span>
                                  )}
                                </td>
                                <td>
                                  <button
                                    type="button"
                                    className="team-cell player-link-btn"
                                    onClick={() => openTeamModal(team)}
                                  >
                                    <Avatar src={team.avatar_url} name={team.team_name} />
                                    <div>
                                      <div className="team-name">{team.team_name}</div>
                                      <div className="manager-name">{team.display_name}</div>
                                    </div>
                                  </button>
                                </td>
                                <td className="num">{team.week_points.toFixed(2)}</td>
                                <td>
                                  {team.opponent_name ? (
                                    <span>
                                      <strong
                                        className={
                                          team.week_result === 'W'
                                            ? 'positive'
                                            : team.week_result === 'L'
                                            ? 'negative'
                                            : ''
                                        }
                                      >
                                        {team.week_result}
                                      </strong>{' '}
                                      vs {team.opponent_name} (
                                      {team.opponent_points?.toFixed(2) ?? '0.00'})
                                    </span>
                                  ) : (
                                    <span className="manager-name">BYE</span>
                                  )}
                                </td>
                                <td className="num">{formatRecord(team)}</td>
                                <td className="num">{team.fpts.toFixed(2)}</td>
                                <td className="num">{team.fpts_against.toFixed(2)}</td>
                                <td className="num">
                                  {team.playoff_pct != null ? (
                                    <span className={`odds-pill ${oddsClass}`}>
                                      {team.playoff_pct.toFixed(1)}%
                                    </span>
                                  ) : (
                                    '—'
                                  )}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </>
                )}
              </>
            )}
          </section>

          {historyTrend.weekKeys.length > 0 && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>Playoff % Trend Across Weeks</h2>
                  <div className="manager-name">
                    Tracks how each team&apos;s simulated playoff odds evolved week by week
                  </div>
                </div>
              </div>
              <PlayoffTrendChart weekKeys={historyTrend.weekKeys} teams={historyTrend.teams} />
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Team</th>
                      {historyTrend.weekKeys.map((wk) => (
                        <th className="num" key={wk.key}>
                          {wk.label}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {historyTrend.teams.map((team) => (
                      <tr key={team.roster_id}>
                        <td className="team-name">{team.team_name}</td>
                        {historyTrend.weekKeys.map((wk) => {
                          const entry = team.byWeek[wk.key];
                          return (
                            <td className="num" key={wk.key}>
                              {entry?.playoff_pct != null
                                ? `${entry.playoff_pct.toFixed(1)}%`
                                : '—'}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {seasonsData?.all_time?.length > 0 && seasonsData.seasons.length > 1 && (
            <section className="card">
              <div className="card-header">
                <div>
                  <h2>All-Time League Records ({seasonsData.seasons.length} Seasons)</h2>
                  <div className="manager-name">
                    Career totals chained across linked Sleeper seasons
                  </div>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Manager / Team</th>
                      <th className="num">Seasons</th>
                      <th className="num">Titles</th>
                      <th className="num">Career Record</th>
                      <th className="num">Win %</th>
                      <th className="num">Career PF</th>
                    </tr>
                  </thead>
                  <tbody>
                    {seasonsData.all_time.map((entry) => (
                      <tr key={entry.owner_id || entry.team_name}>
                        <td>
                          <div className="team-cell">
                            <Avatar src={entry.avatar_url} name={entry.team_name} />
                            <div>
                              <div className="team-name">{entry.team_name}</div>
                              <div className="manager-name">{entry.display_name}</div>
                            </div>
                          </div>
                        </td>
                        <td className="num">{entry.seasons_played}</td>
                        <td className="num">{entry.championships}</td>
                        <td className="num">
                          {entry.wins}-{entry.losses}
                          {entry.ties > 0 ? `-${entry.ties}` : ''}
                        </td>
                        <td className="num">{entry.win_pct.toFixed(1)}%</td>
                        <td className="num">{entry.fpts.toFixed(2)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      ) : activeTab === 'analytics' ? (
        <AnalyticsView
          analyticsData={analyticsData}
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
      ) : activeTab === 'rivalries' ? (
        <RivalriesAwardsView
          data={rivalriesAwardsData}
          loading={rivalriesAwardsLoading}
          error={rivalriesAwardsError}
          Avatar={Avatar}
        />
      ) : activeTab === 'dynasty' ? (
        <DynastyView
          dynastyLeagueId={dynastyLeagueId}
          onChangeDynastyLeagueId={handleChangeDynastyLeagueId}
          onOpenInMainDashboard={(id) => {
            handleChangeDynastyLeagueId(id);
            setLeagueId(id);
            setLeagueInput(id);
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
                              <th className="num">Proj</th>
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
                                    <button
                                      type="button"
                                      className="player-link-btn"
                                      onClick={() => setSelectedPlayer(player)}
                                    >
                                      {player.name}
                                    </button>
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

      {scheduleModalOpen && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="schedule-modal-title"
          onClick={() => setScheduleModalOpen(false)}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h2 id="schedule-modal-title">Schedule Difficulty</h2>
                <div className="manager-name">
                  Ranked easiest to toughest by Points Against (League avg: {scheduleModel.avgPA.toFixed(2)} PA)
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() => setScheduleModalOpen(false)}
              >
                Close
              </button>
            </div>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Ease #</th>
                    <th>Team</th>
                    <th className="num">Record</th>
                    <th className="num">PA</th>
                    <th className="num">PA / Gm</th>
                    <th className="num">vs Avg PA</th>
                  </tr>
                </thead>
                <tbody>
                  {scheduleModel.teams.map((team) => (
                    <tr key={team.roster_id}>
                      <td>
                        <span className={`rank-pill ${team.scheduleRank === 1 ? 'easiest-pill' : ''}`}>
                          {team.scheduleRank}
                        </span>
                      </td>
                      <td>
                        <div className="team-cell">
                          <Avatar src={team.avatar_url} name={team.team_name} />
                          <div>
                            <div className="team-name">{team.team_name}</div>
                            <div className="manager-name">{team.display_name}</div>
                          </div>
                        </div>
                      </td>
                      <td className="num">{formatRecord(team)}</td>
                      <td className="num">{team.fpts_against.toFixed(2)}</td>
                      <td className="num">{team.paPerGame.toFixed(2)}</td>
                      <td className={`num ${team.vsAvgPA <= 0 ? 'positive' : 'negative'}`}>
                        {team.vsAvgPA >= 0 ? `+${team.vsAvgPA.toFixed(2)}` : team.vsAvgPA.toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {selectedPlayer && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="player-modal-title"
          onClick={() => setSelectedPlayer(null)}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div>
                <h2 id="player-modal-title">
                  {playerHistory?.player?.name || selectedPlayer.name}
                </h2>
                <div className="manager-name">
                  {(playerHistory?.player?.position || selectedPlayer.position)}
                  {(playerHistory?.player?.nfl_team || selectedPlayer.nfl_team)
                    ? ` · ${playerHistory?.player?.nfl_team || selectedPlayer.nfl_team}`
                    : ''}
                  {playerHistory?.player?.total_points != null
                    ? ` · ${playerHistory.player.total_points.toFixed(2)} season pts`
                    : ''}
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() => setSelectedPlayer(null)}
              >
                Close
              </button>
            </div>

            {playerHistoryLoading ? (
              <div className="empty-state">Loading draft &amp; league history...</div>
            ) : playerHistoryError ? (
              <div className="error-banner">{playerHistoryError}</div>
            ) : playerHistory ? (
              <div className="player-history-sections">
                {playerHistory.career?.projected_ppg != null && (
                  <div className="history-block">
                    <h3>Projection &amp; Career Consistency</h3>
                    <div className="career-kpi-grid">
                      <div className="career-kpi">
                        <span className="manager-name">Proj. PPG</span>
                        <strong>{playerHistory.career.projected_ppg.toFixed(1)}</strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">Range (Floor–Ceil)</span>
                        <strong>
                          {playerHistory.career.floor.toFixed(1)}–{playerHistory.career.ceiling.toFixed(1)}
                        </strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">Career PPG</span>
                        <strong>{playerHistory.career.career_ppg.toFixed(1)}</strong>
                      </div>
                      <div className="career-kpi">
                        <span className="manager-name">Boom (20+) / Bust (&lt;8)</span>
                        <strong>
                          {playerHistory.career.boom_pct.toFixed(0)}% / {playerHistory.career.bust_pct.toFixed(0)}%
                        </strong>
                      </div>
                      {playerHistory.career.yoy_delta_pct != null && (
                        <div className="career-kpi">
                          <span className="manager-name">YoY PPG Trend</span>
                          <strong className={playerHistory.career.yoy_delta_pct >= 0 ? 'positive' : 'negative'}>
                            {playerHistory.career.yoy_delta_pct >= 0
                              ? `+${playerHistory.career.yoy_delta_pct.toFixed(1)}%`
                              : `${playerHistory.career.yoy_delta_pct.toFixed(1)}%`}
                          </strong>
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {playerHistory.career?.seasons?.length > 0 && (
                  <div className="history-block">
                    <h3>Season-by-Season Stats</h3>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Season</th>
                            <th className="num">Gm</th>
                            <th className="num">Total Pts</th>
                            <th className="num">PPG</th>
                            <th className="num">StDev</th>
                            <th className="num">Boom %</th>
                            <th className="num">Best Wk</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.career.seasons.map((s) => (
                            <tr key={s.season}>
                              <td className="team-name">{s.season}</td>
                              <td className="num">{s.games}</td>
                              <td className="num player-pts">{s.total_points.toFixed(2)}</td>
                              <td className="num">{s.ppg.toFixed(2)}</td>
                              <td className="num">±{s.stdev.toFixed(1)}</td>
                              <td className="num">{s.boom_pct.toFixed(0)}%</td>
                              <td className="num">
                                W{s.best_week} ({s.best_week_points.toFixed(1)})
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                <div className="history-block">
                  <h3>Draft History</h3>
                  {playerHistory.draft?.length ? (
                    <div className="draft-cards">
                      {playerHistory.draft.map((pick) => (
                        <div className="draft-pick-card" key={`${pick.draft_id}-${pick.pick_no}`}>
                          <div className="team-cell">
                            <Avatar src={pick.avatar_url} name={pick.team_name} />
                            <div>
                              <div className="team-name">{pick.team_name}</div>
                              <div className="manager-name">Drafted by {pick.display_name}</div>
                            </div>
                          </div>
                          <div className="draft-badges">
                            <span className="badge badge-accent">Round {pick.round}</span>
                            {pick.pick_no != null && (
                              <span className="badge">Pick #{pick.pick_no}</span>
                            )}
                            {pick.season && <span className="badge">{pick.season}</span>}
                            {pick.draft_type && <span className="badge">{pick.draft_type}</span>}
                            {pick.is_keeper && <span className="badge">Keeper</span>}
                            {pick.amount && <span className="badge">${pick.amount}</span>}
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="manager-name">
                      Undrafted in this league (Free Agent / Waiver Pickup)
                    </div>
                  )}
                </div>

                <div className="history-block">
                  <h3>League Transactions</h3>
                  {playerHistory.transactions?.length ? (
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Week</th>
                            <th>Type</th>
                            <th>Details</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.transactions.map((tx) => (
                            <tr key={tx.transaction_id}>
                              <td>Week {tx.week}</td>
                              <td>
                                <span className="badge">
                                  {tx.type.replace('_', ' ')}
                                  {tx.waiver_bid != null ? ` ($${tx.waiver_bid})` : ''}
                                </span>
                              </td>
                              <td>
                                {tx.added_to_team && tx.dropped_from_team
                                  ? `${tx.dropped_from_team} → ${tx.added_to_team}`
                                  : tx.added_to_team
                                  ? `Added by ${tx.added_to_team}`
                                  : tx.dropped_from_team
                                  ? `Dropped by ${tx.dropped_from_team}`
                                  : '—'}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <div className="manager-name">No waiver, free agent, or trade activity recorded.</div>
                  )}
                </div>

                {playerHistory.weekly_scores?.length > 0 && (
                  <div className="history-block">
                    <h3>Weekly Scoring Log</h3>
                    <div className="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>Week</th>
                            <th>Fantasy Team</th>
                            <th>Role</th>
                            <th className="num">Points</th>
                          </tr>
                        </thead>
                        <tbody>
                          {playerHistory.weekly_scores.map((wk) => (
                            <tr key={wk.week}>
                              <td>Week {wk.week}</td>
                              <td>{wk.fantasy_team}</td>
                              <td>{wk.started ? 'Starter' : 'Bench'}</td>
                              <td className="num player-pts">{wk.points.toFixed(2)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            ) : null}
          </div>
        </div>
      )}

      {selectedTeam && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="team-modal-title"
          onClick={() => setSelectedTeam(null)}
        >
          <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
            <div className="card-header">
              <div className="team-cell">
                <Avatar src={selectedTeam.avatar_url} name={selectedTeam.team_name} size="lg" />
                <div>
                  <h2 id="team-modal-title">{selectedTeam.team_name}</h2>
                  <div className="manager-name">
                    {selectedTeam.display_name}
                    {teamProfile?.team
                      ? ` · ${formatRecord(teamProfile.team)} · ${teamProfile.team.fpts.toFixed(2)} PF`
                      : ''}
                  </div>
                </div>
              </div>
              <button
                type="button"
                className="btn btn-secondary modal-close"
                onClick={() => setSelectedTeam(null)}
              >
                Close
              </button>
            </div>

            {teamProfileLoading ? (
              <div className="empty-state">Loading roster &amp; positional breakdown...</div>
            ) : teamProfileError ? (
              <div className="error-banner">{teamProfileError}</div>
            ) : teamProfile ? (
              <div className="player-history-sections">
                {teamProfile.positional_breakdown?.length > 0 && (
                  <div className="history-block">
                    <h3>Season Points by Position</h3>
                    <div className="pos-breakdown-grid">
                      {teamProfile.positional_breakdown.map((item) => (
                        <div className="pos-chip" key={item.position}>
                          <span className="badge badge-accent">{item.position}</span>
                          <strong>{item.points.toFixed(1)}</strong>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {[
                  { title: 'Current Starters', list: teamProfile.starters },
                  { title: 'Bench', list: teamProfile.bench },
                  { title: 'IR / Reserve', list: teamProfile.reserve },
                ]
                  .filter((grp) => grp.list?.length > 0)
                  .map((grp) => (
                    <div className="history-block" key={grp.title}>
                      <h3>{grp.title}</h3>
                      <div className="table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Pos</th>
                              <th>Player</th>
                              <th className="num">Season Pts</th>
                            </tr>
                          </thead>
                          <tbody>
                            {grp.list.map((player) => (
                              <tr key={player.player_id}>
                                <td>
                                  <span className="badge">{player.position}</span>
                                </td>
                                <td>
                                  <button
                                    type="button"
                                    className="player-link-btn"
                                    onClick={() => {
                                      setSelectedTeam(null);
                                      setSelectedPlayer(player);
                                    }}
                                  >
                                    {player.name}
                                  </button>
                                  {player.nfl_team ? (
                                    <span className="nfl-team-tag"> · {player.nfl_team}</span>
                                  ) : null}
                                </td>
                                <td className="num player-pts">{player.points.toFixed(2)}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ))}
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
