import DataBadge from './DataBadge.jsx'

const INTENT_LABEL = {
  service_search: '行政服務查詢',
  task_guide: '任務導引',
  location_search: '地點查詢',
  place_recommendation: '空間推薦',
  general: '一般問答',
  insufficient_info: '資料不足',
}

const TOOL_LABEL = {
  search_campus_info: '搜尋校園知識庫',
  get_building_info: '查詢建築物資料',
  find_service_location: '查詢服務地點',
  recommend_campus_place: '推薦校園空間',
}

function Steps({ steps }) {
  return (
    <div className="mt-3">
      <h4 className="text-sm font-semibold text-slate-800">辦理步驟</h4>
      <ol className="mt-2 space-y-2">
        {steps.map((s, i) => (
          <li key={i} className="flex gap-3 rounded-lg border border-ncu-100 bg-ncu-50 p-3">
            <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-ncu-500 text-xs font-bold text-white">
              {i + 1}
            </span>
            <div>
              <div className="text-sm font-medium text-slate-900">{s.title}</div>
              <div className="text-xs leading-relaxed text-slate-600">{s.description}</div>
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}

function Places({ places, onFocus }) {
  return (
    <div className="mt-3 space-y-2">
      <h4 className="text-sm font-semibold text-slate-800">推薦地點</h4>
      {places.map((p) => (
        <button
          key={p.place_id}
          onClick={() => onFocus([p.building_id])}
          className="block w-full rounded-lg border border-slate-200 bg-white p-3 text-left hover:border-ncu-500"
        >
          <div className="flex items-center gap-2 text-sm font-medium text-slate-900">
            {p.name} <DataBadge status={p.attribute_status} />
          </div>
          <div className="text-xs text-slate-500">{p.building_name}</div>
          <div className="mt-1 flex flex-wrap gap-1 text-[11px]">
            {p.matched_requirements.map((r) => (
              <span key={r} className="rounded bg-emerald-50 px-1.5 py-0.5 text-emerald-700">✓ {r}</span>
            ))}
            {p.unconfirmed_requirements.map((r) => (
              <span key={r} className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600">? {r}（未確認）</span>
            ))}
            {p.unmet_requirements.map((r) => (
              <span key={r} className="rounded bg-rose-50 px-1.5 py-0.5 text-rose-700">✗ {r}</span>
            ))}
          </div>
          {p.note && <div className="mt-1 text-xs text-slate-600">{p.note}</div>}
        </button>
      ))}
    </div>
  )
}

function Sources({ sources }) {
  return (
    <div className="mt-3">
      <h4 className="text-sm font-semibold text-slate-800">資訊來源</h4>
      <ul className="mt-1 space-y-1">
        {sources.map((s) => (
          <li key={s.id} className="flex flex-wrap items-center gap-1.5 text-xs text-slate-600">
            <DataBadge status={s.data_status} />
            <span className="font-medium text-slate-700">{s.title}</span>
            {s.url && (
              <a href={s.url} target="_blank" rel="noreferrer" className="text-ncu-600 underline">
                {s.source_name || s.url}
              </a>
            )}
            <span className="text-slate-400">最後確認：{s.last_verified || '尚未確認'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

export default function AssistantMessage({ data, onFocus, onAsk }) {
  return (
    <div className="rounded-2xl rounded-tl-sm bg-white p-4 shadow-sm ring-1 ring-slate-200">
      <div className="mb-2 flex flex-wrap items-center gap-1.5 text-[11px]">
        <span className="rounded bg-ncu-100 px-1.5 py-0.5 font-medium text-ncu-700">{INTENT_LABEL[data.intent] ?? data.intent}</span>
        {data.mode === 'mock_fallback' && (
          <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-800">AI 暫時無法連線，以下為簡易備援回覆</span>
        )}
      </div>

      <div className="whitespace-pre-line text-sm leading-relaxed text-slate-800">{data.answer}</div>

      {data.data_notice && (
        <div
          className={`mt-3 rounded-lg px-3 py-2 text-xs ${
            data.status === 'insufficient_info' ? 'bg-rose-50 text-rose-800' : 'bg-amber-50 text-amber-900'
          }`}
        >
          ⚠ {data.data_notice}
        </div>
      )}

      {data.locations.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {data.locations.map((l) => (
            <button
              key={l.building_id}
              onClick={() => onFocus([l.building_id])}
              className="rounded-full bg-ncu-50 px-2.5 py-1 text-xs font-medium text-ncu-700 ring-1 ring-ncu-100 hover:bg-ncu-100"
            >
              📍 {l.building_name}
            </button>
          ))}
        </div>
      )}

      {data.steps.length > 0 && <Steps steps={data.steps} />}
      {data.places.length > 0 && <Places places={data.places} onFocus={onFocus} />}
      {data.sources.length > 0 && <Sources sources={data.sources} />}

      {data.follow_up_question && (
        <button
          onClick={() => onAsk(null, data.follow_up_question)}
          className="mt-3 block text-left text-xs text-ncu-600"
        >
          💬 {data.follow_up_question}
        </button>
      )}

      {data.tool_calls.length > 0 && (
        <details className="mt-3 text-xs text-slate-500">
          <summary className="cursor-pointer select-none">AI Agent 執行過程（{data.tool_calls.length} 次工具呼叫）</summary>
          <ol className="mt-1 space-y-1 border-l-2 border-slate-200 pl-3">
            {data.tool_calls.map((t, i) => (
              <li key={i}>
                <span className="font-medium text-slate-700">{TOOL_LABEL[t.name] ?? t.name}</span>
                <code className="ml-1 text-[10px] text-slate-400">{JSON.stringify(t.input)}</code>
                <div className={t.ok ? 'text-slate-500' : 'text-rose-600'}>→ {t.summary}</div>
              </li>
            ))}
          </ol>
        </details>
      )}
    </div>
  )
}
