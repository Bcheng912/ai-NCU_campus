import { useCallback, useEffect, useMemo, useState } from 'react'
import { getBuildings, sendChat } from './api.js'
import { SITE_NAME, SITE_TAGLINE } from './siteConfig.js'
import BuildingCard from './components/BuildingCard.jsx'
import ChatPanel from './components/ChatPanel.jsx'
import MapView from './components/MapView.jsx'

let nextId = 1
const MAX_HISTORY_MESSAGES = 20

// Quick finders: highlight every place whose name or in-building offices/shops match.
const AMENITIES = [
  { label: '便利商店', re: /統一超商|全家|7-11|便利商店/ },
  { label: 'ATM／郵局', re: /ATM|郵局|銀行/ },
  { label: '吃飯', re: /餐廳|餐|早午餐|料理|小館|鬆餅|咖啡|飲料|蛋餅/ },
  { label: '影印', re: /影印|列印|輸出/ },
  { label: '自習', re: /K書|自習|圖書館|圖書資料館/ },
  { label: '保健／諮商', re: /衛生保健|諮商/ },
  { label: '書局／生活用品', re: /書局|書坊|生活館|生活百貨|Apple|眼鏡|髮廊|洗衣/ },
]

function placeText(b) {
  return [b.name, ...(b.offices ?? []).flatMap((o) => [o.name, ...(o.services ?? [])])].join(' ')
}

