import React, { useState, useEffect } from 'react';
import MapComponent from './MapComponent';
import {
  api,
  getToken,
  setToken,
  clearToken,
  UserProfile,
  DashboardData,
  LeaderboardItem,
  GameEventItem,
  PresetItem,
  TerritoryDetail,
} from './api';
import {
  IconMap,
  IconLeaderboard,
  IconProfile,
  IconPlus,
} from './components/Icons';

type Tab = 'map' | 'leaderboard' | 'profile';
type SidebarListTab = 'territories' | 'tracks';

export default function App() {
  const [currentTab, setCurrentTab] = useState<Tab>('map');
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [demoUsers, setDemoUsers] = useState<UserProfile[]>([]);

  // Map state
  const [tracksGeoJSON, setTracksGeoJSON] = useState<any>(null);
  const [territoriesGeoJSON, setTerritoriesGeoJSON] = useState<any>(null);
  const [selectedTrackId, setSelectedTrackId] = useState<number | null>(null);
  const [selectedTerritoryId, setSelectedTerritoryId] = useState<number | null>(null);
  const [selectedTerritoryDetail, setSelectedTerritoryDetail] = useState<TerritoryDetail | null>(null);
  const [selectedTerritoryData, setSelectedTerritoryData] = useState<any>(null);
  const [trackSummary, setTrackSummary] = useState<any>(null);

  const [territorySearch, setTerritorySearch] = useState<string>('');
  const [mapFilter, setMapFilter] = useState<'all' | 'mine' | 'others'>('all');
  const [showTracks, setShowTracks] = useState<boolean>(true);
  const [sidebarListTab, setSidebarListTab] = useState<SidebarListTab>('territories');

  // Leaderboard & Profile data
  const [leaderboardSort, setLeaderboardSort] = useState<'area' | 'captures' | 'distance'>('area');
  const [leaderboard, setLeaderboard] = useState<LeaderboardItem[]>([]);
  const [dashboardData, setDashboardData] = useState<DashboardData | null>(null);
  const [events, setEvents] = useState<GameEventItem[]>([]);
  const [eventsMineOnly, setEventsMineOnly] = useState<boolean>(false);

  // Modals
  const [showSimModal, setShowSimModal] = useState<boolean>(false);
  const [showAuthModal, setShowAuthModal] = useState<boolean>(false);
  const [presets, setPresets] = useState<PresetItem[]>([]);
  const [selectedPreset, setSelectedPreset] = useState<string>('zauralnaya_roshcha');
  const [autoClaimTerritory, setAutoClaimTerritory] = useState<boolean>(true);

  const [loading, setLoading] = useState<boolean>(false);
  const [toast, setToast] = useState<{ message: string; type: 'success' | 'error' | 'info' } | null>(null);

  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [authForm, setAuthForm] = useState({ username: '', password: '', email: '', display_name: '' });

  const showToast = (message: string, type: 'success' | 'error' | 'info' = 'info') => {
    setToast({ message, type });
    setTimeout(() => setToast(null), 3500);
  };

  useEffect(() => {
    initAuth();
    loadPresets();
  }, []);

  const initAuth = async () => {
    try {
      const usersList = await api.getUsers();
      setDemoUsers(usersList);

      const token = getToken();
      if (token) {
        try {
          const me = await api.getMe();
          setCurrentUser(me);
          return;
        } catch {
          clearToken();
        }
      }

      const loginRes = await api.demoLogin('demo_user');
      setToken(loginRes.access_token);
      setCurrentUser(loginRes.user);
    } catch (e) {
      console.error('Init error', e);
    }
  };

  const loadPresets = async () => {
    try {
      const p = await api.getPresets();
      setPresets(p);
      if (p.length > 0) setSelectedPreset(p[0].id);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    if (!currentUser) return;
    refreshData();
  }, [currentUser, currentTab, leaderboardSort, eventsMineOnly]);

  const refreshData = async () => {
    setLoading(true);
    try {
      if (currentTab === 'map') {
        const [tracksData, terrData] = await Promise.all([
          api.getTracksGeoJSON(),
          api.getTerritoriesGeoJSON(),
        ]);
        setTracksGeoJSON(tracksData);
        setTerritoriesGeoJSON(terrData);
      } else if (currentTab === 'leaderboard') {
        const lb = await api.getLeaderboard(leaderboardSort);
        setLeaderboard(lb);
      } else if (currentTab === 'profile') {
        const [dash, ev] = await Promise.all([
          api.getDashboard(),
          api.getEvents(eventsMineOnly),
        ]);
        setDashboardData(dash);
        setEvents(ev);
      }
    } catch (err: any) {
      showToast(err.message || 'Ошибка загрузки данных', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleUserSwitch = async (username: string) => {
    try {
      const res = await api.demoLogin(username);
      setToken(res.access_token);
      setCurrentUser(res.user);
      handleCloseInspector();
      showToast(`Вы вошли как ${res.user.display_name || res.user.username}`, 'success');
    } catch {
      showToast('Не удалось сменить пользователя', 'error');
    }
  };

  const handleSelectTrack = async (id: number) => {
    setSelectedTrackId(id);
    setSelectedTerritoryId(null);
    setSelectedTerritoryData(null);
    setSelectedTerritoryDetail(null);
    try {
      const sum = await api.getTrackSummary(id).catch(() => null);
      setTrackSummary(sum);
    } catch {
      setTrackSummary(null);
    }
  };

  const handleSelectTerritory = async (id: number) => {
    setSelectedTerritoryId(id);
    setSelectedTrackId(null);
    setTrackSummary(null);
    if (territoriesGeoJSON?.features) {
      const feat = territoriesGeoJSON.features.find((f: any) => f.properties.id === id);
      setSelectedTerritoryData(feat?.properties || null);
    }
    try {
      const det = await api.getTerritoryDetails(id);
      setSelectedTerritoryDetail(det);
    } catch {
      setSelectedTerritoryDetail(null);
    }
  };

  const handleCloseInspector = () => {
    setSelectedTerritoryId(null);
    setSelectedTerritoryData(null);
    setSelectedTerritoryDetail(null);
    setSelectedTrackId(null);
    setTrackSummary(null);
  };

  const handleCreateTerritoryFromTrack = async (trackId: number) => {
    try {
      const res = await api.createTerritoryFromTrack(trackId);
      showToast(`Территория #${res.id} создана (${Math.round(res.area_m2)} м²)`, 'success');
      refreshData();
    } catch (err: any) {
      showToast(err.message || 'Ошибка создания территории', 'error');
    }
  };

  const handleSimulate = async () => {
    try {
      setLoading(true);
      const res = await api.simulateTrack({
        preset: selectedPreset,
        create_territory_auto: autoClaimTerritory,
      });

      setShowSimModal(false);
      showToast(
        res.territory?.id
          ? `Создан маршрут и территория #${res.territory.id}`
          : 'Маршрут записан',
        'success'
      );
      setCurrentTab('map');
      await refreshData();
      if (res.territory?.id) {
        handleSelectTerritory(res.territory.id);
      }
    } catch (err: any) {
      showToast(err.message || 'Ошибка симуляции', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleQuickRun = async (presetId: string) => {
    try {
      setLoading(true);
      const res = await api.simulateTrack({
        preset: presetId,
        create_territory_auto: true,
      });
      showToast(
        res.territory?.id
          ? `Захвачена территория #${res.territory.id} (${Math.round(res.territory.area_m2).toLocaleString()} м²)`
          : 'Маршрут записан',
        'success'
      );
      setCurrentTab('map');
      await refreshData();
      if (res.territory?.id) {
        handleSelectTerritory(res.territory.id);
      }
    } catch (err: any) {
      showToast(err.message || 'Ошибка выполнения маршрута', 'error');
    } finally {
      setLoading(false);
    }
  };

  const handleAuthSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      if (authMode === 'login') {
        const res = await api.login({
          username: authForm.username,
          password: authForm.password,
        });
        setToken(res.access_token);
        setCurrentUser(res.user);
        showToast(`Добро пожаловать, ${res.user.username}!`, 'success');
      } else {
        const res = await api.register({
          username: authForm.username,
          password: authForm.password,
          email: authForm.email || undefined,
          display_name: authForm.display_name || undefined,
        });
        setToken(res.access_token);
        setCurrentUser(res.user);
        showToast('Регистрация успешна!', 'success');
      }
      setShowAuthModal(false);
      refreshData();
    } catch (err: any) {
      showToast(err.message || 'Ошибка авторизации', 'error');
    }
  };

  const allTerritories = territoriesGeoJSON?.features || [];
  const filteredTerritories = allTerritories.filter((f: any) => {
    if (mapFilter === 'mine' && !f.properties.is_mine) return false;
    if (mapFilter === 'others' && f.properties.is_mine) return false;
    if (!territorySearch.trim()) return true;
    const q = territorySearch.toLowerCase().trim();
    const idStr = String(f.properties.id);
    const ownerStr = (f.properties.owner_username || f.properties.owner_display_name || '').toLowerCase();
    return idStr.includes(q) || ownerStr.includes(q);
  });

  const tracksList = tracksGeoJSON?.features || [];

  return (
    <>
      {/* NAVBAR */}
      <header className="navbar">
        <div className="brand" onClick={() => setCurrentTab('map')}>
          <span className="brand-title">Territory Orenburg</span>
        </div>

        <nav className="nav-links">
          <button
            className={`nav-btn ${currentTab === 'map' ? 'active' : ''}`}
            onClick={() => setCurrentTab('map')}
          >
            <IconMap /> Карта
          </button>
          <button
            className={`nav-btn ${currentTab === 'leaderboard' ? 'active' : ''}`}
            onClick={() => setCurrentTab('leaderboard')}
          >
            <IconLeaderboard /> Рейтинг
          </button>
          <button
            className={`nav-btn ${currentTab === 'profile' ? 'active' : ''}`}
            onClick={() => setCurrentTab('profile')}
          >
            <IconProfile /> Профиль
          </button>
        </nav>

        <div className="nav-actions">
          <button className="btn-primary" onClick={() => setShowSimModal(true)}>
            <IconPlus /> Записать маршрут
          </button>

          <select
            className="user-select"
            value={currentUser?.username || ''}
            onChange={(e) => handleUserSwitch(e.target.value)}
            title="Быстрая смена пользователя"
          >
            {demoUsers.map((u) => (
              <option key={u.id} value={u.username}>
                {u.display_name || u.username}
              </option>
            ))}
          </select>

          <button className="btn-secondary btn-sm" onClick={() => setShowAuthModal(true)}>
            Вход
          </button>
        </div>
      </header>

      {/* MAIN VIEW */}
      <main className="main-view">
        {/* TAB: MAP */}
        {currentTab === 'map' && (
          <div className="map-view-wrapper">
            <div className="map-container">
              <MapComponent
                tracksGeoJSON={tracksGeoJSON}
                territoriesGeoJSON={territoriesGeoJSON}
                selectedTrackId={selectedTrackId}
                selectedTerritoryId={selectedTerritoryId}
                filterMode={mapFilter}
                showTracks={showTracks}
                onSelectTrack={handleSelectTrack}
                onSelectTerritory={handleSelectTerritory}
              />
            </div>

            <aside className="map-sidebar">
              {/* Filter bar */}
              <div className="sidebar-controls">
                <div className="sidebar-filters">
                  <button
                    className={`filter-chip ${mapFilter === 'all' ? 'active' : ''}`}
                    onClick={() => setMapFilter('all')}
                  >
                    Все ({allTerritories.length})
                  </button>
                  <button
                    className={`filter-chip ${mapFilter === 'mine' ? 'active' : ''}`}
                    onClick={() => setMapFilter('mine')}
                  >
                    Мои ({allTerritories.filter((f: any) => f.properties.is_mine).length})
                  </button>
                  <button
                    className={`filter-chip ${mapFilter === 'others' ? 'active' : ''}`}
                    onClick={() => setMapFilter('others')}
                  >
                    Чужие ({allTerritories.filter((f: any) => !f.properties.is_mine).length})
                  </button>
                </div>

                <label className="tracks-toggle">
                  <input
                    type="checkbox"
                    checked={showTracks}
                    onChange={(e) => setShowTracks(e.target.checked)}
                  />
                  <span>Показывать треки на карте</span>
                </label>

                <input
                  type="text"
                  className="search-box"
                  placeholder="Поиск по # или владельцу..."
                  value={territorySearch}
                  onChange={(e) => setTerritorySearch(e.target.value)}
                />
              </div>

              <div className="sidebar-content">
                {/* Selected Territory Card */}
                {selectedTerritoryData && (
                  <div className="card inspector-card">
                    <div className="card-header">
                      <div>
                        <strong>Территория #{selectedTerritoryData.id}</strong>
                        <span className={`badge ${selectedTerritoryData.is_mine ? 'badge-mine' : 'badge-foreign'}`}>
                          {selectedTerritoryData.is_mine ? 'Моя' : 'Чужая'}
                        </span>
                      </div>
                      <button className="btn-close" onClick={handleCloseInspector}>✕</button>
                    </div>
                    <div className="card-row">
                      <span>Владелец</span>
                      <strong>
                        {selectedTerritoryDetail?.owner_display_name ||
                          selectedTerritoryDetail?.owner_username ||
                          selectedTerritoryData.owner_username ||
                          '—'}
                      </strong>
                    </div>
                    <div className="card-row">
                      <span>Площадь</span>
                      <strong>
                        {Math.round(selectedTerritoryData.area_m2).toLocaleString()} м² ({(selectedTerritoryData.area_m2 / 10000).toFixed(2)} га)
                      </strong>
                    </div>
                    <div className="card-row">
                      <span>Трек</span>
                      <strong>#{selectedTerritoryData.track_id}</strong>
                    </div>
                    <div className="card-row">
                      <span>Создана</span>
                      <strong>
                        {new Date(selectedTerritoryDetail?.created_at || selectedTerritoryData.created_at || Date.now()).toLocaleDateString()}
                      </strong>
                    </div>
                  </div>
                )}

                {/* Selected Track Card */}
                {trackSummary && (
                  <div className="card inspector-card">
                    <div className="card-header">
                      <strong>Маршрут #{trackSummary.track_id}</strong>
                      <button className="btn-close" onClick={handleCloseInspector}>✕</button>
                    </div>
                    <div className="card-row">
                      <span>Дистанция</span>
                      <strong>{(trackSummary.distance_m / 1000).toFixed(2)} км</strong>
                    </div>
                    <div className="card-row">
                      <span>Длительность</span>
                      <strong>{Math.round(trackSummary.duration_seconds / 60)} мин</strong>
                    </div>
                    <div className="card-row">
                      <span>Средняя скорость</span>
                      <strong>{trackSummary.average_speed_kmh?.toFixed(1)} км/ч</strong>
                    </div>
                    <div className="card-row">
                      <span>Точек GPS</span>
                      <strong>{trackSummary.points_count}</strong>
                    </div>
                    <button
                      className="btn-primary full-width"
                      style={{ marginTop: '0.75rem' }}
                      onClick={() => handleCreateTerritoryFromTrack(trackSummary.track_id)}
                    >
                      Сформировать территорию
                    </button>
                  </div>
                )}

                {/* Switch between Territories and Tracks list */}
                <div className="segmented-tabs">
                  <button
                    className={sidebarListTab === 'territories' ? 'active' : ''}
                    onClick={() => setSidebarListTab('territories')}
                  >
                    Территории ({filteredTerritories.length})
                  </button>
                  <button
                    className={sidebarListTab === 'tracks' ? 'active' : ''}
                    onClick={() => setSidebarListTab('tracks')}
                  >
                    Маршруты ({tracksList.length})
                  </button>
                </div>

                {sidebarListTab === 'territories' ? (
                  <div className="item-list">
                    {filteredTerritories.map((f: any) => {
                      const p = f.properties;
                      return (
                        <div
                          key={p.id}
                          className={`item-row ${p.id === selectedTerritoryId ? 'selected' : ''}`}
                          onClick={() => handleSelectTerritory(p.id)}
                        >
                          <div>
                            <strong>#{p.id}</strong> — {Math.round(p.area_m2).toLocaleString()} м²
                            {p.owner_username && (
                              <span className="item-sub">
                                {p.owner_display_name || p.owner_username}
                              </span>
                            )}
                          </div>
                          <span className={`badge ${p.is_mine ? 'badge-mine' : 'badge-foreign'}`}>
                            {p.is_mine ? 'Моя' : 'Чужая'}
                          </span>
                        </div>
                      );
                    })}
                    {filteredTerritories.length === 0 && (
                      <div className="empty-state">Территории не найдены</div>
                    )}
                  </div>
                ) : (
                  <div className="item-list">
                    {tracksList.map((f: any) => {
                      const p = f.properties;
                      return (
                        <div
                          key={p.id}
                          className={`item-row ${p.id === selectedTrackId ? 'selected' : ''}`}
                          onClick={() => handleSelectTrack(p.id)}
                        >
                          <strong>Маршрут #{p.id}</strong>
                          <span className="badge badge-neutral">GPS</span>
                        </div>
                      );
                    })}
                    {tracksList.length === 0 && (
                      <div className="empty-state">Маршрутов пока нет</div>
                    )}
                  </div>
                )}
              </div>
            </aside>
          </div>
        )}

        {/* TAB: LEADERBOARD */}
        {currentTab === 'leaderboard' && (
          <div className="page-container">
            <div className="page-header">
              <h2>Рейтинг игроков</h2>
              <div className="leaderboard-tabs">
                <button
                  className={`tab-pill ${leaderboardSort === 'area' ? 'active' : ''}`}
                  onClick={() => setLeaderboardSort('area')}
                >
                  По площади
                </button>
                <button
                  className={`tab-pill ${leaderboardSort === 'captures' ? 'active' : ''}`}
                  onClick={() => setLeaderboardSort('captures')}
                >
                  По захватам
                </button>
                <button
                  className={`tab-pill ${leaderboardSort === 'distance' ? 'active' : ''}`}
                  onClick={() => setLeaderboardSort('distance')}
                >
                  По дистанции
                </button>
              </div>
            </div>

            <div className="table-container">
              <table className="custom-table">
                <thead>
                  <tr>
                    <th style={{ width: 60 }}>#</th>
                    <th>Игрок</th>
                    <th>Уровень</th>
                    <th>Площадь</th>
                    <th>Захваты</th>
                    <th>Территории</th>
                    <th>Дистанция</th>
                  </tr>
                </thead>
                <tbody>
                  {leaderboard.map((item) => {
                    const isMe = item.user_id === currentUser?.id;
                    return (
                      <tr key={item.user_id} className={isMe ? 'highlight-row' : ''}>
                        <td><strong>{item.rank}</strong></td>
                        <td>
                          <strong>{item.display_name || item.username}</strong>
                          {isMe && <span className="badge badge-mine" style={{ marginLeft: '0.5rem' }}>Вы</span>}
                        </td>
                        <td>Ур. {item.level} ({item.xp} XP)</td>
                        <td>{(item.total_area_m2 / 10000).toFixed(2)} га</td>
                        <td>{item.captures_count}</td>
                        <td>{item.territories_count}</td>
                        <td>{(item.total_distance_m / 1000).toFixed(2)} км</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* TAB: PROFILE (Stats + Quick Presets + Events + Achievements) */}
        {currentTab === 'profile' && dashboardData && (
          <div className="page-container">
            {/* Summary Header */}
            <div className="card profile-summary">
              <div className="profile-identity">
                <div className="avatar-circle lg">
                  {(currentUser?.display_name || currentUser?.username || 'U').slice(0, 1).toUpperCase()}
                </div>
                <div>
                  <h2 style={{ margin: 0 }}>{currentUser?.display_name || currentUser?.username}</h2>
                  <div className="text-muted">
                    Уровень {dashboardData.user_stats.level} • {dashboardData.user_stats.title} • Ранг #{dashboardData.user_stats.rank}
                  </div>
                </div>
              </div>
              <div className="xp-box">
                <div className="xp-header">
                  <span>Опыт</span>
                  <strong>{dashboardData.user_stats.xp} / {dashboardData.user_stats.next_level_xp} XP</strong>
                </div>
                <div className="xp-bar-bg">
                  <div
                    className="xp-bar-fill"
                    style={{ width: `${Math.min(100, Math.round(dashboardData.user_stats.xp_progress * 100))}%` }}
                  />
                </div>
              </div>
            </div>

            {/* 4 Key Stats */}
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-label">Территории</div>
                <div className="stat-value">{dashboardData.user_stats.total_territories_count}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Площадь</div>
                <div className="stat-value">{(dashboardData.user_stats.total_area_m2 / 10000).toFixed(2)} га</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Дистанция</div>
                <div className="stat-value">{(dashboardData.user_stats.total_distance_m / 1000).toFixed(2)} км</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Захваты / Потери</div>
                <div className="stat-value">
                  {dashboardData.user_stats.captures_count} / {dashboardData.user_stats.losses_count}
                </div>
              </div>
            </div>

            {/* Quick Routes */}
            {presets.length > 0 && (
              <section>
                <h3 className="section-title">Быстрый запуск маршрута</h3>
                <div className="presets-row">
                  {presets.map((p) => (
                    <button
                      key={p.id}
                      className="btn-secondary"
                      disabled={loading}
                      onClick={() => handleQuickRun(p.id)}
                    >
                      ▶ {p.name}
                    </button>
                  ))}
                </div>
              </section>
            )}

            {/* Events & Achievements */}
            <div className="two-col-grid">
              <section className="card">
                <div className="card-header">
                  <h3 style={{ margin: 0, fontSize: '1rem' }}>События</h3>
                  <label className="tracks-toggle">
                    <input
                      type="checkbox"
                      checked={eventsMineOnly}
                      onChange={(e) => setEventsMineOnly(e.target.checked)}
                    />
                    <span>Только мои</span>
                  </label>
                </div>
                <div className="events-list">
                  {events.slice(0, 10).map((e) => (
                    <div key={e.id} className="event-item">
                      <div className="event-title">{e.title}</div>
                      {e.details && <div className="event-details">{e.details}</div>}
                      <div className="event-time">
                        {e.username} • {new Date(e.created_at).toLocaleString()}
                      </div>
                    </div>
                  ))}
                  {events.length === 0 && <div className="empty-state">Событий пока нет</div>}
                </div>
              </section>

              <section className="card">
                <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem' }}>Достижения</h3>
                <div className="achievements-list">
                  {dashboardData.user_stats.achievements.map((ach) => (
                    <div key={ach.id} className={`achievement-row ${ach.unlocked ? 'unlocked' : ''}`}>
                      <span className="achievement-icon">{ach.icon}</span>
                      <div style={{ flex: 1 }}>
                        <div className="achievement-title">
                          {ach.title}
                          {ach.unlocked && <span className="badge badge-mine" style={{ marginLeft: '0.5rem' }}>Открыто</span>}
                        </div>
                        <div className="achievement-desc">{ach.description}</div>
                      </div>
                      <span className="text-muted" style={{ fontSize: '0.8rem' }}>
                        {Math.round(ach.progress * 100)}%
                      </span>
                    </div>
                  ))}
                </div>
              </section>
            </div>
          </div>
        )}
      </main>

      {/* MODAL: TRACK SIMULATION */}
      {showSimModal && (
        <div className="modal-overlay" onClick={() => setShowSimModal(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>Записать GPS маршрут</h3>
              <button className="btn-close" onClick={() => setShowSimModal(false)}>✕</button>
            </div>

            <div className="form-group">
              <label>Маршрут:</label>
              <select
                className="form-control"
                value={selectedPreset}
                onChange={(e) => setSelectedPreset(e.target.value)}
              >
                {presets.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name} ({p.sport_type === 'running' ? 'Бег' : 'Велосипед'}, {p.points_count} точек)
                  </option>
                ))}
              </select>
            </div>

            <div className="form-group">
              <label className="tracks-toggle">
                <input
                  type="checkbox"
                  checked={autoClaimTerritory}
                  onChange={(e) => setAutoClaimTerritory(e.target.checked)}
                />
                <span>Автоматически создать/захватить территорию</span>
              </label>
            </div>

            <div className="modal-actions">
              <button className="btn-primary" onClick={handleSimulate} disabled={loading}>
                {loading ? 'Обработка...' : 'Запустить'}
              </button>
              <button className="btn-secondary" onClick={() => setShowSimModal(false)}>
                Отмена
              </button>
            </div>
          </div>
        </div>
      )}

      {/* MODAL: AUTH */}
      {showAuthModal && (
        <div className="modal-overlay" onClick={() => setShowAuthModal(false)}>
          <div className="modal-content" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h3>{authMode === 'login' ? 'Вход' : 'Регистрация'}</h3>
              <button className="btn-close" onClick={() => setShowAuthModal(false)}>✕</button>
            </div>

            <form onSubmit={handleAuthSubmit}>
              <div className="form-group">
                <label>Имя пользователя</label>
                <input
                  className="form-control"
                  required
                  value={authForm.username}
                  onChange={(e) => setAuthForm({ ...authForm, username: e.target.value })}
                />
              </div>

              <div className="form-group">
                <label>Пароль</label>
                <input
                  type="password"
                  className="form-control"
                  required
                  value={authForm.password}
                  onChange={(e) => setAuthForm({ ...authForm, password: e.target.value })}
                />
              </div>

              {authMode === 'register' && (
                <>
                  <div className="form-group">
                    <label>Отображаемое имя</label>
                    <input
                      className="form-control"
                      value={authForm.display_name}
                      onChange={(e) => setAuthForm({ ...authForm, display_name: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label>Email (опционально)</label>
                    <input
                      type="email"
                      className="form-control"
                      value={authForm.email}
                      onChange={(e) => setAuthForm({ ...authForm, email: e.target.value })}
                    />
                  </div>
                </>
              )}

              <button type="submit" className="btn-primary full-width" style={{ marginTop: '0.5rem' }}>
                {authMode === 'login' ? 'Войти' : 'Зарегистрироваться'}
              </button>
            </form>

            <div className="auth-switch">
              {authMode === 'login' ? (
                <span>
                  Нет аккаунта?{' '}
                  <a href="#" onClick={(e) => { e.preventDefault(); setAuthMode('register'); }}>
                    Зарегистрироваться
                  </a>
                </span>
              ) : (
                <span>
                  Уже есть аккаунт?{' '}
                  <a href="#" onClick={(e) => { e.preventDefault(); setAuthMode('login'); }}>
                    Войти
                  </a>
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TOAST */}
      {toast && (
        <div className="toast-container">
          <div className={`toast ${toast.type}`}>
            <span>{toast.message}</span>
          </div>
        </div>
      )}
    </>
  );
}
