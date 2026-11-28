import { useEffect, useRef, useState } from 'react'
import AssistantMessage from './AssistantMessage.jsx'

const SUGGESTIONS = [
  '我的學生證不見了，該怎麼辦？',
  '總圖書館在哪裡？',
  '我要申請自行車證。',
  '我想找讀書的地方。',
  'S4-625 教室在哪一棟？',
  '校內哪裡可以運動？',
  '學務處在哪裡？',
  '東西掉了要去哪裡找？',
  '獎學金要怎麼申請？',
]

export default function ChatPanel({ messages, loading, onSend, onFocus, onClear }) {
  const [input, setInput] = useState('')
  const bottomRef = useRef(null)
  const inputRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages, loading])

  const submit = (e) => {
    e?.preventDefault()
    const text = input.trim()
    if (!text || loading) return
    setInput('')
    onSend(text)
  }

  // Follow-up questions from the AI pre-fill the input instead of auto-sending.
  const ask = (text, prefillHint) => {
    if (text) return onSend(text)
    if (prefillHint) {
      setInput('')
      inputRef.current?.focus()
      inputRef.current?.setAttribute('placeholder', prefillHint)
    }
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 && (
          <div className="rounded-2xl bg-white p-4 text-sm text-slate-700 shadow-sm ring-1 ring-slate-200">
            <p className="font-semibold text-slate-900">嗨！我是中央大學的校園 AI 助理 👋</p>
            <p className="mt-1">用一句話描述你想做的事，我會查詢校園資料、整理辦理步驟，並在地圖上標出地點。</p>
            <p className="mt-2 text-xs text-amber-700">目前為 MVP 原型：部分資料已依官方文件查證，每則回覆都會標示查證狀態；辦理前請以官方最新公告為準。</p>
            <div className="mt-3 flex flex-wrap gap-2">
              {SUGGESTIONS.map((s) => (
                <button
                  key={s}
                  onClick={() => onSend(s)}
                  className="rounded-full bg-ncu-50 px-3 py-1 text-xs text-ncu-700 ring-1 ring-ncu-100 hover:bg-ncu-100"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m) =>
          m.role === 'user' ? (
            <div key={m.id} className="flex justify-end">
              <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-ncu-500 px-4 py-2 text-sm text-white">{m.content}</div>
            </div>
          ) : m.error ? (
            <div key={m.id} className="rounded-xl bg-rose-50 p-3 text-sm text-rose-800 ring-1 ring-rose-200">
              {m.error}
              <button onClick={() => onSend(m.retry)} className="ml-2 font-medium underline">
                重試
              </button>
            </div>
          ) : (
            <AssistantMessage key={m.id} data={m.data} onFocus={onFocus} onAsk={ask} />
          ),
        )}

        {loading && (
          <div className="flex items-center gap-2 text-sm text-slate-500">
            <span className="inline-block h-2 w-2 animate-bounce rounded-full bg-ncu-500" />
            AI 正在查詢校園資料…
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <form onSubmit={submit} className="border-t border-slate-200 bg-white p-3">
        <div className="flex gap-2">
          <input
            ref={inputRef}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={500}
            placeholder="例如：我要辦理自行車證"
            className="min-w-0 flex-1 rounded-xl border border-slate-300 px-3 py-2 text-sm outline-none focus:border-ncu-500 focus:ring-2 focus:ring-ncu-100"
            aria-label="輸入問題"
          />
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className="rounded-xl bg-ncu-500 px-4 py-2 text-sm font-medium text-white hover:bg-ncu-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            送出
          </button>
        </div>
        {messages.length > 0 && (
          <button type="button" onClick={onClear} className="mt-1.5 text-xs text-slate-400 hover:text-slate-600">
            清除對話（同時清除對話記憶）
          </button>
        )}
      </form>
    </div>
  )
}