export default function App() {
  const [buildings, setBuildings] = useState([])
  const [loadError, setLoadError] = useState(null)
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [highlightedIds, setHighlightedIds] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [focus, setFocus] = useState(null)
  const [search, setSearch] = useState('')
  const [amenity, setAmenity] = useState(null)

  useEffect(() => {
    document.title = SITE_NAME
    getBuildings()
      .then(setBuildings)
      .catch((e) => setLoadError(e.message))
  }, [])

  const byId = useMemo(() => Object.fromEntries(buildings.map((b) => [b.building_id, b])), [buildings])

  const focusOn = useCallback(
    (ids) => {
      const points = ids.map((id) => byId[id]).filter(Boolean).map((b) => [b.lat, b.lng])
      if (points.length === 0) return
      setFocus({ points, t: Date.now() }) // new object → map always re-flies
      setHighlightedIds(ids)
      if (ids.length === 1) setSelectedId(ids[0])
    },
    [byId],
  )

  const send = useCallback(
    async (text) => {
      // Short-term memory: previous turns (text only) are sent with each request.
      const history = messages
        .filter((m) => !m.error)
        .map((m) => ({ role: m.role, content: m.role === 'user' ? m.content : m.data.answer }))
        .slice(-MAX_HISTORY_MESSAGES)
      setMessages((prev) => [...prev, { id: nextId++, role: 'user', content: text }])
      setAmenity(null)
      setLoading(true)
      try {
        const data = await sendChat(text, history)
        setMessages((prev) => [...prev, { id: nextId++, role: 'assistant', data }])
        const ids = data.locations.map((l) => l.building_id)
        if (ids.length) focusOn(ids)
        else {
          setSelectedId(null)
          setHighlightedIds([])
        }
      } catch (e) {
        setMessages((prev) => [...prev, { id: nextId++, role: 'assistant', error: e.message, retry: text }])
      } finally {
        setLoading(false)
      }
    },
    [messages, focusOn],
  )

  const findAmenity = (a) => {
    if (amenity === a.label) {
      setAmenity(null)
      setHighlightedIds([])
      return
    }
    const ids = buildings.filter((b) => b.category !== '交通' && a.re.test(placeText(b))).map((b) => b.building_id)
    setAmenity(a.label)
    setSelectedId(null)
    focusOn(ids)
  }

  const searchBuilding = (e) => {
    e.preventDefault()
    const q = search.trim().toLowerCase()
    if (!q) return
    const codeHit = buildings
      .filter((b) => b.code)
      .sort((a, b) => b.code.length - a.code.length)
      .find((b) => new RegExp(`(^|[^A-Z])${b.code}($|[^A-Z])`).test(q.toUpperCase()))
    const nameHit = buildings.find((b) => [b.name, ...b.aliases].some((a) => a.toLowerCase().includes(q) || q.includes(a.toLowerCase())))
    const hit = nameHit ?? codeHit
    if (hit) {
      focusOn([hit.building_id])
      setSearch('')
    } else {
      setSearch('')
      send(search.trim()) // not a building name → let the AI handle it
    }
  }

  return (
    <div className="flex h-full flex-col">
      <header className="flex flex-wrap items-center gap-3 bg-ncu-700 px-4 py-2.5 text-white shadow">
        <div className="mr-auto">
          <h1 className="text-lg font-bold leading-tight">{SITE_NAME}</h1>
          <p className="text-[11px] text-ncu-100">{SITE_TAGLINE}</p>
        </div>
        <form onSubmit={searchBuilding} className="order-last flex w-full gap-2 sm:order-none sm:w-auto">
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            list="building-names"
            placeholder="搜尋建築或教室，例如：總圖、S4-625"
            className="min-w-0 flex-1 rounded-lg px-3 py-1.5 text-sm text-slate-800 outline-none sm:w-56"
            aria-label="搜尋建築物"
          />
          <datalist id="building-names">
            {buildings.map((b) => (
              <option key={b.building_id} value={b.name} />
            ))}
          </datalist>
          <button className="rounded-lg bg-white/15 px-3 py-1.5 text-sm hover:bg-white/25">搜尋</button>
        </form>
      </header>

      {loadError && (
        <div className="bg-rose-100 px-4 py-2 text-sm text-rose-800">
          {loadError}
          <button onClick={() => window.location.reload()} className="ml-2 underline">
            重新整理
          </button>
        </div>
      )}

      <main className="flex min-h-0 flex-1 flex-col md:flex-row">
        <section className="relative h-[38vh] shrink-0 md:order-2 md:h-auto md:flex-1">
          <MapView
            buildings={buildings}
            highlightedIds={highlightedIds}
            selectedId={selectedId}
            focus={focus}
            onSelect={(id) => focusOn([id])}
          />
          <div className="pointer-events-none absolute bottom-6 left-2 z-[1000] flex max-w-[calc(100%-1rem)] flex-wrap gap-1 md:bottom-4">
            <span className="pointer-events-auto rounded-full bg-ncu-700 px-2 py-0.5 text-[11px] font-medium text-white shadow">找</span>
            {AMENITIES.map((a) => (
              <button
                key={a.label}
                onClick={() => findAmenity(a)}
                aria-pressed={amenity === a.label}
                className={`pointer-events-auto rounded-full px-2 py-0.5 text-[11px] font-medium shadow ${
                  amenity === a.label ? 'bg-ncu-500 text-white' : 'bg-white text-slate-700 hover:bg-ncu-100'
                }`}
              >
                {a.label}
              </button>
            ))}
          </div>
          {/* Desktop: card floats at the top-right so the centred marker stays visible. */}
          {selectedId && byId[selectedId] && (
            <div className="absolute right-4 top-4 z-[1000] hidden w-80 md:block lg:w-96">
              <BuildingCard building={byId[selectedId]} onClose={() => setSelectedId(null)} />
            </div>
          )}
        </section>
        {/* Mobile: card sits between the map and the chat instead of covering the small map. */}
        {selectedId && byId[selectedId] && (
          <div className="shrink-0 border-b border-slate-200 bg-slate-50 p-2 md:hidden">
            <BuildingCard building={byId[selectedId]} onClose={() => setSelectedId(null)} />
          </div>
        )}
        <section className="min-h-0 flex-1 border-slate-200 bg-slate-50 md:order-1 md:w-[440px] md:flex-none md:border-r">
          <ChatPanel
            messages={messages}
            loading={loading}
            onSend={send}
            onFocus={focusOn}
            onClear={() => {
              setMessages([])
              setHighlightedIds([])
              setSelectedId(null)
            }}
          />
        </section>
      </main>
    </div>
  )
}
