import { useEffect, useMemo, useState } from 'react';
import { GeoJSON, MapContainer, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';

// Fix leaflet icon urls in bundler
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
});

if (L.Control && (L.Control as any).Attribution) {
  (L.Control as any).Attribution.prototype.options.prefix = false;
}

interface MapComponentProps {
  tracksGeoJSON: any;
  territoriesGeoJSON: any;
  selectedTrackId: number | null;
  selectedTerritoryId: number | null;
  filterMode?: 'all' | 'mine' | 'others';
  showTracks?: boolean;
  onSelectTrack: (id: number) => void;
  onSelectTerritory: (id: number) => void;
}

const BoundsUpdater = ({ data }: { data: any }) => {
  const map = useMap();

  useEffect(() => {
    if (!data?.features?.length) return;
    try {
      const bounds = L.geoJSON(data).getBounds();
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [50, 50], maxZoom: 15 });
      }
    } catch (e) {
      console.warn('Could not fit bounds', e);
    }
  }, [data, map]);

  return null;
};

export default function MapComponent({
  tracksGeoJSON,
  territoriesGeoJSON,
  selectedTrackId,
  selectedTerritoryId,
  filterMode = 'all',
  showTracks = true,
  onSelectTrack,
  onSelectTerritory,
}: MapComponentProps) {
  const [basemap, setBasemap] = useState<'streets' | 'dark' | 'satellite'>('streets');

  const filteredTerritories = useMemo(() => {
    if (!territoriesGeoJSON?.features) return null;
    if (filterMode === 'all') return territoriesGeoJSON;

    return {
      type: 'FeatureCollection',
      features: territoriesGeoJSON.features.filter((f: any) =>
        filterMode === 'mine' ? f.properties?.is_mine : !f.properties?.is_mine
      ),
    };
  }, [territoriesGeoJSON, filterMode]);

  const selectedFeatureData = useMemo(() => {
    if (selectedTrackId && tracksGeoJSON?.features) {
      const feat = tracksGeoJSON.features.find((f: any) => f.properties?.id === selectedTrackId);
      if (feat) return { type: 'FeatureCollection', features: [feat] };
    }
    if (selectedTerritoryId && territoriesGeoJSON?.features) {
      const feat = territoriesGeoJSON.features.find((f: any) => f.properties?.id === selectedTerritoryId);
      if (feat) return { type: 'FeatureCollection', features: [feat] };
    }
    return null;
  }, [selectedTrackId, selectedTerritoryId, tracksGeoJSON, territoriesGeoJSON]);

  return (
    <div style={{ position: 'relative', width: '100%', height: '100%' }}>
      <MapContainer
        center={[51.768199, 55.096955]}
        zoom={13}
        attributionControl={false}
        style={{ height: '100%', width: '100%', background: '#0f172a' }}
      >
        {basemap === 'streets' && (
          <TileLayer
            attribution='&copy; OpenStreetMap'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            maxZoom={19}
          />
        )}
        {basemap === 'dark' && (
          <TileLayer
            attribution='&copy; OpenStreetMap'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            className="dark-tactical-tiles"
            maxZoom={19}
          />
        )}
        {basemap === 'satellite' && (
          <TileLayer
            attribution='&copy; Esri World Imagery'
            url="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
            maxZoom={19}
          />
        )}

        {showTracks && tracksGeoJSON && (
          <GeoJSON
            key={`tracks-${tracksGeoJSON.features?.length}-${selectedTrackId}`}
            data={tracksGeoJSON}
            style={(feature) => {
              const isSelected = feature?.properties?.id === selectedTrackId;
              return {
                color: isSelected ? '#38bdf8' : '#a855f7',
                weight: isSelected ? 5 : 3,
                opacity: isSelected ? 1 : 0.75,
                dashArray: isSelected ? undefined : '5, 5',
              };
            }}
            onEachFeature={(feature, layer) => {
              layer.on('click', () => onSelectTrack(feature.properties.id));
              layer.bindTooltip(`Трек #${feature.properties.id}`, {
                sticky: true,
                className: 'map-tooltip',
              });
            }}
          />
        )}

        {filteredTerritories && (
          <GeoJSON
            key={`terr-${filteredTerritories.features?.length}-${selectedTerritoryId}-${filterMode}-${basemap}`}
            data={filteredTerritories}
            style={(feature) => {
              const isSelected = feature?.properties?.id === selectedTerritoryId;
              const isMine = feature?.properties?.is_mine;

              if (isSelected) {
                return {
                  color: '#fbbf24',
                  weight: 3.5,
                  fillColor: '#f59e0b',
                  fillOpacity: 0.6,
                };
              }

              return {
                color: isMine ? '#0284c7' : '#dc2626',
                weight: 2,
                fillColor: isMine ? '#38bdf8' : '#f87171',
                fillOpacity: isMine ? 0.35 : 0.3,
              };
            }}
            onEachFeature={(feature, layer) => {
              const p = feature.properties;
              const areaHa = (p.area_m2 / 10000).toFixed(2);
              const isMine = p.is_mine;

              layer.on('click', () => onSelectTerritory(p.id));
              layer.bindTooltip(
                `#${p.id} • ${areaHa} га (${isMine ? 'Ваша' : p.owner_display_name || p.owner_username || 'Чужая'})`,
                { sticky: true, className: 'map-tooltip' }
              );
            }}
          />
        )}

        <BoundsUpdater data={selectedFeatureData} />
      </MapContainer>

      {/* Compact Basemap Switcher */}
      <div className="map-basemap-switcher">
        <button
          className={`basemap-btn ${basemap === 'streets' ? 'active' : ''}`}
          onClick={() => setBasemap('streets')}
        >
          Схема
        </button>
        <button
          className={`basemap-btn ${basemap === 'dark' ? 'active' : ''}`}
          onClick={() => setBasemap('dark')}
        >
          Тёмная
        </button>
        <button
          className={`basemap-btn ${basemap === 'satellite' ? 'active' : ''}`}
          onClick={() => setBasemap('satellite')}
        >
          Спутник
        </button>
      </div>

      {/* Minimal Legend */}
      <div className="map-legend">
        <span className="legend-item">
          <span className="legend-dot legend-mine"></span> Моя
        </span>
        <span className="legend-item">
          <span className="legend-dot legend-foreign"></span> Чужая
        </span>
        <span className="legend-item">
          <span className="legend-line"></span> Трек
        </span>
      </div>
    </div>
  );
}
