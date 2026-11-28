const BADGES = {
  verified: { label: '已查證', cls: 'bg-emerald-100 text-emerald-700', title: '已依官方文件查證，見來源與確認日期' },
  partial: { label: '部分查證', cls: 'bg-sky-100 text-sky-800', title: '部分內容已查證，部分來自較舊公告或尚未查證' },
  demo: { label: '示範資料', cls: 'bg-amber-100 text-amber-800', title: '示範資料，尚未經官方驗證' },
}

export default function DataBadge({ status }) {
  const b = BADGES[status] ?? BADGES.demo
  return (
    <span className={`rounded px-1.5 py-0.5 text-[11px] font-medium ${b.cls}`} title={b.title}>
      {b.label}
    </span>
  )
}
