import { afterEach, describe, expect, it, vi } from 'vitest';
import {
  DEFAULT_DYNASTY_LEAGUE_ID,
  DEFAULT_LEAGUE_ID,
  fetchJson,
  findHubForTab,
  readUrlState,
} from '../utils/dashboardConfig.js';
import { readJsonResponse } from '../utils/http.js';
import {
  buildBracketSpotlightModel,
  computeMatchupWinProb,
  computeOptimalStarterPpg,
  consolidationBonus,
} from '../utils/fantasyMath.js';

function stubWindowSearch(search) {
  vi.stubGlobal('window', {
    location: { search },
    setTimeout: globalThis.setTimeout.bind(globalThis),
    clearTimeout: globalThis.clearTimeout.bind(globalThis),
  });
}

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('readUrlState and navigation helpers', () => {
  it('returns default Sleeper standings state on empty search', () => {
    stubWindowSearch('');
    expect(readUrlState()).toEqual({
      source: 'sleeper',
      leagueId: DEFAULT_LEAGUE_ID,
      season: 2025,
      tab: 'standings',
    });
  });

  it('parses ESPN archive era, dynasty shortcut, and historical redraft seasons', () => {
    stubWindowSearch('?era=espn&season=2019&tab=analytics');
    expect(readUrlState()).toEqual({
      source: 'archive',
      leagueId: '384444',
      season: 2019,
      tab: 'analytics',
    });

    stubWindowSearch('?league=dynasty&tab=dynasty');
    expect(readUrlState().leagueId).toBe(DEFAULT_DYNASTY_LEAGUE_ID);
    expect(readUrlState().tab).toBe('dynasty');

    stubWindowSearch('?season=2024');
    expect(readUrlState().leagueId).toBe('1075862633930199040');
  });

  it('clamps Sleeper-only tabs to standings on ESPN archive while allowing faq', () => {
    stubWindowSearch('?era=espn&tab=advisor');
    expect(readUrlState().tab).toBe('standings');

    stubWindowSearch('?era=espn&tab=draft');
    expect(readUrlState().tab).toBe('standings');

    stubWindowSearch('?era=espn&tab=faq');
    expect(readUrlState().tab).toBe('faq');
  });

  it('maps tabs to their parent navigation hub', () => {
    expect(findHubForTab('matchups')).toBe('league');
    expect(findHubForTab('advisor')).toBe('tools');
    expect(findHubForTab('compare')).toBe('analytics');
    expect(findHubForTab('wrapped')).toBe('lore');
    expect(findHubForTab('unknown-tab')).toBe('league');
  });
});

describe('fetchJson and readJsonResponse retry rules', () => {
  it('fails fast without retrying when backend returns an application JSON 502 error', async () => {
    stubWindowSearch('');
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ error: 'Sleeper API rejected request (HTTP 403)' }), {
        status: 502,
        headers: { 'content-type': 'application/json' },
      })
    );
    vi.stubGlobal('fetch', fetchMock);
    const onRetry = vi.fn();

    await expect(
      fetchJson('/api/standings', 'Failed to load standings', undefined, undefined, onRetry)
    ).rejects.toThrow('Sleeper API rejected request (HTTP 403)');

    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(onRetry).not.toHaveBeenCalled();
  });

  it('retries non-JSON 502/503 cold-start gateway responses and succeeds once server wakes', async () => {
    vi.stubGlobal('window', {
      location: { search: '' },
      setTimeout: (fn) => {
        fn();
        return 1;
      },
      clearTimeout: () => {},
    });

    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response('<html>502 Bad Gateway</html>', {
          status: 502,
          headers: { 'content-type': 'text/html' },
        })
      )
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ status: 'ok' }), {
          status: 200,
          headers: { 'content-type': 'application/json' },
        })
      );
    vi.stubGlobal('fetch', fetchMock);
    const onRetry = vi.fn();

    const result = await fetchJson('/api/health', 'Health failed', undefined, undefined, onRetry);
    expect(result).toEqual({ status: 'ok' });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(onRetry).toHaveBeenCalledWith(1, 3);
  });

  it('aborts cleanly during a cold-start retry backoff when AbortController fires', async () => {
    stubWindowSearch('');
    const controller = new AbortController();
    const fetchMock = vi.fn().mockResolvedValue(
      new Response('<html>503 Service Unavailable</html>', {
        status: 503,
        headers: { 'content-type': 'text/html' },
      })
    );
    vi.stubGlobal('fetch', fetchMock);

    const promise = fetchJson('/api/standings', 'Load failed', controller.signal, undefined, () => {
      controller.abort();
    });
    await expect(promise).rejects.toMatchObject({ name: 'AbortError' });
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });

  it('readJsonResponse extracts API errors cleanly and handles non-JSON error pages', async () => {
    const okRes = new Response(JSON.stringify({ teams: [1, 2] }), { status: 200 });
    await expect(readJsonResponse(okRes, 'Fallback')).resolves.toEqual({ teams: [1, 2] });

    const jsonErr = new Response(JSON.stringify({ error: 'League not found' }), { status: 404 });
    await expect(readJsonResponse(jsonErr, 'Fallback')).rejects.toThrow('League not found');

    const htmlErr = new Response('<html>Gateway Timeout</html>', { status: 504 });
    await expect(readJsonResponse(htmlErr, 'Could not load')).rejects.toThrow(
      'Could not load (HTTP 504)'
    );
  });
});

