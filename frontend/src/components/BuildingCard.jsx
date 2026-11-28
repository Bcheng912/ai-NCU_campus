import DataBadge from './DataBadge.jsx'

const orUnknown = (v) => v || '尚無已驗證資料'

export default function BuildingCard({ building, onClose }) {
  if (!building) return null
  const navUrl = `https://www.google.com/maps/dir/?api=1&destination=${building.lat},${building.lng}`

  return (
    <div className="max-h-[28vh] overflow-y-auto md:max-h-[calc(100vh-8rem)] rounded-xl bg-white p-4 shadow-xl ring-1 ring-slate-200">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-bold text-slate-900">{building.name}</h2>
          {building.name_en && <div className="text-xs text-slate-500">{building.name_en}</div>}
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
            {building.code && (
              <span className="rounded bg-ncu-100 px-1.5 py-0.5 font-mono font-semibold text-ncu-700" title="官方上課大樓代碼">
                {building.code}
              </span>
            )}
            {building.category && <span className="rounded bg-slate-100 px-1.5 py-0.5">{building.category}</span>}
            <DataBadge status={building.data_status} />
          </div>
        </div>
        <button
          onClick={onClose}
          className="rounded-md px-2 py-1 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          aria-label="關閉建築物資訊"
        >
          ✕
        </button>
      </div>

      <p className="mt-3 text-sm leading-relaxed text-slate-700">{building.description}</p>

      <dl className="mt-3 space-y-1.5 text-sm">
        <div className="flex gap-2">
          <dt className="w-16 shrink-0 text-slate-500">位置</dt>
          <dd className="text-slate-700">{building.coord_note}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="w-16 shrink-0 text-slate-500">服務時間</dt>
          <dd className="text-slate-700">{orUnknown(building.hours)}</dd>
        </div>
        <div className="flex gap-2">
          <dt className="w-16 shrink-0 text-slate-500">聯絡電話</dt>
          <dd className="text-slate-700">{orUnknown(building.phone)}</dd>
        </div>
      </dl>

      {building.floor_plans?.length > 0 && (
        <div className="mt-3 space-y-2">
          {building.floor_plans.map((p) => (
            <figure key={p.src}>
              <a href={p.src} target="_blank" rel="noreferrer" title="開啟大圖">
                <img
                  src={p.src}
                  alt={`${building.name}${p.label}`}
                  loading="lazy"
                  className="w-full rounded-lg ring-1 ring-slate-200 hover:ring-ncu-500"
                />
              </a>
              <figcaption className="mt-1 text-xs text-slate-500">
                {p.label}（點圖放大）· 來源：
                {p.source_url ? (
                  <a href={p.source_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
                    {p.source}
                  </a>
                ) : (
                  p.source
                )}
              </figcaption>
            </figure>
          ))}
        </div>
      )}

      {building.offices?.length > 0 && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold text-slate-800">內部處室</h3>
          <ul className="mt-1 space-y-1.5">
            {building.offices.map((o) => (
              <li key={o.name} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
                <div className="font-medium text-slate-800">
                  {o.name} <span className="text-xs font-normal text-slate-500">樓層：{o.floor}</span>
                </div>
                {o.services?.length > 0 && <div className="text-xs text-slate-600">{o.services.join('、')}</div>}
                {o.hours && <div className="text-xs text-slate-500">🕘 {o.hours}</div>}
                {o.phone && <div className="text-xs text-slate-500">📞 {o.phone}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2">
        <a
          href={navUrl}
          target="_blank"
          rel="noreferrer"
          className="rounded-lg bg-ncu-500 px-3 py-1.5 text-sm font-medium text-white hover:bg-ncu-600"
        >
          開啟 Google 地圖導航
        </a>
        {building.url && (
          <a
            href={building.url}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg bg-slate-100 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-200"
          >
            官方網站
          </a>
        )}
      </div>
    </div>
  )
}
