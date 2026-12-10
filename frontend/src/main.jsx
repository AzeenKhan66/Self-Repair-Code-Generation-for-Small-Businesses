import React, { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { Activity, ArrowLeft, ArrowRight, Boxes, CalendarDays, Check, ChevronRight, CircleHelp, Folder, Plus, Search, Trash2, Workflow } from 'lucide-react'
import './style.css'
import { detectApplicationType } from './application-type.js'
import { clarificationExample } from './clarification-examples.js'

const kinds = {
  booking: { title: 'Booking', detail: 'Appointments, schedules and reservations', icon: CalendarDays },
  inventory: { title: 'Inventory', detail: 'Products, stock and movements', icon: Boxes },
}
const stages = ['Project brief', 'Clarification', 'Review', 'Confirmed', 'Architecture']
const activeStage = { clarification: 1, review: 2, confirmed: 3, designed: 4 }
const status = { ready: 'Ready', clarified: 'Clarified', assumed: 'Assumed', client_added: 'Added', client_edited: 'Edited' }

function answerInBrief({ question, answer }) {
  return `Clarification for “${question}” — ${answer}`
}

function briefWithAnswers(brief, answers) {
  if (!answers.length) return brief
  return [brief.trim(), ...answers.map(answerInBrief)].join('\n\n')
}

function responseError(payload) {
  return new Error(typeof payload.detail === 'string' ? payload.detail : 'Check your input and try again.')
}

async function readOperation(response, onProgress, onPreview) {
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) throw new Error('The progress connection closed before the operation finished. Reopen the project to check its status.')
      buffer += decoder.decode(value, { stream: true })
      const lines = buffer.split('\n')
      buffer = lines.pop()
      for (const line of lines) {
        if (!line) continue
        const event = JSON.parse(line)
        if (event.type === 'progress') onProgress(event.message)
        else if (event.type === 'preview') onPreview?.(event.data)
        else if (event.type === 'error') throw responseError(event.data)
        else if (event.type === 'result') return event.data
      }
    }
  } finally {
    reader.releaseLock()
  }
}

async function api(path, data, onProgress, onPreview) {
  const response = await fetch('/api/projects' + path, data === undefined ? {} : {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: onProgress ? 'application/x-ndjson' : 'application/json' },
    body: JSON.stringify(data),
  })
  if (onProgress && response.headers.get('content-type')?.includes('application/x-ndjson')) {
    return readOperation(response, onProgress, onPreview)
  }
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw responseError(payload)
  }
  return response.json()
}