describe('fantasyMath calculations and Playoff Bracket Spotlight', () => {
  it('computes symmetric, bounded pre-game win probabilities', () => {
    expect(computeMatchupWinProb(125, 125, 22, 22)).toEqual({ probA: 50, probB: 50 });

    const favored = computeMatchupWinProb(145, 115, 20, 20);
    expect(favored.probA).toBeGreaterThan(75);
    expect(favored.probA + favored.probB).toBe(100);

    const blowout = computeMatchupWinProb(250, 50, 15, 15);
    expect(blowout).toEqual({ probA: 95, probB: 5 });

    expect(computeMatchupWinProb(null, 120)).toBeNull();
  });

  it('fills exact starter slots before FLEX slots in computeOptimalStarterPpg', () => {
    const roster = [
      { player_id: 'qb1', position: 'QB', projected_ppg: 22.5, fc_value: 5000 },
      { player_id: 'rb1', position: 'RB', projected_ppg: 18.0, fc_value: 6000 },
      { player_id: 'rb2', position: 'RB', projected_ppg: 14.0, fc_value: 4000 },
      { player_id: 'wr1', position: 'WR', projected_ppg: 19.5, fc_value: 7000 },
      { player_id: 'wr2', position: 'WR', projected_ppg: 15.0, fc_value: 4500 },
      { player_id: 'wr3', position: 'WR', projected_ppg: 13.5, fc_value: 3000 },
      { player_id: 'te1', position: 'TE', projected_ppg: 12.0, fc_value: 4200 },
      { player_id: 'pick1', position: 'PICK', projected_ppg: 99.0, fc_value: 5000 },
    ];
    const slots = ['QB', 'RB', 'WR', 'TE', 'FLEX', 'BN'];
    // Optimal: QB(22.5) + RB(18.0) + WR(19.5) + TE(12.0) + FLEX=WR2(15.0) = 87.0 (ignores PICK & BN)
    expect(computeOptimalStarterPpg(roster, slots)).toBe(87);
  });

  it('awards stud consolidation bonus only to the side receiving fewer pieces', () => {
    const stud = [{ fc_value: 8000 }];
    const packageOffer = [{ fc_value: 4200 }, { fc_value: 3800 }];
    expect(consolidationBonus(stud, packageOffer)).toBe(640); // 1 * max(250, 8000*0.08)
    expect(consolidationBonus(packageOffer, stud)).toBe(0);
    expect(consolidationBonus(stud, [{ fc_value: 7000 }])).toBe(0);
  });

  it('builds a clean Playoff Bracket Spotlight model with round labels, weeks, and champion', () => {
    const winnersBracket = [
      {
        round: 1,
        matches: [
          {
            match_id: 1,
            place: null,
            team1: { roster_id: 4, team_name: 'Seed Four' },
            team2: { roster_id: 5, team_name: 'Seed Five' },
            winner_roster_id: 5,
          },
        ],
      },
      {
        round: 2,
        matches: [
          {
            match_id: 3,
            place: null,
            team1: { roster_id: 1, team_name: 'Top Seed' },
            team2: { roster_id: 5, team_name: 'Seed Five' },
            winner_roster_id: 1,
          },
          {
            match_id: 5,
            place: 5,
            team1: { roster_id: 3, team_name: 'Fifth Place A' },
            team2: { roster_id: 4, team_name: 'Fifth Place B' },
            winner_roster_id: null,
          },
        ],
      },
      {
        round: 3,
        matches: [
          {
            match_id: 6,
            place: 1,
            team1: { roster_id: 1, team_name: 'Top Seed' },
            team2: { roster_id: 2, team_name: 'Two Seed' },
            winner_roster_id: 1,
          },
          {
            match_id: 7,
            place: 3,
            team1: { roster_id: 5, team_name: 'Seed Five' },
            team2: { roster_id: 6, team_name: 'Six Seed' },
            winner_roster_id: null,
          },
        ],
      },
    ];

    const model = buildBracketSpotlightModel(winnersBracket, 15);
    expect(model.rounds.map((r) => [r.label, r.week])).toEqual([
      ['Wild Card', 15],
      ['Semifinals', 16],
      ['Championship', 17],
    ]);
    // 5th-place consolation match is excluded from spotlight
    expect(model.rounds[1].matches).toHaveLength(1);
    // Championship + 3rd place retained in final round
    expect(model.rounds[2].matches).toHaveLength(2);
    expect(model.championshipMatch?.isChampionship).toBe(true);
    expect(model.champion?.team_name).toBe('Top Seed');
  });
});
