import DataBadge from './DataBadge.jsx'

const orUnknown = (v) => v || '尚無已驗證資料'

export default function BuildingCard({ building, onClose }) {
  if (!building) return null
  const navUrl = `https://www.google.com/maps/dir/?api=1&destination=${building.lat},${building.lng}`
  // Opens Google Street View at the nearest panorama (no API key needed)
  const streetViewUrl = `https://www.google.com/maps/@?api=1&map_action=pano&viewpoint=${building.lat},${building.lng}`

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

      {building.photos?.[0] && (
        <figure className="mt-3">
          <a href={building.photos[0].page} target="_blank" rel="noreferrer" title="開啟原圖頁面">
            <img
              src={building.photos[0].src}
              alt={`${building.name}外觀`}
              loading="lazy"
              className="h-44 w-full rounded-lg object-cover ring-1 ring-slate-200"
            />
          </a>
          <figcaption className="mt-1 text-[11px] leading-snug text-slate-500">
            照片：{building.photos[0].artist} ·{' '}
            {building.photos[0].license_url ? (
              <a href={building.photos[0].license_url} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
                {building.photos[0].license}
              </a>
            ) : (
              building.photos[0].license
            )}{' '}
            · 來源{' '}
            <a href={building.photos[0].page} target="_blank" rel="noreferrer" className="underline hover:text-slate-700">
              {building.photos[0].source || 'Wikimedia Commons'}
            </a>
            （拍攝時間可能較早，現況以現場為準）
          </figcaption>
        </figure>
      )}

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

      {building.departments?.length > 0 && (
        <div className="mt-3">
          <h3 className="text-sm font-semibold text-slate-800">系所</h3>
          <ul className="mt-1 space-y-1.5">
            {building.departments.map((d) => (
              <li key={d.name} className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
                <div className="flex flex-wrap items-baseline gap-x-2">
                  <a
                    href={d.url}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-ncu-700 underline decoration-ncu-200 underline-offset-2 hover:text-ncu-600"
                  >
                    {d.name} ↗
                  </a>
                  <span className="text-xs text-slate-500">{d.college}</span>
                  {d.basis === 'inferred' && (
                    <span className="rounded bg-amber-50 px-1.5 text-xs text-amber-700" title="位置由間接資料推得">位置推定</span>
                  )}
                </div>
                {d.location && <div className="text-xs text-slate-600">{d.location}</div>}
              </li>
            ))}
          </ul>
        </div>
      )}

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
                  {o.url ? (
                    <a
                      href={o.url}
                      target="_blank"
                      rel="noreferrer"
                      className="text-ncu-700 underline decoration-ncu-200 underline-offset-2 hover:text-ncu-600"
                    >
                      {o.name} ↗
                    </a>
                  ) : (
                    o.name
                  )}{' '}
                  <span className="text-xs font-normal text-slate-500">樓層：{o.floor}</span>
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
        <a
          href={streetViewUrl}
          target="_blank"
          rel="noreferrer"
          className="rounded-lg bg-slate-100 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-200"
        >
          查看街景 ↗
        </a>
        {building.links?.map((l) => (
          <a
            key={l.url}
            href={l.url}
            target="_blank"
            rel="noreferrer"
            className="rounded-lg bg-ncu-100 px-3 py-1.5 text-sm font-medium text-ncu-700 hover:bg-ncu-200"
          >
            {l.label} ↗
          </a>
        ))}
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
