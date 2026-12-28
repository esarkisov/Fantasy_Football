import { useEffect, useState } from 'react';

export function useModalData({ leagueId, isSleeper, refreshTick, fetchApi, showToast }) {
  const [scheduleModalOpen, setScheduleModalOpen] = useState(false);
  const [modalLeagueId, setModalLeagueId] = useState(null);

  const [selectedPlayer, setSelectedPlayer] = useState(null);
  const [playerHistory, setPlayerHistory] = useState(null);
  const [playerHistoryLoading, setPlayerHistoryLoading] = useState(false);
  const [playerHistoryError, setPlayerHistoryError] = useState('');

  const [selectedTeam, setSelectedTeam] = useState(null);
  const [teamProfile, setTeamProfile] = useState(null);
  const [teamProfileLoading, setTeamProfileLoading] = useState(false);
  const [teamProfileError, setTeamProfileError] = useState('');

  function openPlayerModal(player, explicitLeagueId = null) {
    if (!isSleeper && !explicitLeagueId) {
      if (showToast) showToast('Detailed player history is available for Sleeper leagues');
      return;
    }
    setScheduleModalOpen(false);
    setSelectedTeam(null);
    setModalLeagueId(explicitLeagueId);
    setSelectedPlayer(player);
  }

  function openTeamModal(team, explicitLeagueId = null) {
    if (!isSleeper && !explicitLeagueId) {
      if (showToast) showToast('Detailed roster profile is available for Sleeper leagues');
      return;
    }
    setScheduleModalOpen(false);
    setSelectedPlayer(null);
    setModalLeagueId(explicitLeagueId);
    setSelectedTeam(team);
  }

  useEffect(() => {
    if (!isSleeper && !modalLeagueId) {
      setSelectedPlayer(null);
      setSelectedTeam(null);
    }
  }, [isSleeper, modalLeagueId]);

  useEffect(() => {
    if (!selectedPlayer && !selectedTeam && modalLeagueId !== null) {
      setModalLeagueId(null);
    }
  }, [selectedPlayer, selectedTeam, modalLeagueId]);

  useEffect(() => {
    if (!scheduleModalOpen && !selectedPlayer && !selectedTeam) return undefined;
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
    if (!selectedTeam) return undefined;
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
    if (!selectedPlayer) return undefined;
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

  return {
    scheduleModalOpen,
    setScheduleModalOpen,
    selectedPlayer,
    setSelectedPlayer,
    playerHistory,
    playerHistoryLoading,
    playerHistoryError,
    selectedTeam,
    setSelectedTeam,
    teamProfile,
    teamProfileLoading,
    teamProfileError,
    openPlayerModal,
    openTeamModal,
  };
}
