// All AI calls go through our own backend (/api). No API key exists in the frontend.
const BASE = import.meta.env.VITE_API_BASE ?? ''

async function request(path, options = {}) {
  let res
  try {
    res = await fetch(`${BASE}${path}`, {
      headers: { 'Content-Type': 'application/json' },
      ...options,
    })
  } catch {
    throw new Error('無法連線到後端服務，請確認後端已啟動（port 8000）。')
  }
  let body = null
  try {
    body = await res.json()
  } catch {
    /* non-JSON error page */
  }
  if (!res.ok) {
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new Error(detail ?? `伺服器錯誤（${res.status}）`)
  }
  return body
}

export const getHealth = () => request('/api/health')
export const getBuildings = () => request('/api/buildings').then((d) => d.buildings)
export const sendChat = (message, history) =>
  request('/api/chat', { method: 'POST', body: JSON.stringify({ message, history }) })
