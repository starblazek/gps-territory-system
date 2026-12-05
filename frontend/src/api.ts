export const API_BASE = 'http://localhost:8000';

export interface UserProfile {
  id: number;
  username: string;
  email?: string | null;
  display_name?: string | null;
  avatar_url?: string | null;
  created_at: string;
}

export interface Achievement {
  id: string;
  title: string;
  description: string;
  icon: string;
  unlocked: boolean;
  progress: number;
  current_value?: number | null;
  target_value?: number | null;
  unit?: string | null;
}

export interface UserStats {
  user_id: number;
  username: string;
  display_name?: string | null;
  avatar_url?: string | null;
  level: number;
  xp: number;
  next_level_xp: number;
  xp_progress: number;
  title: string;
  total_territories_count: number;
  total_area_m2: number;
  total_tracks_count: number;
  total_distance_m: number;
  total_duration_seconds: number;
  captures_count: number;
  losses_count: number;
  rank: number;
  achievements: Achievement[];
}

export interface WorldStats {
  total_players: number;
  total_territories: number;
  total_area_m2: number;
  total_tracks: number;
  total_distance_m: number;
}

export interface GameEventItem {
  id: number;
  user_id: number;
  username?: string | null;
  event_type: string;
  target_user_id?: number | null;
  target_username?: string | null;
  territory_id?: number | null;
  track_id?: number | null;
  area_m2?: number | null;
  title: string;
  details?: string | null;
  created_at: string;
}

export interface LeaderboardItem {
  rank: number;
  user_id: number;
  username: string;
  display_name?: string | null;
  level: number;
  xp: number;
  territories_count: number;
  total_area_m2: number;
  tracks_count: number;
  total_distance_m: number;
  captures_count: number;
}

export interface TerritoryDetail {
  id: number;
  track_id: number;
  area_m2: number;
  owner_id: number;
  owner_username: string;
  owner_display_name: string;
  is_mine: boolean;
  created_at: string;
  sport_type?: string | null;
  track_distance_m?: number | null;
  track_points_count?: number | null;
  events_count: number;
  history: GameEventItem[];
}

export interface DashboardData {
  user_stats: UserStats;
  world_stats: WorldStats;
  recent_events: GameEventItem[];
  recent_tracks: any[];
}

export interface PresetItem {
  id: string;
  name: string;
  sport_type: string;
  points_count: number;
}

export interface TrackValidationItem {
  track_id: number;
  points_count: number;
  segments_count: number;
  total_distance_m: number | null;
  duration_s: number | null;
  max_speed_mps: number | null;
  average_speed_mps: number | null;
  segments_with_issues: number;
  impossible_speed_count: number;
  large_time_gap_count: number;
  low_accuracy_count: number;
}


// Token helper
export const getToken = (): string | null => {
  return localStorage.getItem('territory_token');
};

export const setToken = (token: string): void => {
  localStorage.setItem('territory_token', token);
};

export const clearToken = (): void => {
  localStorage.removeItem('territory_token');
};

export const getAuthHeaders = (): Record<string, string> => {
  const token = getToken();
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  } else {
    // Fallback for anonymous or dev
    headers['X-User'] = 'demo_user';
  }
  return headers;
};

