import { useEffect, useMemo, useState } from 'react'
import L from 'leaflet'
import { MapContainer, Marker, Polygon, TileLayer, Tooltip, useMap, useMapEvents } from 'react-leaflet'
import { CAMPUS_EXTENT, CAMPUS_OUTLINE } from '../campusOutline.js'

const CAMPUS_CENTER = [24.9690, 121.1925]
// Panning and zoom-out stop at the campus boundary (OSM relation 「國立中央大學」), with a small margin.
const CAMPUS_BOUNDS = L.latLngBounds(CAMPUS_EXTENT).pad(0.06)
// Everything outside the campus is greyed out: a large rectangle with the campus cut out as holes.
const OUTSIDE_MASK = [
  [
    [24.90, 121.10],
    [24.90, 121.30],
    [25.04, 121.30],
    [25.04, 121.10],
  ],
  ...CAMPUS_OUTLINE,
]
const LABEL_ZOOM = 18 // below this, only highlighted buildings keep a permanent label

export const CATEGORY_COLORS = {
  教學: '#64748b',
  行政: '#7c3aed',
  學習: '#0891b2',
  運動: '#16a34a',
  生活: '#ea580c',
  宿舍: '#db2777',
  活動: '#ca8a04',
  研究: '#475569',
  地標: '#0f766e',
  交通: '#2563eb',
}

const iconCache = new Map()
function pinIcon(kind, color) {
  const key = `${kind}-${color}`
  if (!iconCache.has(key)) {
    iconCache.set(
      key,
      L.divIcon({
        className: '',
        html: `<div class="ncu-pin ${kind}" style="${kind ? '' : `background:${color}`}"></div>`,
        iconSize: [28, 28],
        iconAnchor: [14, 28],
        tooltipAnchor: [0, -26],
      }),
    )
  }
  return iconCache.get(key)
}

// Moves the map whenever the AI (or the user) focuses on buildings.
function MapController({ focus }) {
  const map = useMap()
  useEffect(() => {
    if (!focus || focus.points.length === 0) return
    if (focus.points.length === 1) {
      // On desktop the building card covers the right side of the map, so shift
      // the view right and keep the marker in the visible left part.
      const zoom = 18
      const shiftPx = window.innerWidth >= 768 ? Math.min(200, map.getSize().x / 4) : 0
      const target = map.unproject(map.project(focus.points[0], zoom).add([shiftPx, 0]), zoom)
      map.flyTo(target, zoom, { duration: 0.8 })
    } else {
      map.flyToBounds(L.latLngBounds(focus.points), { padding: [60, 60], duration: 0.8, maxZoom: 18 })
    }
  }, [focus, map])
  return null
}

// Never let the view zoom out past the whole campus, on any screen size.
function CampusLimit() {
  const map = useMap()
  useEffect(() => {
    const apply = () => {
      const minZoom = map.getBoundsZoom(CAMPUS_BOUNDS)
      map.setMinZoom(minZoom)
      if (map.getZoom() < minZoom) map.setZoom(minZoom)
    }
    apply()
    map.on('resize', apply)
    return () => map.off('resize', apply)
  }, [map])
  return null
}

function ZoomWatcher({ onZoom }) {
  const map = useMapEvents({ zoomend: () => onZoom(map.getZoom()) })
  return null
}

export default function MapView({ buildings, highlightedIds, selectedId, focus, onSelect }) {
  const highlighted = useMemo(() => new Set(highlightedIds), [highlightedIds])
  const [zoom, setZoom] = useState(16)
  const [hidden, setHidden] = useState(() => new Set())

  const categories = useMemo(() => [...new Set(buildings.map((b) => b.category).filter(Boolean))], [buildings])
  const toggle = (c) =>
    setHidden((prev) => {
      const next = new Set(prev)
      next.has(c) ? next.delete(c) : next.add(c)
      return next
    })

  return (
    <div className="relative h-full w-full">
      <MapContainer
        center={CAMPUS_CENTER}
        zoom={16}
        className="h-full w-full"
        zoomControl={false}
        maxBounds={CAMPUS_BOUNDS}
        maxBoundsViscosity={1.0}
        zoomSnap={0.25}
        zoomDelta={0.5}
      >
        <Polygon
          positions={OUTSIDE_MASK}
          interactive={false}
          pathOptions={{ stroke: false, fillColor: '#334155', fillOpacity: 0.45 }}
        />
        <Polygon
          positions={CAMPUS_OUTLINE}
          interactive={false}
          pathOptions={{ color: '#1e3a8a', weight: 2, opacity: 0.7, fill: false }}
        />
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          maxZoom={19}
        />
        {buildings.map((b) => {
          const isSel = b.building_id === selectedId
          const isHi = highlighted.has(b.building_id)
          // AI-highlighted / selected buildings stay visible even if their category is filtered out.
          if (hidden.has(b.category) && !isSel && !isHi) return null
          const kind = isSel ? 'selected' : isHi ? 'highlight' : ''
          const permanent = isSel || isHi || zoom >= LABEL_ZOOM
          return (
            <Marker
              key={`${b.building_id}-${kind}-${permanent}`}
              position={[b.lat, b.lng]}
              icon={pinIcon(kind, CATEGORY_COLORS[b.category] ?? '#64748b')}
              eventHandlers={{ click: () => onSelect(b.building_id) }}
              zIndexOffset={isSel ? 1000 : isHi ? 500 : 0}
            >
              <Tooltip permanent={permanent} direction="top" className="ncu-label">
                {b.code ? `${b.code}｜${b.name}` : b.name}
              </Tooltip>
            </Marker>
          )
        })}
        <CampusLimit />
        <MapController focus={focus} />
        <ZoomWatcher onZoom={setZoom} />
      </MapContainer>

      <div className="pointer-events-none absolute left-2 top-2 z-[1000] flex max-w-[calc(100%-1rem)] flex-wrap gap-1">
        {categories.map((c) => (
          <button
            key={c}
            onClick={() => toggle(c)}
            className={`pointer-events-auto flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium shadow ${
              hidden.has(c) ? 'bg-white/70 text-slate-400 line-through' : 'bg-white text-slate-700'
            }`}
            aria-pressed={!hidden.has(c)}
          >
            <span className="inline-block h-2 w-2 rounded-full" style={{ background: CATEGORY_COLORS[c] ?? '#64748b' }} />
            {c}
          </button>
        ))}
      </div>
    </div>
  )
}
