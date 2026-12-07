import { useCallback, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { CityMap } from './Map'
import type { Address } from './Map'
import './style.css'

type Status = 'new' | 'assigned' | 'active' | 'closed'
type Categories = Record<string, { label: string; department: string }>
type Case = {
  id: number; address_id: number; address: string; lng: number; lat: number;
  description: string; category: string | null; status: Status; deadline: string; version: number
}
type Detail = Case & { events: { status: Status; category: string | null; kind: string; occurred_at: string }[] }
type Hint = { state: 'uncertain' | 'unavailable' } | { state: 'suggested'; category: string; confidence: number }
const statusLabels = { new: 'Новое', assigned: 'Назначено', active: 'В работе', closed: 'Закрыто' }
const eventLabels: Record<string, string> = { seeded: 'Добавлено для демонстрации', created: 'Создано', assignment: 'Назначение', status: 'Статус изменён' }
const date = new Intl.DateTimeFormat('ru-RU', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Europe/Kaliningrad' })

async function api<T>(url: string, method = 'GET', body?: object): Promise<T> {
  const response = await fetch('/api/' + url, {
    method,
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Проверьте введённые данные.')
  return data
}

function App() {
  const [cases, setCases] = useState<Case[]>([])
  const [categories, setCategories] = useState<Categories>({})
  const [points, setPoints] = useState<Address[]>([])
  const [query, setQuery] = useState('')
  const [address, setAddress] = useState<Address>()
  const [description, setDescription] = useState('')
  const [detail, setDetail] = useState<Detail>()
  const [category, setCategory] = useState('')
  const [hint, setHint] = useState<Hint>()
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [view, setView] = useState('queue')
  const [filter, setFilter] = useState('all')
  const selectAddress = useCallback((point: Address) => {
    setAddress(point)
    setDetail(undefined)
  }, [])

  async function run(action: () => Promise<void>) {
    setBusy(true)
    setError('')
    try { await action() }
    catch (failure) { setError(failure instanceof Error ? failure.message : 'Операция не выполнена.') }
    finally { setBusy(false) }
  }

  useEffect(() => {
    Promise.all([api<Case[]>('cases'), api<Categories>('categories')])
      .then(([rows, options]) => { setCases(rows); setCategories(options) })
      .catch(() => setError('Не удалось загрузить очередь. Обновите страницу.'))
      .finally(() => setLoading(false))
  }, [])
  useEffect(() => {
    let current = true
    api<Address[]>('addresses?q=' + encodeURIComponent(query)).then(rows => {
      if (current) setPoints(rows)
    }).catch(() => { if (current) setError('Не удалось загрузить адреса.') })
    return () => { current = false }
  }, [query])

  function show(row: Detail) {
    setDetail(row)
    setCategory(row.category ?? '')
    setHint(undefined)
  }

  function update(row: Detail) {
    show(row)
    setCases(rows => [row, ...rows.filter(item => item.id !== row.id)].sort((a, b) => b.id - a.id))
  }

  const visible = cases.filter(row => filter === 'all' || row.status === filter)
  const selected = detail ? { id: detail.address_id, label: detail.address, lng: detail.lng, lat: detail.lat } : address

  return <>
    <header className="top"><div className="shell top-inner">
      <div className="brand"><span className="brand-mark" aria-hidden="true">К</span><strong>Калининград</strong></div>
      <nav aria-label="Разделы">
        <button aria-pressed={view === 'queue'} onClick={() => setView('queue')}>Рабочее место</button>
        <button aria-pressed={view === 'stats'} onClick={() => setView('stats')}>Данные города</button>
      </nav>
      <span className="demo">Учебный режим</span>
    </div></header>
    <div className="shell content">
      <h1>{view === 'queue' ? 'Городские обращения' : 'Данные города'}</h1>
      {view === 'stats' ? <section className="panel stats">
        <h2>Официальная статистика</h2>
        <p><strong>129 обращений</strong> поступило по разным вопросам с 19 мая 2025 года, даты предыдущего заседания комиссии. Сводка опубликована 24 июня 2025 года и относится к работе комиссии по поддержке участников СВО и их семей.</p><a href="https://www.klgd.ru/rss/index.php?ELEMENT_ID=71659654">Сводка комиссии от 24 июня 2025 года</a>
        <a href="https://www.klgd.ru/administration/texts/otchet_gl_adm_2025.pdf">Годовой отчёт администрации (PDF)</a>
        <h2>Адресный реестр</h2><p>На странице города указаны данные на 21 сентября 2023 года в WGS 84 и МСК-39. Демонстрационные координаты в рабочем месте приблизительные.</p>
        <a href="https://www.klgd.ru/activity/construction/adresnyy-reestr/prostranstdannye_adresreestr.php?print=Y">Пространственные данные адресного реестра</a>
      </section> : <>
        <p className="subtitle">Карта и очередь обработки учебных обращений</p>
        {error && <p className="error" role="alert">{error}</p>}
        <div className="layout">
          <section className="panel">
            <div className="panel-head"><h2>Карта</h2><span className="muted">Демосправочник</span></div>
            <CityMap points={points} selected={selected} onSelect={selectAddress} />
            <div className="panel-head"><h2>Очередь <span className="count">{cases.length}</span></h2>
              <select aria-label="Фильтр по статусу" value={filter} onChange={event => setFilter(event.target.value)}>
                <option value="all">Все статусы</option>
                {Object.entries(statusLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select>
            </div>
            {loading && <p className="empty" role="status">Загружаем обращения…</p>}
            {!loading && !visible.length && <p className="empty">В очереди нет обращений с выбранным статусом.</p>}
            <ul className="queue">{visible.map(row => <li key={row.id}><button className="queue-row"
              disabled={busy} aria-pressed={detail?.id === row.id}
              onClick={() => run(async () => show(await api<Detail>('cases/' + row.id)))}>
              <span><small>№ {row.id} · {row.address}</small><strong>{row.description}</strong><small>Срок до {date.format(new Date(row.deadline))}</small></span>
              <span className={'status ' + row.status}>{statusLabels[row.status]}</span>
            </button></li>)}</ul>
          </section>
          <section className="panel action">
            <div className="panel-head"><h2>{detail ? 'Обращение № ' + detail.id : 'Новое обращение'}</h2>
              {detail && <button className="secondary" disabled={busy} onClick={() => setDetail(undefined)}>Создать новое</button>}
            </div>
            {detail ? <div className="form">
              <span className={'status ' + detail.status}>{statusLabels[detail.status]}</span>
              <p>{detail.description}</p><p className="muted">{detail.address} · срок до {date.format(new Date(detail.deadline))}</p>
              {detail.category && <p>Исполнитель: {categories[detail.category]?.department}</p>}
              {detail.status !== 'closed' && <>
                <button className="secondary" disabled={busy} onClick={() => run(async () => {
                  const value = await api<Hint>('suggestion', 'POST', { description: detail.description })
                  setHint(value)
                  if (value.state === 'suggested') setCategory(value.category)
                })}>Подсказка ML</button>
                {hint && <p className="hint" role="status">{hint.state === 'suggested'
                  ? categories[hint.category]?.label + ' · ' + Math.round(hint.confidence * 100) + '% уверенности модели'
                  : hint.state === 'uncertain' ? 'Модель не уверена. Выберите категорию вручную.' : 'Модель недоступна. Выберите категорию вручную.'}</p>}
                <label>Категория и исполнитель<select value={category} onChange={event => setCategory(event.target.value)}>
                  <option value="">Выберите категорию</option>
                  {Object.entries(categories).map(([key, value]) => <option key={key} value={key}>{value.label} — {value.department}</option>)}
                </select></label>
                <button className="primary" disabled={busy || !category || category === detail.category}
                  onClick={() => run(async () => update(await api<Detail>('cases/' + detail.id + '/assignment', 'PUT', { category, version: detail.version })))}>Сохранить назначение</button>
                {(detail.status === 'assigned' || detail.status === 'active') && <button className="secondary" disabled={busy}
                  onClick={() => run(async () => update(await api<Detail>('cases/' + detail.id + '/status', 'PUT', {
                    status: detail.status === 'assigned' ? 'active' : 'closed', version: detail.version,
                  })))}>{detail.status === 'assigned' ? 'Взять в работу' : 'Закрыть обращение'}</button>}
              </>}
              <h3>История</h3>
              <ol className="history">{detail.events.map((event, index) => <li key={index}>
                <strong>{eventLabels[event.kind]} · {statusLabels[event.status]}</strong>
                <small>{date.format(new Date(event.occurred_at))}{event.category && ' · ' + categories[event.category]?.label}</small>
              </li>)}</ol>
            </div> : <form className="form" onSubmit={event => {
              event.preventDefault()
              if (address) void run(async () => {
                update(await api<Detail>('cases', 'POST', { address_id: address.id, description }))
                setDescription('')
              })
            }}>
              <label>Поиск адреса<input value={query} maxLength={100} onChange={event => setQuery(event.target.value)} placeholder="Улица или проспект" /></label>
              <label>Адрес<select required value={points.some(point => point.id === address?.id) ? address?.id : ''} onChange={event => {
                setAddress(points.find(point => point.id === Number(event.target.value)))
              }}><option value="">Выберите адрес</option>
                {points.map(point => <option key={point.id} value={point.id}>{point.label}</option>)}
              </select></label>
              {!points.length && <p className="muted">Адреса по этому запросу не найдены.</p>}
              <label>Описание<textarea required minLength={10} maxLength={1200} rows={5} value={description}
                onChange={event => setDescription(event.target.value)} placeholder="Например, у перехода вечером не горит фонарь." /></label>
              <p className="muted">Используйте вымышленные описания без персональных данных.</p>
              <button className="primary" disabled={busy || !points.some(point => point.id === address?.id) || description.trim().length < 10}>Создать обращение</button>
            </form>}
          </section>
        </div>
      </>}
    </div>
  </>
}

createRoot(document.getElementById('root')!).render(<App />)