// API calls
export const api = {
  // Auth
  register: async (payload: { username: string; password: string; email?: string; display_name?: string }) => {
    const res = await fetch(`${API_BASE}/auth/register`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Registration failed' }));
      throw new Error(err.detail || 'Registration failed');
    }
    return res.json();
  },

  login: async (payload: { username: string; password: string }) => {
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Login failed' }));
      throw new Error(err.detail || 'Login failed');
    }
    return res.json();
  },

  demoLogin: async (username: string) => {
    const res = await fetch(`${API_BASE}/auth/demo-login/${username}`, {
      method: 'POST',
    });
    if (!res.ok) throw new Error('Demo login failed');
    return res.json();
  },

  getMe: async (): Promise<UserProfile> => {
    const res = await fetch(`${API_BASE}/auth/me`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to get user profile');
    return res.json();
  },

  getUsers: async (): Promise<UserProfile[]> => {
    const res = await fetch(`${API_BASE}/auth/users`);
    if (!res.ok) return [];
    return res.json();
  },

  // Map GeoJSON
  getTracksGeoJSON: async () => {
    const res = await fetch(`${API_BASE}/geojson/tracks`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch tracks');
    return res.json();
  },

  getTerritoriesGeoJSON: async () => {
    const res = await fetch(`${API_BASE}/geojson/territories`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch territories');
    return res.json();
  },

  // Track actions
  getTrackSummary: async (trackId: number) => {
    const res = await fetch(`${API_BASE}/tracks/${trackId}/summary`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch track summary');
    return res.json();
  },

  getTrackValidation: async (trackId: number): Promise<TrackValidationItem> => {
    const res = await fetch(`${API_BASE}/tracks/${trackId}/validation`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch validation');
    return res.json();
  },

  createTerritoryFromTrack: async (trackId: number) => {
    const res = await fetch(`${API_BASE}/tracks/${trackId}/territory`, {
      method: 'POST',
      headers: getAuthHeaders(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Failed to create territory' }));
      throw new Error(err.detail || 'Failed to create territory');
    }
    return res.json();
  },

  getPresets: async (): Promise<PresetItem[]> => {
    const res = await fetch(`${API_BASE}/tracks/presets/list`);
    if (!res.ok) return [];
    return res.json();
  },

  simulateTrack: async (payload: { preset: string; sport_type?: string; create_territory_auto: boolean }) => {
    const res = await fetch(`${API_BASE}/tracks/simulate`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Simulation failed' }));
      throw new Error(err.detail || 'Simulation failed');
    }
    return res.json();
  },

  uploadTrack: async (payload: { sport_type: string; points: { latitude: number; longitude: number }[]; create_territory_auto: boolean }) => {
    const res = await fetch(`${API_BASE}/tracks/upload`, {
      method: 'POST',
      headers: getAuthHeaders(),
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Track upload failed' }));
      throw new Error(err.detail || 'Track upload failed');
    }
    return res.json();
  },

  // Analysis
  analyzeIntersection: async (idA: number, idB: number) => {
    const res = await fetch(`${API_BASE}/territories/${idA}/intersection/${idB}`, {
      headers: getAuthHeaders(),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Analysis failed' }));
      throw new Error(err.detail || 'Analysis failed');
    }
    return res.json();
  },

  // Territory details & history
  getTerritoryDetails: async (id: number): Promise<TerritoryDetail> => {
    const res = await fetch(`${API_BASE}/territories/${id}/details`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Не удалось загрузить историю территории');
    return res.json();
  },

  // Stats
  getDashboard: async (): Promise<DashboardData> => {
    const res = await fetch(`${API_BASE}/stats/dashboard`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch dashboard');
    return res.json();
  },

  getLeaderboard: async (sortBy: 'area' | 'captures' | 'distance' = 'area'): Promise<LeaderboardItem[]> => {
    const res = await fetch(`${API_BASE}/stats/leaderboard?sort_by=${sortBy}`);
    if (!res.ok) throw new Error('Failed to fetch leaderboard');
    return res.json();
  },

  getUserStats: async (): Promise<UserStats> => {
    const res = await fetch(`${API_BASE}/stats/user`, { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch user stats');
    return res.json();
  },

  // Events
  getEvents: async (mineOnly = false, eventType?: string): Promise<GameEventItem[]> => {
    const url = new URL(`${API_BASE}/events`);
    if (mineOnly) url.searchParams.set('mine_only', 'true');
    if (eventType) url.searchParams.set('event_type', eventType);
    const res = await fetch(url.toString(), { headers: getAuthHeaders() });
    if (!res.ok) throw new Error('Failed to fetch events');
    return res.json();
  },
};
