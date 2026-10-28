import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { AttributionControl, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet';
import { Box, Card, Group, Stack, Text, ThemeIcon } from '@mantine/core';
import { IconWifiOff } from '@tabler/icons-react';
import { markerSvg, MARKER_COLORS, type MarkerKind } from './markers';

export interface MapMarker {
  id: string;
  lat: number;
  lon: number;
  kind: MarkerKind;
  label: string;
  /** Цвет заливки (по умолчанию — по типу маркера). */
  color?: string;
  /** Номер остановки маршрута (для kind = 'stop'). */
  number?: number;
  popup?: ReactNode;
}

export interface MapLine {
  id: string;
  positions: [number, number][];
  color: string;
  label?: string;
  dashed?: boolean;
}

const TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
const ATTRIBUTION = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">участники OpenStreetMap</a>';

const iconCache = new Map<string, L.DivIcon>();
function iconFor(kind: MarkerKind, color: string, number?: number): L.DivIcon {
  const key = `${kind}|${color}|${number ?? ''}`;
  let icon = iconCache.get(key);
  if (!icon) {
    icon = L.divIcon({
      html: markerSvg(kind, color, number),
      className: 'tp-marker',
      iconSize: [32, 42],
      iconAnchor: [16, 40],
      popupAnchor: [0, -36],
      tooltipAnchor: [12, -24],
    });
    iconCache.set(key, icon);
  }
  return icon;
}

function FitBounds({ points, fitKey }: { points: [number, number][]; fitKey: string }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) map.setView(points[0], 13);
    else map.fitBounds(L.latLngBounds(points), { padding: [36, 36], maxZoom: 15 });
    // Подгонка только при смене набора точек, а не при каждом рендере.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fitKey, map]);
  return null;
}

function useOnline(): boolean {
  const [online, setOnline] = useState(() => (typeof navigator === 'undefined' ? true : navigator.onLine));
  useEffect(() => {
    const on = () => setOnline(true);
    const off = () => setOnline(false);
    window.addEventListener('online', on);
    window.addEventListener('offline', off);
    return () => {
      window.removeEventListener('online', on);
      window.removeEventListener('offline', off);
    };
  }, []);
  return online;
}

export function OfflineStub({ height }: { height: number }) {
  return (
    <Card withBorder shadow="none" h={height} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
      <Stack align="center" gap="xs" ta="center">
        <ThemeIcon size={52} radius="xl" color="ink" variant="light">
          <IconWifiOff size={28} />
        </ThemeIcon>
        <Text fw={700}>Карта недоступна без подключения к интернету</Text>
        <Text fz="sm" c="dimmed" maw={420}>
          Подложка карты загружается из OpenStreetMap. Остальные данные страницы работают и без неё.
        </Text>
      </Stack>
    </Card>
  );
}

/** Карта OpenStreetMap с собственными маркерами и линиями; без интернета — заглушка. */
export function MapView({
  markers,
  lines = [],
  height = 420,
  legend,
}: {
  markers: MapMarker[];
  lines?: MapLine[];
  height?: number;
  legend?: ReactNode;
}) {
  const online = useOnline();
  const tiles = useRef({ ok: 0, failed: 0 });
  const [tilesFailed, setTilesFailed] = useState(false);

  const points = useMemo<[number, number][]>(
    () => [...markers.map((m) => [m.lat, m.lon] as [number, number]), ...lines.flatMap((l) => l.positions)],
    [markers, lines],
  );
  const fitKey = useMemo(() => markers.map((m) => m.id).join(',') + '|' + lines.map((l) => l.id).join(','), [markers, lines]);

  if (!online || tilesFailed) return <OfflineStub height={height} />;

  const center: [number, number] = points[0] ?? [53.9, 27.56];

  return (
    <Stack gap="xs">
      {/* Отдельный контекст наложения: панели Leaflet (z-index 400+) не перекрывают липкую шапку. */}
      <Box h={height} style={{ position: 'relative', zIndex: 0, isolation: 'isolate', borderRadius: 12, overflow: 'hidden', border: '1px solid var(--c-border)' }}>
        <MapContainer center={center} zoom={5} style={{ height: '100%', width: '100%' }} attributionControl={false} scrollWheelZoom={false}>
          <AttributionControl prefix={false} />
          <TileLayer
            url={TILE_URL}
            attribution={ATTRIBUTION}
            eventHandlers={{
              tileload: () => {
                tiles.current.ok += 1;
              },
              tileerror: () => {
                tiles.current.failed += 1;
                if (tiles.current.ok === 0 && tiles.current.failed >= 4) setTilesFailed(true);
              },
            }}
          />
          <FitBounds points={points} fitKey={fitKey} />
          {lines.map((l) => (
            <Polyline
              key={l.id}
              positions={l.positions}
              pathOptions={{ color: l.color, weight: 4, opacity: 0.9, dashArray: l.dashed ? '6 8' : undefined }}
            >
              {l.label && <Tooltip sticky>{l.label}</Tooltip>}
            </Polyline>
          ))}
          {markers.map((m) => (
            <Marker
              key={m.id}
              position={[m.lat, m.lon]}
              icon={iconFor(m.kind, m.color ?? (m.kind === 'stop' ? '#2a78d6' : MARKER_COLORS[m.kind]), m.number)}
              title={m.label}
              alt={m.label}
            >
              <Tooltip direction="top">{m.label}</Tooltip>
              {m.popup && <Popup>{m.popup}</Popup>}
            </Marker>
          ))}
        </MapContainer>
      </Box>
      {legend && (
        <Group gap="md" role="list" aria-label="Легенда карты">
          {legend}
        </Group>
      )}
    </Stack>
  );
}

/** Элемент легенды: значок маркера + подпись. */
export function LegendItem({ kind, color, label }: { kind: MarkerKind; color?: string; label: string }) {
  const fill = color ?? (kind === 'stop' ? '#2a78d6' : MARKER_COLORS[kind]);
  return (
    <Group gap={6} wrap="nowrap" role="listitem">
      <span
        style={{ display: 'inline-block', width: 18, height: 24 }}
        // Значок — та же SVG-разметка, что и на карте (собственная, без пользовательских данных).
        dangerouslySetInnerHTML={{ __html: markerSvg(kind, fill, kind === 'stop' ? 1 : undefined).replace('width="32" height="42"', 'width="18" height="24"') }}
      />
      <Text fz="sm" c="dimmed">
        {label}
      </Text>
    </Group>
  );
}

/** Элемент легенды для линии маршрута. */
export function LegendLine({ color, label }: { color: string; label: string }) {
  return (
    <Group gap={6} wrap="nowrap" role="listitem">
      <Box w={22} h={4} style={{ background: color, borderRadius: 2 }} />
      <Text fz="sm" c="dimmed">
        {label}
      </Text>
    </Group>
  );
}