function Architecture({ project, onValidate, onRebuild, onGenerate, busy }) {
  const { tables, routes, pages, constraints = [], open_questions: questions, traceability, sql, openapi } = project.architecture
  const report = project.validation
  const [traceFilter, setTraceFilter] = useState('')
  const visibleTrace = traceability?.filter(item => `${item.requirement_id} ${item.text}`.toLowerCase().includes(traceFilter.toLowerCase()))
  const trace = ids => <small className="trace">Requirements {ids.join(', ')}</small>
  function download(filename, contents, type) {
    const url = URL.createObjectURL(new Blob([contents], { type }))
    const link = document.createElement('a')
    link.href = url
    link.download = filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <section className="architecture" aria-label="Architecture artifact">
    <section className="architecture-handoff" aria-labelledby="handoff-title">
      <h2 id="handoff-title">Developer handoff</h2>
      {questions.length > 0 && <p>{questions.length} open {questions.length === 1 ? 'design decision' : 'design decisions'} before implementation.</p>}
      <div className="handoff-actions">
        {routes.length > 0 && <button type="button" className="primary" disabled={busy} onClick={async () => {
          const result = await onGenerate()
          if (result) download(result.filename, Uint8Array.from(atob(result.archive), char => char.charCodeAt(0)), 'application/zip')
        }}>Generate application ZIP</button>}
        {sql && <button type="button" className="secondary" onClick={() => download('schema.sql', sql, 'text/plain')}>Download PostgreSQL schema</button>}
        {openapi && <button type="button" className="secondary" onClick={() => download('openapi.json', JSON.stringify(openapi, null, 2), 'application/json')}>Download OpenAPI contract</button>}
        <button type="button" className="secondary" onClick={() => {
          const artifact = { projectId: project.id, requirements: project.requirements, ...project.architecture, validation: report }
          download('srds-architecture.json', JSON.stringify(artifact, null, 2), 'application/json')
        }}>Download blueprint JSON</button>
        {!sql && <button type="button" className="primary" onClick={onRebuild} disabled={busy}>Build typed handoff</button>}
      </div>
      {!sql && report && <p>Upgrading this blueprint clears its prior sandbox report. Run validation again afterward.</p>}
      {traceability && <nav aria-label="Blueprint sections">
        <a href="#architecture-schema">Database</a><a href="#architecture-api">API</a>
        <a href="#architecture-pages">Pages</a><a href="#architecture-trace">Traceability</a>
        <a href="#sandbox-title">Sandbox</a>
      </nav>}
    </section>
    <section id="architecture-schema" tabIndex={-1}><h2>Database schema</h2>
      {tables.length === 0 && <p>No matching schema. Review the open design decisions.</p>}
      {tables.map(table => <article key={table.name}><strong><code>{table.name}</code></strong>
        {table.columns ? <ul className="schema-columns">{table.columns.map(column => <li key={column.name}>
          <code>{column.name}</code><span>{column.type}</span>
          {column.primary_key && <small>Primary key</small>}
          {column.references && <small>References {column.references.table}.{column.references.column}</small>}
        </li>)}</ul> : <ul>{table.fields.map(field => <li key={field}><code>{field}</code></li>)}</ul>}
        {trace(table.requirement_ids)}
      </article>)}
    </section>
    <section id="architecture-api" tabIndex={-1}><h2>API contract</h2>
      {routes.length === 0 && <p>No routes could be mapped.</p>}
      {routes.map(route => {
        const operation = openapi?.paths[route.path]?.[route.method.toLowerCase()]
        return <article key={route.method + route.path}><code>{route.method} {route.path}</code>
          {operation && <div className="api-response-list">{Object.entries(operation.responses).map(([status, response]) => <span key={status}>{status} · {response.description}</span>)}</div>}
          {trace(route.requirement_ids)}
        </article>
      })}
    </section>
    <section id="architecture-pages" tabIndex={-1}><h2>Application pages</h2>
      {pages.length === 0 && <p>No pages could be mapped.</p>}
      {pages.map(page => <article key={page.path}><code>{page.path}</code>{trace(page.requirement_ids)}</article>)}
    </section>
    {constraints.length > 0 && <section><h2>Data and workflow rules</h2>
      {constraints.map((constraint, index) => <article key={constraint.table + index}><code>{constraint.table}</code><p>{constraint.rule}</p>{trace(constraint.requirement_ids)}</article>)}
    </section>}
    {questions.length > 0 && <section><h2>Open design decisions</h2>
      {questions.map(question => <article key={question.requirement_id}><strong>{question.requirement_id}</strong> · {question.text}<p>{question.reason}</p></article>)}
    </section>}
    {traceability && <section id="architecture-trace" tabIndex={-1}>
      <h2>Requirement traceability</h2>
      <p>{traceability.filter(item => item.status === 'mapped').length}/{traceability.length} requirements mapped</p>
      <label htmlFor="architecture-search">Find a requirement</label>
      <input id="architecture-search" type="search" placeholder="Search by ID or text" value={traceFilter} onChange={event => setTraceFilter(event.target.value)}/>
      {traceFilter && <small role="status">{visibleTrace.length} matching requirements</small>}
      {visibleTrace.length === 0 && <p>No matching requirements.</p>}
      {visibleTrace.map(item => <details key={item.requirement_id}>
        <summary><strong>{item.requirement_id}</strong> · {item.status === 'mapped' ? 'Mapped' : 'Needs decision'} · {item.text}</summary>
        {item.reason && <p>{item.reason}</p>}
        {Object.entries({ Tables: item.tables, Routes: item.routes, Pages: item.pages, Rules: item.rules })
          .filter(([, entries]) => entries.length > 0).map(([label, entries]) => <div key={label}>
            <strong>{label}</strong><ul>{entries.map(entry => <li key={entry}>{entry}</li>)}</ul>
          </div>)}
      </details>)}
    </section>}
    <section aria-labelledby="sandbox-title">
      <h2 id="sandbox-title" tabIndex={-1}>Sandbox validation and repair</h2>
      <p>Runs tests for supported business rules in Docker. A failed check can trigger up to three targeted repair cycles.</p>
      <button className="primary" type="button" onClick={onValidate} disabled={busy}>{busy ? 'Running sandbox…' : 'Run sandbox validation'}</button>
      {report && <div className="sandbox-report" aria-live="polite">
        {report.status === 'no_mapped_tests' ? <p>No sandbox tests mapped to these requirements. Supported rules are double-booking prevention, unique SKUs, and nonnegative stock.</p> : <>
          <h3>{report.status === 'passed' ? 'Mapped tests passed' : 'Human review required'}</h3>
          <p>{report.covered_requirements.length}/{report.confirmed_requirements} confirmed requirements covered · {report.repair_cycles} repair cycles</p>
          <p>First run: {report.runs[0].results.filter(test => test.passed).length}/{report.runs[0].results.length} passed · Final run: {report.runs.at(-1).results.filter(test => test.passed).length}/{report.runs.at(-1).results.length} passed</p>
          {report.runs.map(run => <article key={run.cycle}><strong>{run.cycle ? `Repair cycle ${run.cycle}` : 'Initial run'}</strong>
            <ul>{run.results.map(test => <li key={test.rule}>{test.passed ? 'Passed' : 'Failed'} · {test.rule.replaceAll('_', ' ')} · {test.requirement_ids.join(', ')}</li>)}</ul>
            {run.repair_applied && <small>Applied repair: {run.repair_applied.replaceAll('_', ' ')}</small>}
          </article>)}
        </>}
      </div>}
    </section>
  </section>
}

function BuildTimeline({ messages, busy, failed }) {
  return <section className="card mini live-progress"><h2><Activity size={19}/> {busy ? 'Live progress' : 'Last run'}</h2>
    {messages.length ? <ol className="build-timeline">{messages.map((message, index) => {
      const state = index !== messages.length - 1 ? 'done' : busy ? 'active' : failed ? 'stopped' : 'done'
      return <li key={index} className={`build-step ${state}`} aria-current={state === 'active' ? 'step' : undefined}>
        <span className="step-marker" aria-hidden="true">{state === 'done' ? <Check size={13}/> : state === 'stopped' ? '!' : ''}</span>
        <span><span className="visually-hidden">{state === 'done' ? 'Complete. ' : state === 'stopped' ? 'Stopped. ' : 'In progress. '}</span>{message}</span>
      </li>
    })}</ol> : <p>Starting…</p>}
  </section>
}

function EnhancementPreview({ preview }) {
  if (!preview) return null
  return <section className="enhancement-review live-answer" aria-label="Live draft preview">
    <h2>Building your draft</h2>
    {preview.rewrite && <p className="stream-text">{preview.rewrite}</p>}
    {preview.questions.length > 0 && <section><h3>Questions about your brief</h3>
      <ul>{preview.questions.map((question, index) => <li key={index}>{question}</li>)}</ul>
    </section>}
    {preview.features.length > 0 && <section><h3>Suggested features</h3>
      <ul>{preview.features.map((feature, index) => <li key={index}>{feature}</li>)}</ul>
    </section>}
  </section>
}

function AgreementReadings({ readings, comparisons, pending }) {
  return <section className="card agreement-readings" aria-labelledby="reading-heading">
    <h2 id="reading-heading">Agreement readings</h2>
    <div className="reading-grid">{readings.map((reading, index) =>
      <details key={index} className={reading === null ? 'reading pending' : 'reading'} open={pending && reading !== null}>
        <summary><strong>Reading {index + 1}</strong><small>{reading === null ? (pending ? 'Waiting…' : 'Unavailable') : `${reading.length} extracted`}</small></summary>
        {reading === null ? <p>{pending ? 'Waiting for this reading to finish.' : 'This reading did not finish.'}</p>
          : reading.length ? <ul>{reading.map((text, position) => <li key={position}>{text}</li>)}</ul>
            : <p>No requirements found in this reading.</p>}
      </details>
    )}</div>
    {comparisons && <details className="reading-comparison">
      <summary>Matches by requirement</summary>
      {comparisons.length ? <ul>{comparisons.map(row => <li key={row.id}>
        <div><span className="req-id">{row.id}</span> {row.text}</div>
        <div className="reading-votes">{row.matches.map((match, index) => {
          const detail = row.details[index]
          return <details key={index} className="vote-detail">
            <summary><span>Reading {index + 1}</span><span className={match ? 'vote-match' : 'vote-miss'}>{match ? 'Match' : 'No match'}</span></summary>
            {detail.reason && <p className="vote-reason">{detail.reason}</p>}
            <dl className="vote-text">
              <div><dt>Original requirement</dt><dd>{row.text}</dd></div>
              <div><dt>{match ? 'Reading text' : 'Closest text in the reading'}</dt><dd>{detail.reading_text ?? 'No comparable text found.'}</dd></div>
            </dl>
          </details>
        })}</div>
      </li>)}</ul> : <p>No extracted requirements were eligible for comparison.</p>}
    </details>}
  </section>
}

function EnhancementReview({ result, selected, onApply, onToggle, onAddAnswers, savedAnswers, kind }) {
  const [answers, setAnswers] = useState(() => Object.fromEntries(
    result.questions.map((question, index) => [index, savedAnswers.find(item => item.question === question)?.answer ?? ''])
  ))
  const pendingAnswers = result.questions.flatMap((question, index) => {
    const answer = answers[index]?.trim()
    return answer ? [{ question, answer }] : []
  })
  return <section className="enhancement-review" aria-labelledby="enhancement-title">
    <h2 id="enhancement-title">Brief enhancement</h2>
    <div className="brief-comparison">
      <article><h3>Original brief</h3><p>{result.original}</p></article>
      <article><h3>Suggested rewrite</h3><p>{result.enhanced_brief}</p>
        <button type="button" className="secondary" onClick={onApply}>Use rewritten brief</button>
      </article>
    </div>
    {result.scope_notes?.length > 0 && <section className="scope-notes"><h3>Outside the supported template</h3>
      <ul>{result.scope_notes.map((note, index) => <li key={index}>{note}</li>)}</ul>
    </section>}
    {result.questions.length > 0 && <section><h3>Questions about your brief</h3>
      <div className="enhancement-questions">{result.questions.map((question, index) => <div key={index}>
        <label htmlFor={`enhancement-answer-${index}`}>{question}</label>
        <textarea id={`enhancement-answer-${index}`} rows="2" maxLength={700} placeholder="Enter your answer"
          aria-describedby={`enhancement-example-${index}`}
          value={answers[index] ?? ''} onChange={event => {
            const value = event.target.value
            setAnswers(current => ({ ...current, [index]: value }))
          }}/>
        <small className="answer-example" id={`enhancement-example-${index}`}>Example: {clarificationExample(question, kind)}</small>
      </div>)}</div>
      <button type="button" className="secondary" disabled={!pendingAnswers.length}
        onClick={() => onAddAnswers(pendingAnswers)}>{savedAnswers.length ? 'Update answers in brief' : 'Add answers to brief'}</button>
    </section>}
    {result.features.length > 0 && <section><h3>Suggested features</h3>
      <div className="enhancement-features">{result.features.map((feature, index) => <article key={index}>
        <strong>{feature.requirement}</strong>
        <p>{feature.reason}</p>
        <p><strong>Acceptance criterion</strong> · {feature.acceptance_criterion}</p>
        <button type="button" className="secondary" aria-pressed={selected.includes(index)} onClick={() => onToggle(index)}>
          {selected.includes(index) ? <Check size={17} aria-hidden="true"/> : <Plus size={17} aria-hidden="true"/>}
          {selected.includes(index) ? 'Selected' : 'Add feature'}
        </button>
      </article>)}</div>
    </section>}
  </section>
}

function App() {
  const [projects, setProjects] = useState([])
  const [trashed, setTrashed] = useState([])
  const [showTrash, setShowTrash] = useState(false)
  const [showProjectList, setShowProjectList] = useState(false)
  const [projectSearch, setProjectSearch] = useState('')
  const [trashLoading, setTrashLoading] = useState(false)
  const [project, setProject] = useState(null)
  const [kindOverride, setKindOverride] = useState(null)
  const [brief, setBrief] = useState('')
  const inferredKind = detectApplicationType(brief)
  const kind = kindOverride ?? inferredKind
  const [answer, setAnswer] = useState('')
  const [draft, setDraft] = useState([])
  const [busy, setBusy] = useState(false)
  const [enhancing, setEnhancing] = useState(false)
  const [enhancement, setEnhancement] = useState(null)
  const [briefAnswers, setBriefAnswers] = useState([])
  const [enhancementVersion, setEnhancementVersion] = useState(0)
  const [selectedFeatures, setSelectedFeatures] = useState([])
  const [agreementCheck, setAgreementCheck] = useState(false)
  const [checkingAgreement, setCheckingAgreement] = useState(false)
  const [localInference, setLocalInference] = useState(false)
  const [progressLog, setProgressLog] = useState([])
  const [preview, setPreview] = useState(null)
  const [liveReadings, setLiveReadings] = useState(null)
  const [runFailed, setRunFailed] = useState(false)
  const [error, setError] = useState('')
  const [previousView, setPreviousView] = useState(null)
  const currentStep = project ? activeStage[project.stage] : 0
  const step = previousView === 'brief' ? 0 : previousView === 'requirements' ? 3 : currentStep
  const question = project?.requirements.find(row => row.status === 'needs_clarification')
  const suggestions = (project?.suggestions ?? []).filter(text => !draft.some(row => row.suggestion === text || row.text === text))
  const invalidDraft = !draft.length || draft.some(row => !row.text.trim())
  useEffect(() => {
    api('').then(history => setProjects(items => [
      ...items, ...history.filter(entry => !items.some(item => item.id === entry.id)),
    ])).catch(() => setError('Project history could not be loaded. Check the API connection.'))
    fetch('/api/inference').then(response => response.ok ? response.json() : null)
      .then(settings => setLocalInference(settings?.local === true)).catch(() => {})
  }, [])

  function show(next) {
    setLiveReadings(null)
    setProject(next)
    setPreviousView(null)
    setAnswer('')
    setDraft(next.requirements.map(row => ({ ...row, key: row.id })))
    setProjects(items => [next, ...items.filter(item => item.id !== next.id)])
  }

  async function perform(operation) {
    setBusy(true)
    setError('')
    setProgressLog([])
    setLiveReadings(null)
    setRunFailed(false)
    try { show(await operation(appendProgress)) }
    catch (failure) { setError(failure.message); setRunFailed(true) }
    finally { setBusy(false) }
  }

  function appendProgress(message) {
    setProgressLog(items => [...items, message])
  }

  function updateLiveReadings(preview) {
    if (preview?.kind === 'agreement') setLiveReadings(preview.readings)
  }

  function newProject() {
    setShowProjectList(false)
    setLiveReadings(null)
    setProject(null)
    setPreviousView(null)
    setBrief('')
    setKindOverride(null)
    setError('')
    setProgressLog([])
    setEnhancement(null)
    setBriefAnswers([])
    setSelectedFeatures([])
    setAgreementCheck(false)
  }

  async function toggleTrash() {
    setShowTrash(!showTrash)
    if (showTrash) return
    setTrashLoading(true)
    try { setTrashed(await api('?deleted=true')) }
    catch (failure) { setError(failure.message) }
    finally { setTrashLoading(false) }
  }

  async function changeTrash(item, deleting) {
    if (deleting && !window.confirm('Move this project to Trash? You can restore it later.')) return
    setBusy(true)
    setError('')
    try {
      await api('/' + item.id + (deleting ? '/delete' : '/restore'), {})
      if (deleting) {
        setProjects(items => items.filter(entry => entry.id !== item.id))
        setTrashed(items => [{ id: item.id, brief: item.brief }, ...items.filter(entry => entry.id !== item.id)])
        newProject()
      } else {
        setTrashed(items => items.filter(entry => entry.id !== item.id))
        setProjects(items => [item, ...items.filter(entry => entry.id !== item.id)])
      }
    } catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }

  function clearEnhancement() {
    setEnhancement(null)
    setSelectedFeatures([])
  }

  function goBack() {
    setError('')
    if (currentStep === 4 && !previousView) {
      setPreviousView('requirements')
      return
    }
    setBrief(project.brief)
    setKindOverride(project.kind)
    setAgreementCheck(false)
    setBriefAnswers([])
    clearEnhancement()
    setPreviousView('brief')
  }

  function updateBrief(nextBrief) {
    if ((kindOverride ?? detectApplicationType(nextBrief)) !== kind) clearEnhancement()
    setBrief(nextBrief)
  }

  function selectKind(override) {
    if ((override ?? inferredKind) !== kind) clearEnhancement()
    setKindOverride(override)
  }

  async function getEnhancement() {
    const original = brief
    setError('')
    setBusy(true)
    setEnhancing(true)
    setProgressLog([])
    setLiveReadings(null)
    setRunFailed(false)
    setPreview(null)
    try {
      const result = await api('/enhance', { kind, brief: original }, appendProgress, setPreview)
      setEnhancement({ ...result, original })
      setEnhancementVersion(version => version + 1)
      setSelectedFeatures([])
    } catch (failure) {
      setError(failure.message)
      setRunFailed(true)
    } finally {
      setEnhancing(false)
      setPreview(null)
      setBusy(false)
    }
  }

  async function generateApplication() {
    setBusy(true)
    setError('')
    setProgressLog([])
    setRunFailed(false)
    try {
      return await api('/' + project.id + '/application', { revision: project.revision }, appendProgress)
    } catch (failure) {
      setError(failure.message)
      setRunFailed(true)
      return null
    } finally {
      setBusy(false)
    }
  }

  function addBriefAnswers(answers) {
    const updated = new Map(briefAnswers.map(item => [item.question, item]))
    for (const item of answers) updated.set(item.question, item)
    const source = briefAnswers.reduce((current, item) => current.replace('\n\n' + answerInBrief(item), ''), brief)
    const revised = [...updated.values()]
    const combined = briefWithAnswers(source, revised)
    if (combined.length > 5000) {
      setError('These answers would exceed the 5,000-character limit. Shorten your brief or answers and try again.')
      return false
    }
    setError('')
    setBriefAnswers(revised)
    updateBrief(combined)
    return true
  }

  function applyRewrittenBrief() {
    const combined = briefWithAnswers(enhancement.enhanced_brief, briefAnswers)
    if (combined.length > 5000) {
      setError('The rewrite and saved answers exceed 5,000 characters. You can edit the current brief directly.')
      return
    }
    setError('')
    updateBrief(combined)
  }

  function requestDraftAction(action) {
    return perform(progress => api('/' + project.id + '/' + action, {
      revision: project.revision, requirements: draft.map(({ id, text }) => ({ id, text })),
    }, progress, updateLiveReadings))
  }

  async function checkDraftAgreement() {
    setCheckingAgreement(true)
    try { await requestDraftAction('agreement') }
    finally { setCheckingAgreement(false) }
  }

  function extract(checkAgreement) {
    if (!kind || !brief.trim()) return
    const selected = selectedFeatures.map(index => {
      const { requirement, acceptance_criterion } = enhancement.features[index]
      return { requirement, acceptance_criterion }
    })
    const existing = previousView === 'brief' && project.kind === kind ? project.accepted_features ?? [] : []
    const accepted_features = [...selected, ...existing].slice(0, 8)
    return perform(progress => api('', { kind, brief, accepted_features, agreement_check: checkAgreement }, progress, updateLiveReadings))
  }

  function submit(event) {
    event.preventDefault()
    if (step === 4) return
    if (step === 0) return extract(agreementCheck)
    if (previousView === 'requirements') {
      setPreviousView(null)
      return
    }
    if (question) return perform(progress => api('/' + project.id + '/answer', { revision: project.revision, answer }, progress))
    if (step === 3) return perform(progress => api('/' + project.id + '/design', { revision: project.revision }, progress))
    return requestDraftAction('confirm')
  }

  const query = projectSearch.trim().toLowerCase()
  const visibleProjects = projects.filter(item => item.brief.toLowerCase().includes(query))
  const savedAgreement = !previousView && project?.agreement_metrics
  const showLiveReadings = liveReadings && (busy || runFailed)

  return <div className="shell">
    <a className="skip" href="#main">Skip to workspace</a>
    <aside className="sidebar" aria-label="Project navigation">
      <div className="brand"><span><Workflow size={21} aria-hidden="true"/></span><div>SRDS Studio</div></div>
      <button className="new" onClick={newProject} disabled={busy}><Plus size={18}/> New project</button>
      <button type="button" className="project-list-toggle" aria-expanded={showProjectList} aria-controls="project-list" onClick={() => setShowProjectList(open => !open)}>
        <Folder size={16} aria-hidden="true"/> Projects <ChevronRight size={16} aria-hidden="true"/>
      </button>
      <div id="project-list" className={showProjectList ? 'project-list is-open' : 'project-list'}>
        <h2 className="nav-label">{showTrash ? 'Trash' : 'Recent projects'}</h2>
        {!showTrash && projects.length > 0 && <label className="project-search">
          <Search size={16} aria-hidden="true"/><span className="visually-hidden">Find a project</span>
          <input type="search" placeholder="Find a project" value={projectSearch} onChange={event => setProjectSearch(event.target.value)} />
        </label>}
        <div className="history">
          {showTrash ? <>
            {trashLoading ? <p>Loading…</p> : !trashed.length && <p>Trash is empty.</p>}
            {trashed.map(item => <div className="trash-item" key={item.id}><span title={item.brief}>{item.brief}</span><button type="button" disabled={busy} aria-label={`Restore ${item.brief}`} onClick={() => changeTrash(item, false)}>Restore</button></div>)}
          </> : <>
            {!visibleProjects.length && <p role="status">{projects.length ? 'No matching projects.' : 'No saved projects yet.'}</p>}
            {visibleProjects.map(item => <button key={item.id} title={item.brief} disabled={busy} aria-current={project?.id === item.id ? 'page' : undefined} onClick={async () => { await perform(() => api('/' + item.id)); setShowProjectList(false) }}>
              <span className="project-icon"><Folder size={16} aria-hidden="true"/></span><span className="project-title">{item.brief}</span><ChevronRight className="project-arrow" size={14} aria-hidden="true"/>
            </button>)}
          </>}
        </div>
        <button type="button" className="trash-toggle" aria-pressed={showTrash} disabled={busy || trashLoading} onClick={toggleTrash}>{showTrash ? <ArrowLeft size={16}/> : <Trash2 size={16}/>} {showTrash ? 'Back to projects' : 'Trash'}</button>
      </div>
    </aside>
    <main id="main">
      <header className="top"><div>Projects <ChevronRight size={15}/> <strong>{project ? kinds[project.kind].title + ' project' : 'New project'}</strong></div>
        {project && <button type="button" className="delete-project" disabled={busy} onClick={() => changeTrash(project, true)}><Trash2 size={16}/> Delete project</button>}
      </header>
      <div className="page">
        {project && <div className="project-back">
          {previousView !== 'brief' && <button type="button" className="secondary" onClick={goBack} disabled={busy}>
            <ArrowLeft size={17} aria-hidden="true"/> {currentStep === 4 && !previousView ? 'Back to requirements' : 'Back to brief'}
          </button>}
          {previousView && <button type="button" className="text-button" onClick={() => { setPreviousView(null); setError('') }} disabled={busy}>Return to current step</button>}
        </div>}
        <div className="intro">
          <div className="intro-copy">
            <h1>{previousView === 'brief' ? 'Edit project brief' : ['Start a new project', 'Clarify your requirements', 'Review requirements', 'Requirements confirmed', 'Application architecture'][step]}</h1>
            <p>{previousView === 'brief' ? 'Create a revised draft from this brief. Your saved project stays available.' : ['Describe a booking or inventory app in your own words.', 'Answer the question below to move on.', 'Edit the draft until it reflects what your application needs.', 'Turn your confirmed requirements into a technical blueprint.', 'Review the proposed database, API, and pages before generating your application.'][step]}</p>
          </div>
        <div className="visually-hidden" role="status">{busy ? progressLog.at(-1) ?? 'Working on your request' : stages[step]}</div>
        <ol className="steps" aria-label="Project progress">{stages.map((label, index) => {
          const skipped = index === 1 && step > 1 && !project.clarifications?.length
          return <li key={label} className={index <= step && !skipped ? 'reached' : ''} aria-current={index === step ? 'step' : undefined}><span className="stage-marker" aria-hidden="true">{index < step && !skipped ? <Check size={15}/> : index + 1}</span>{skipped ? 'Clarification skipped' : label}</li>
        })}</ol>
        </div>
        {(showLiveReadings || savedAgreement?.readings) && <AgreementReadings
          readings={showLiveReadings ? liveReadings : savedAgreement.readings}
          comparisons={showLiveReadings ? null : savedAgreement.comparisons}
          pending={Boolean(showLiveReadings && busy)}
        />}
        <div className="columns">
          <section key={step} className="card work workflow-panel" aria-label={stages[step]}>
            {error && <div className="error" role="alert">{error}</div>}
            <form onSubmit={submit} aria-busy={busy}>
              {step === 0 && <>
                <div className="label-row"><label htmlFor="brief">Project brief</label></div>
                <textarea id="brief" placeholder="Describe who will use the app, what they need to do, and any rules to follow." value={brief} maxLength={5000} onChange={event => updateBrief(event.target.value)} rows="5" disabled={busy} required/>
                <div className="count">{brief.length.toLocaleString()} / 5,000</div>
                <fieldset disabled={busy}><legend>Application type</legend><div className="choices">{Object.entries(kinds).map(([value, data]) => <label className={kind === value ? 'selected' : ''} key={value}><input type="radio" name="kind" value={value} checked={kind === value} onChange={() => selectKind(value)}/><span className="choice-icon"><data.icon size={20} aria-hidden="true"/></span><span className="choice-copy"><strong>{data.title}</strong><small>{data.detail}</small></span></label>)}</div>
                  <div className="type-selection">
                    <small role="status">{kindOverride ? `Selected manually: ${kinds[kindOverride].title}` : inferredKind ? `Detected from brief: ${kinds[inferredKind].title}` : 'Describe a Booking or Inventory CRUD web app, or select its type above.'}</small>
                    {kindOverride && <button type="button" className="text-button" onClick={() => selectKind(null)}>Use auto-detection</button>}
                  </div>
                </fieldset>
                <div className="enhance-tools">
                  <button type="button" className="secondary" disabled={busy || !brief.trim() || !kind} onClick={getEnhancement}>{enhancing ? 'Enhancing…' : 'Enhance'}</button>
                  <small>{localInference ? 'Optional. Uses the model running on this computer.' : 'Optional. Sends this brief to an external AI service for a rewrite and feature suggestions.'}</small>
                </div>
                <label className="agreement-toggle">
                  <input type="checkbox" checked={agreementCheck} disabled={busy} onChange={event => setAgreementCheck(event.target.checked)}/>
                  <span>Check agreement across five interpretations
                    <small>{localInference ? 'Runs five readings on this computer when you extract.' : 'Sends your brief to an external AI service for five readings when you extract.'} If fewer than three readings match a requirement, we’ll ask you to clarify it.</small>
                  </span>
                </label>
                {enhancing && <EnhancementPreview preview={preview}/>}
                {!enhancing && enhancement && <fieldset className="enhancement-fieldset" disabled={busy}><EnhancementReview key={enhancementVersion} result={enhancement} selected={selectedFeatures} savedAnswers={briefAnswers} kind={kind}
                  onApply={applyRewrittenBrief}
                  onAddAnswers={addBriefAnswers}
                  onToggle={index => setSelectedFeatures(items => items.includes(index) ? items.filter(item => item !== index) : [...items, index])}
                /></fieldset>}
              </>}
              {question && <>
                <div className="section-label"><CircleHelp size={18}/> {question.id} · {project.requirements.filter(row => row.status === 'needs_clarification').length} open</div>
                <h2>{question.question}</h2>
                <p>{question.text}</p>
                {question.agreement && <p>{question.agreement.matches} of {question.agreement.total} readings matched this requirement.</p>}
                <div className="answers">{question.options.map(option => <button key={option} type="button" aria-pressed={answer === option} className={answer === option ? 'option selected' : 'option'} onClick={() => setAnswer(option)}>{option}<ChevronRight size={16}/></button>)}</div>
                <label htmlFor="answer">Your answer</label><textarea id="answer" value={answer} maxLength={5000} rows="3" placeholder="Choose an option or enter your own answer" aria-describedby="answer-example" onChange={event => setAnswer(event.target.value)} required/>
                <small className="answer-example" id="answer-example">Example: {clarificationExample(question.question + ' ' + question.text, project.kind)}</small>
              </>}
              {(step === 2 || step === 3) && <div className="requirements">
                {step === 2 && <div className="review-agreement">
                  <button type="button" className="secondary" disabled={busy || invalidDraft} onClick={checkDraftAgreement}>
                    {checkingAgreement ? 'Checking agreement…' : 'Check agreement'}
                  </button>
                  <small>{localInference ? 'Checks the saved brief on this computer.' : 'Sends the saved brief to an external AI service.'} Your edits are saved, and low agreement can trigger a question.</small>
                </div>}
                {(step === 2 ? draft : project.requirements).map((row, index) => <div className="requirement" key={row.key ?? row.id}>
                  <div className="row-heading"><span className="req-id">{row.id ?? 'New'}</span><span>{status[row.status]}{row.agreement && ` · ${row.agreement.matches}/${row.agreement.total} matches`}</span>{step === 2 && <button className="icon-button" type="button" disabled={busy} aria-label={'Remove requirement ' + (index + 1)} onClick={() => setDraft(items => items.filter(item => item.key !== row.key))}><Trash2 size={16}/></button>}</div>
                  {step === 2 ? <><textarea aria-label={'Requirement ' + (index + 1)} rows="2" readOnly={busy} required maxLength={5000} value={row.text} onChange={event => setDraft(items => items.map(item => item.key === row.key ? { ...item, text: event.target.value } : item))}/>{row.status === 'assumed' && <small>Assumed · verify before confirming</small>}</> : <><p>{row.text}</p><small>{status[row.status]}</small></>}
                </div>)}
                {step === 2 && <button type="button" className="secondary" disabled={busy || draft.length >= 50} onClick={() => setDraft(items => [...items, { key: crypto.randomUUID(), text: '' }])}><Plus size={17}/> Add requirement</button>}
                {step === 2 && suggestions.length > 0 && <section className="suggestions" aria-labelledby="suggestion-heading">
                  <h2 id="suggestion-heading">Suggested requirements</h2>
                  <p>Based on your brief. Add the ones you want in your project.</p>
                  <ul>{suggestions.map(text => <li key={text}><span>{text}</span><button type="button" className="secondary" aria-label={'Add suggestion: ' + text} disabled={busy || draft.length >= 50} onClick={() => setDraft(items => [...items, { key: crypto.randomUUID(), text, suggestion: text }])}><Plus size={16} aria-hidden="true"/> Add</button></li>)}</ul>
                </section>}
              </div>}
              {step === 4 && <Architecture key={project.id} project={project} busy={busy} onGenerate={generateApplication}
                onValidate={() => perform(progress => api('/' + project.id + '/validate', { revision: project.revision }, progress))}
                onRebuild={() => perform(progress => api('/' + project.id + '/design', { revision: project.revision }, progress))}/>}
              {step < 4 && <div className="actions">
                {step === 0 && agreementCheck && error && <button type="button" className="secondary" disabled={busy || !brief.trim() || !kind}
                  onClick={() => { setAgreementCheck(false); extract(false) }}>Extract without agreement check</button>}
                <button className="primary" disabled={busy || (step === 0 && (!brief.trim() || !kind)) || (step === 1 && !answer.trim()) || (step === 2 && invalidDraft)}>
                  {busy && !enhancing && !checkingAgreement ? (step === 0 ? (agreementCheck ? 'Checking agreement…' : 'Extracting requirements…') : 'Saving…') : previousView === 'brief' ? 'Create revised draft' : previousView === 'requirements' ? 'Return to architecture' : ['Extract requirements', 'Save answer', 'Confirm requirements', 'Generate architecture'][step]}<ArrowRight size={17}/>
                </button>
              </div>}
            </form>
          </section>
          <aside className="details" aria-label="Workflow details">
            {(busy || progressLog.length > 0) && <BuildTimeline messages={progressLog} busy={busy} failed={runFailed}/>}
            {project ? <section className="card mini"><h2><Activity size={19}/> Project activity</h2>
              <ul className="timeline" aria-live="polite">{project.events.map((event, index) => <li key={index}><i/><div>{event.message}<small><time dateTime={event.at}>{new Date(event.at).toLocaleString([], { dateStyle: 'medium', timeStyle: 'short' })}</time></small></div></li>)}</ul>
            </section> : <section className="card mini brief-guide"><h2><CircleHelp size={19}/> What to include</h2>
              <dl><dt>People</dt><dd>Who uses the app? For example, patients and reception staff.</dd>
                <dt>Tasks</dt><dd>What should they be able to do? For example, book or reschedule a visit.</dd>
                <dt>Rules</dt><dd>What limits apply? For example, only one booking per time slot.</dd></dl>
            </section>}
            {project?.agreement_metrics?.samples ? <section className="card mini agreement-summary"><h2>Agreement results</h2>
              {project.agreement_metrics.reference_count > 0 ? <dl>
                <div><dt>Requirements matched by at least 3 of 5 readings</dt><dd>{project.agreement_metrics.consensus_matches}/{project.agreement_metrics.reference_count}</dd></div>
                <div><dt>Matched by the first reading</dt><dd>{project.agreement_metrics.single_sample_matches}/{project.agreement_metrics.reference_count}</dd></div>
              </dl> : <p>No extracted requirements were eligible for comparison.</p>}
            </section> : null}
          </aside>
        </div>
      </div>
    </main>
  </div>
}
createRoot(document.getElementById('root')).render(<App/>)
