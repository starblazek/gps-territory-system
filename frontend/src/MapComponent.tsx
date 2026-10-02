import { useEffect, useMemo } from 'react';
import { GeoJSON, MapContainer, TileLayer, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';

delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
});

interface MapComponentProps {
  tracksGeoJSON: any;
  territoriesGeoJSON: any;
  selectedTrackId: number | null;
  selectedTerritoryId: number | null;
  onSelectTrack: (id: number) => void;
  onSelectTerritory: (id: number) => void;
}

const selectedFeatureCollection = (collection: any, selectedId: number | null) => {
  if (selectedId === null || !collection?.features) {
    return null;
  }

  const feature = collection.features.find((item: any) => item.properties?.id === selectedId);

  return feature ? { type: 'FeatureCollection' as const, features: [feature] } : null;
};

const BoundsUpdater = ({ data }: { data: any }) => {
  const map = useMap();

  useEffect(() => {
    if (!data?.features?.length) {
      return;
    }

    const bounds = L.geoJSON(data).getBounds();
    if (bounds.isValid()) {
      map.fitBounds(bounds, { padding: [50, 50] });
    }
  }, [data, map]);

  return null;
};

export default function MapComponent({
  tracksGeoJSON,
  territoriesGeoJSON,
  selectedTrackId,
  selectedTerritoryId,
  onSelectTrack,
  onSelectTerritory,
}: MapComponentProps) {
  const selectedTrack = useMemo(
    () => selectedFeatureCollection(tracksGeoJSON, selectedTrackId),
    [tracksGeoJSON, selectedTrackId],
  );
  const selectedTerritory = useMemo(
    () => selectedFeatureCollection(territoriesGeoJSON, selectedTerritoryId),
    [territoriesGeoJSON, selectedTerritoryId],
  );
  const selectedGeometry = selectedTrack ?? selectedTerritory;

  return (
    <MapContainer center={[55.751244, 37.618423]} zoom={13} style={{ height: '100%', width: '100%' }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />

      {selectedTrack && (
        <GeoJSON
          key={`track-${selectedTrackId}`}
          data={selectedTrack}
          style={{ color: '#ff0000', weight: 5, opacity: 0.8 }}
          onEachFeature={(feature, layer) => layer.on('click', () => onSelectTrack(feature.properties.id))}
        />
      )}

      {territoriesGeoJSON && (
        <GeoJSON
          key={`territories-${selectedTerritoryId}`}
          data={territoriesGeoJSON}
          style={(feature) => {
            const isSelected = feature?.properties?.id === selectedTerritoryId;
            const isMine = feature?.properties?.is_mine;
            return {
              color: isMine ? '#2196f3' : '#f44336',
              weight: isSelected ? 4 : 2,
              fillColor: isMine ? '#2196f3' : '#f44336',
              fillOpacity: isSelected ? 0.6 : 0.2
            };
          }}
          onEachFeature={(feature, layer) => layer.on('click', () => onSelectTerritory(feature.properties.id))}
        />
      )}

      <BoundsUpdater data={selectedGeometry} />
    </MapContainer>
  );
}
