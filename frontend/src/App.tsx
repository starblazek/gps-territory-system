import { useState, useEffect } from 'react';
import MapComponent from './MapComponent';

const API_BASE = 'http://localhost:8000';
const TRACKS_PER_PAGE = 20;

function App() {
  const [tracksGeoJSON, setTracksGeoJSON] = useState<any>(null);
  const [territoriesGeoJSON, setTerritoriesGeoJSON] = useState<any>(null);
  
  const [selectedTrackId, setSelectedTrackId] = useState<number | null>(null);
  const [selectedTerritoryId, setSelectedTerritoryId] = useState<number | null>(null);
  
  const [trackSummary, setTrackSummary] = useState<any>(null);
  const [selectedTerritoryData, setSelectedTerritoryData] = useState<any>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [currentTrackPage, setCurrentTrackPage] = useState<number>(1);

  // Edge case: if tracksGeoJSON changes and current page exceeds total pages, clamp it.
  useEffect(() => {
    const total = tracksGeoJSON?.features?.length ?? 0;
    if (total === 0) return;
    const totalPages = Math.ceil(total / TRACKS_PER_PAGE);
    if (currentTrackPage > totalPages) {
      setCurrentTrackPage(totalPages);
    }
  }, [tracksGeoJSON]); // intentionally omitting currentTrackPage to avoid loop

  const headers = { "X-User": "default_runner" };

  useEffect(() => {
    setLoading(true);
    setError(null);

    Promise.all([
      fetch(`${API_BASE}/geojson/tracks`, { headers }).then(res => {
        if (!res.ok) throw new Error(`Tracks: ${res.status} ${res.statusText}`);
        return res.json();
      }),
      fetch(`${API_BASE}/geojson/territories`, { headers }).then(res => {
        if (!res.ok) throw new Error(`Territories: ${res.status} ${res.statusText}`);
        return res.json();
      }),
    ])
      .then(([tracksData, territoriesData]) => {
        setTracksGeoJSON(tracksData);
        setTerritoriesGeoJSON(territoriesData);
      })
      .catch(err => {
        console.error('Failed to load map data:', err);
        setError('Не удалось загрузить данные. Проверьте, запущен ли сервер.');
      })
      .finally(() => {
        setLoading(false);
      });
  }, []);

  useEffect(() => {
    if (selectedTrackId) {
      fetch(`${API_BASE}/tracks/${selectedTrackId}/summary`, { headers })
        .then(res => {
          if (!res.ok) throw new Error("Failed to fetch track summary");
          return res.json();
        })
        .then(data => setTrackSummary(data))
        .catch(err => console.error("Error fetching track summary:", err));
    } else {
      setTrackSummary(null);
    }
  }, [selectedTrackId]);

  useEffect(() => {
    if (selectedTerritoryId && territoriesGeoJSON) {
      const feature = territoriesGeoJSON.features?.find((f: any) => f.properties.id === selectedTerritoryId);
      if (feature) {
        setSelectedTerritoryData(feature.properties);
      }
    } else {
      setSelectedTerritoryData(null);
    }
  }, [selectedTerritoryId, territoriesGeoJSON]);

  const handleSelectTrack = (id: number) => {
    setSelectedTrackId(id);
    setSelectedTerritoryId(null);
  };

  const handleSelectTerritory = (id: number) => {
    setSelectedTerritoryId(id);
    setSelectedTrackId(null);
  };

  // Derived pagination values (not state — recomputed on every render)
  const allTracks = tracksGeoJSON?.features ?? [];
  const totalTrackPages = Math.max(1, Math.ceil(allTracks.length / TRACKS_PER_PAGE));
  const visibleTracks = allTracks.slice(
    (currentTrackPage - 1) * TRACKS_PER_PAGE,
    currentTrackPage * TRACKS_PER_PAGE,
  );

  return (
    <>
      <header className="header">
        GPS Territory System
      </header>
      <main className="main-content">
        <div className="map-container">
          <MapComponent 
            tracksGeoJSON={tracksGeoJSON}
            territoriesGeoJSON={territoriesGeoJSON}
            selectedTrackId={selectedTrackId}
            selectedTerritoryId={selectedTerritoryId}
            onSelectTrack={handleSelectTrack}
            onSelectTerritory={handleSelectTerritory}
          />
        </div>
        <aside className="sidebar">
          {loading && (
            <div className="status-message">
              Загрузка данных...
            </div>
          )}

          {!loading && error && (
            <div className="status-message status-message--error">
              <strong>Ошибка</strong>
              <p>{error}</p>
            </div>
          )}

          {!loading && !error && (
            <>
              <div className="list-section">
                <h3>Tracks</h3>
                {allTracks.length === 0 ? (
                  <div className="status-message">Треки отсутствуют</div>
                ) : (
                  <>
                    {visibleTracks.map((f: any) => (
                      <div
                        key={f.properties.id}
                        className={`list-item ${selectedTrackId === f.properties.id ? 'selected' : ''}`}
                        onClick={() => handleSelectTrack(f.properties.id)}
                      >
                        Track #{f.properties.id}
                      </div>
                    ))}
                    {totalTrackPages > 1 && (
                      <div className="pagination">
                        <button
                          className="pagination__btn"
                          onClick={() => setCurrentTrackPage(p => p - 1)}
                          disabled={currentTrackPage === 1}
                        >←</button>
                        <span className="pagination__info">
                          {currentTrackPage} / {totalTrackPages}
                        </span>
                        <button
                          className="pagination__btn"
                          onClick={() => setCurrentTrackPage(p => p + 1)}
                          disabled={currentTrackPage === totalTrackPages}
                        >→</button>
                      </div>
                    )}
                  </>
                )}
              </div>

              <div className="list-section">
                <h3>Territories</h3>
                {(!territoriesGeoJSON?.features || territoriesGeoJSON.features.length === 0) ? (
                  <div className="status-message">Территории отсутствуют</div>
                ) : (
                  territoriesGeoJSON.features.map((f: any) => (
                    <div
                      key={f.properties.id}
                      className={`list-item ${selectedTerritoryId === f.properties.id ? 'selected' : ''}`}
                      onClick={() => handleSelectTerritory(f.properties.id)}
                    >
                      Территория #{f.properties.id} {f.properties.is_mine ? '— Моя' : '— Чужая'}
                    </div>
                  ))
                )}
              </div>

              {trackSummary && (
                <div className="details-card">
                  <h4>Track Summary</h4>
                  <p><strong>ID:</strong> {trackSummary.track_id}</p>
                  <p><strong>Distance:</strong> {trackSummary.distance_m?.toFixed(2)} m</p>
                  <p><strong>Duration:</strong> {trackSummary.duration_seconds} s</p>
                  <p><strong>Avg Speed:</strong> {trackSummary.average_speed_kmh?.toFixed(2)} km/h</p>
                  <p><strong>Points:</strong> {trackSummary.points_count}</p>
                </div>
              )}

              {selectedTerritoryData && (
                <div className="details-card">
                  <h4>Territory Details</h4>
                  <p><strong>ID:</strong> {selectedTerritoryData.id}</p>
                  <p><strong>Track ID:</strong> {selectedTerritoryData.track_id}</p>
                  <p><strong>Area:</strong> {selectedTerritoryData.area_m2?.toFixed(2)} m²</p>
                </div>
              )}
            </>
          )}
        </aside>
      </main>
    </>
  );
}

export default App;
