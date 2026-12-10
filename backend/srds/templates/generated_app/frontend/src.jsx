import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './style.css'

const label = value => value.replaceAll('_', ' ').replace(/\b\w/g, char => char.toUpperCase())
async function read(path, options) {
  const response = await fetch(path, options)
  if (response.status === 204) return null
  const result = await response.json()
  if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : 'Check the values and try again.')
  return result
}

function Resource({ blueprint, contract, resource }) {
  const table = blueprint.tables.find(item => item.name === resource)
  const base = '/api/' + resource.replaceAll('_', '-')
  const collection = contract.paths[base] || {}
  const item = contract.paths[base + '/{id}'] || {}
  const [mode, setMode] = useState(collection.post ? 'POST' : item.patch ? 'PATCH' : 'DELETE')
  const [values, setValues] = useState({})
  const [id, setId] = useState('')
  const [rows, setRows] = useState([])
  const [cursor, setCursor] = useState(null)
  const [sku, setSku] = useState('')
  const [available, setAvailable] = useState(true)
  const [error, setError] = useState('')
  const [feedback, setFeedback] = useState('')
  const [busy, setBusy] = useState(false)
  const schema = contract.components.schemas[resource + (mode === 'POST' ? '_write' : '_patch')]

  async function load(after = null) {
    if (!collection.get) return
    const query = new URLSearchParams()
    if (after) query.set('cursor', after)
    if (table.name === 'products' && sku.trim()) query.set('sku', sku.trim())
    if (table.name === 'time_slots') query.set('available_only', String(available))
    const result = await read(base + '?' + query)
    setRows(current => after ? [...current, ...result.items] : result.items)
    setCursor(result.next_cursor)
  }
  useEffect(() => { load().catch(failure => setError(failure.message)) }, [])

  async function submit(event) {
    event.preventDefault()
    if (mode === 'DELETE' && !window.confirm('Delete this record?')) return
    setBusy(true)
    setError('')
    setFeedback('')
    try {
      const data = {}
      if (mode !== 'DELETE') {
        for (const [name, value] of Object.entries(values)) {
          const column = table.columns.find(item => item.name === name)
          if (column && String(value).trim()) {
            data[name] = column.type === 'integer' ? Number(value)
              : column.type === 'timestamptz' ? new Date(value).toISOString() : value
          }
        }
      }
      await read(mode === 'POST' ? base : base + '/' + encodeURIComponent(id), {
        method: mode, headers: {'Content-Type':'application/json'},
        body: mode === 'DELETE' ? undefined : JSON.stringify(data),
      })
      setValues({})
      setId('')
      setFeedback('Changes saved.')
      await load()
    } catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }

  return <section>
    <h2>{label(resource)}</h2>
    {error && <p className="error" role="alert">{error}</p>}
    {feedback && <p role="status">{feedback}</p>}
    {collection.get && <><h3>Records</h3>
      {(table.name === 'products' || table.name === 'time_slots') && <form onSubmit={event => { event.preventDefault(); load().catch(error => setError(error.message)) }}>
        {table.name === 'products' ? <label>Search by SKU<input value={sku} onChange={event => setSku(event.target.value)}/></label>
          : <label><span><input type="checkbox" checked={available} onChange={event => setAvailable(event.target.checked)}/> Available slots only</span></label>}
        <button>Apply filter</button>
      </form>}
      {rows.length === 0 && <p>No records found.</p>}
      {rows.map(row => <article key={row.id}><div className="data">{Object.entries(row).map(([key, value]) => <span key={key}><strong>{label(key)}:</strong> {String(value ?? '')}</span>)}</div>
        {(item.patch || item.delete) && <button type="button" onClick={() => {
          setId(row.id); setValues({}); setMode(item.patch ? 'PATCH' : 'DELETE')
        }}>Select record</button>}
      </article>)}
      {cursor && <button onClick={() => load(cursor).catch(error => setError(error.message))}>Load more</button>}
    </>}
    {(collection.post || item.patch || item.delete) && <form onSubmit={submit}>
      <h3>Manage records</h3>
      <label>Action<select value={mode} onChange={event => {setMode(event.target.value); setValues({})}}>
        {collection.post && <option value="POST">Create</option>}
        {item.patch && <option value="PATCH">Update</option>}
        {item.delete && <option value="DELETE">Delete</option>}
      </select></label>
      {mode !== 'POST' && <label>Record ID<input value={id} onChange={event => setId(event.target.value)} required/></label>}
      {mode !== 'DELETE' && Object.entries(schema?.properties ?? {}).map(([field, definition]) => {
        const column = table.columns.find(item => item.name === field)
        const attrs = { value: values[field] ?? '', onChange: event => setValues({...values, [field]: event.target.value}),
          required: schema.required?.includes(field) }
        return <label key={field}>{label(field)}{column.references && ` (${label(column.references.table)} ID)`}
          {definition.enum ? <select {...attrs}><option value="">Select</option>{definition.enum.map(value => <option key={value}>{value}</option>)}</select>
            : <input {...attrs} type={column.type === 'integer' ? 'number' : column.type === 'timestamptz' ? 'datetime-local' : 'text'}/>}
        </label>
      })}
      <button type="submit" disabled={busy}>{busy ? 'Saving…' : 'Save change'}</button>
    </form>}
  </section>
}

function App() {
  const [data, setData] = useState(null)
  const [resource, setResource] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    Promise.all([read('/api/workspace'), read('/openapi.json')]).then(([blueprint, contract]) => {
      setData({ blueprint, contract })
      const current = blueprint.pages.find(page => page.path === location.pathname) ?? blueprint.pages[0]
      setResource(current?.path.slice(1).replaceAll('-', '_') ?? '')
    }).catch(error => setError(error.message))
  }, [])
  useEffect(() => {
    if (!data) return
    function syncPage() {
      const page = data.blueprint.pages.find(item => item.path === location.pathname) ?? data.blueprint.pages[0]
      setResource(page?.path.slice(1).replaceAll('-', '_') ?? '')
    }
    window.addEventListener('popstate', syncPage)
    return () => window.removeEventListener('popstate', syncPage)
  }, [data])
  if (error) return <main role="alert">{error}</main>
  if (!data) return <main role="status">Loading project…</main>
  const { blueprint, contract } = data
  return <main><h1>{label(blueprint.kind)} workspace</h1>
    <nav aria-label="Application pages">{blueprint.pages.map(page => {
      const name = page.path.slice(1).replaceAll('-', '_')
      return <button key={page.path} aria-current={resource === name ? 'page' : undefined} onClick={() => {
        if (location.pathname !== page.path) history.pushState({}, '', page.path)
        setResource(name)
      }}>{label(name)}</button>
    })}</nav>
    {resource && <Resource key={resource} resource={resource} blueprint={blueprint} contract={contract}/>}
  </main>
}
createRoot(document.getElementById('root')).render(<App/>)
