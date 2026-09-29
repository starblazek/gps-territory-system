import { useEffect, useRef } from 'react';
import { MapContainer, TileLayer, GeoJSON, useMap } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';

// Fix Leaflet's default icon path issues with bundlers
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

const BoundsUpdater = ({ tracksGeoJSON, territoriesGeoJSON }: { tracksGeoJSON: any, territoriesGeoJSON: any }) => {
  const map = useMap();
  const initialized = useRef(false);

  useEffect(() => {
    if (initialized.current) return;
    
    const features = [];
    if (tracksGeoJSON?.features) features.push(...tracksGeoJSON.features);
    if (territoriesGeoJSON?.features) features.push(...territoriesGeoJSON.features);
    
    if (features.length > 0) {
      const geojsonLayer = L.geoJSON(features);
      const bounds = geojsonLayer.getBounds();
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [50, 50] });
        initialized.current = true;
      }
    }
  }, [tracksGeoJSON, territoriesGeoJSON, map]);
  
  return null;
};

export default function MapComponent({
  tracksGeoJSON,
  territoriesGeoJSON,
  selectedTrackId,
  selectedTerritoryId,
  onSelectTrack,
  onSelectTerritory
}: MapComponentProps) {
  
  const trackStyle = (feature: any) => {
    const isSelected = feature.properties.id === selectedTrackId;
    return {
      color: isSelected ? '#ff0000' : '#3388ff',
      weight: isSelected ? 5 : 3,
      opacity: 0.8
    };
  };
  
  const territoryStyle = (feature: any) => {
    const isSelected = feature.properties.id === selectedTerritoryId;
    return {
      color: isSelected ? '#ff8800' : '#28a745',
      weight: 2,
      fillColor: isSelected ? '#ff8800' : '#28a745',
      fillOpacity: 0.4
    };
  };

  const onEachTrack = (feature: any, layer: any) => {
    layer.on({
      click: () => onSelectTrack(feature.properties.id)
    });
  };

  const onEachTerritory = (feature: any, layer: any) => {
    layer.on({
      click: () => onSelectTerritory(feature.properties.id)
    });
  };

  return (
    <MapContainer center={[55.751244, 37.618423]} zoom={13} style={{ height: '100%', width: '100%' }}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      
      {tracksGeoJSON && (
        <GeoJSON 
          key={`tracks-${selectedTrackId}`}
          data={tracksGeoJSON} 
          style={trackStyle}
          onEachFeature={onEachTrack}
        />
      )}
      
      {territoriesGeoJSON && (
        <GeoJSON 
          key={`territories-${selectedTerritoryId}`}
          data={territoriesGeoJSON} 
          style={territoryStyle}
          onEachFeature={onEachTerritory}
        />
      )}
      
      <BoundsUpdater tracksGeoJSON={tracksGeoJSON} territoriesGeoJSON={territoriesGeoJSON} />
    </MapContainer>
  );
}
