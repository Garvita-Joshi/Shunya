import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AlertTriangle,
  CheckCircle2,
  Code2,
  Download,
  FileJson,
  FileSpreadsheet,
  Sparkles,
  Upload,
  X,
} from 'lucide-react'
import { generateCustomDataset, validateCustomDataset } from '../api'
import {
  SAMPLE_GUESTS_CSV,
  SAMPLE_JSON_DATASET,
  SAMPLE_TABLES_CSV,
  buildAutoTables,
  downloadTextFile,
  normalizeDatasetJson,
  parseGuestsCsv,
  parseTablesCsv,
  summarizeDataset,
} from '../utils/datasetUtils'

export default function DatasetModal({ isOpen, onClose, activePhase, onLoadDataset }) {
  const [tab, setTab] = useState('upload') // 'upload' | 'paste' | 'generate'
  const [datasetName, setDatasetName] = useState('')
  const [targetPhase, setTargetPhase] = useState(activePhase || 'phase1')

  // Upload tab state
  const [isDragging, setIsDragging] = useState(false)
  const [uploadedFileName, setUploadedFileName] = useState('')
  const [uploadKind, setUploadKind] = useState(null) // 'json' | 'csv' | null
  const [parsedJsonProblem, setParsedJsonProblem] = useState(null)
  const [csvGuests, setCsvGuests] = useState(null)
  const [csvTables, setCsvTables] = useState(null)
  const [csvTablesFileName, setCsvTablesFileName] = useState('')
  const [autoTableConfig, setAutoTableConfig] = useState({
    capacityPerTable: 10,
    extraBufferTables: 1,
    accessibleCount: 3,
    heaterCount: 5,
  })
  const mainFileInputRef = useRef(null)
  const tablesFileInputRef = useRef(null)

  // Paste tab state
  const [pasteText, setPasteText] = useState('')

  // Generate tab state
  const [genForm, setGenForm] = useState({
    name: '',
    numGuests: 30,
    numTables: 4,
    tableCapacity: 10,
    seed: 101,
  })
  const [generatedProblem, setGeneratedProblem] = useState(null)
  const [generating, setGenerating] = useState(false)

  // Shared status
  const [parseError, setParseError] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (isOpen) {
      setTargetPhase(activePhase || 'phase1')
      setParseError(null)
    }
  }, [isOpen, activePhase])

  // Escape key closes modal
  useEffect(() => {
    if (!isOpen) return
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  // Compute current candidate problem based on active tab
  const candidate = useMemo(() => {
    if (tab === 'upload') {
      if (uploadKind === 'json' && parsedJsonProblem) {
        return {
          problem: {
            ...parsedJsonProblem,
            name: datasetName.trim() || parsedJsonProblem.name || 'Uploaded JSON Dataset',
          },
          error: null,
        }
      }
      if (uploadKind === 'csv' && csvGuests) {
        const totalSpaceNeeded = csvGuests.reduce(
          (sum, g) => sum + Math.max(1, Number(g.space_required || 1)),
          0
        )
        const tables =
          csvTables ||
          buildAutoTables({
            guestCount: csvGuests.length,
            totalSpaceNeeded,
            ...autoTableConfig,
          })
        return {
          problem: {
            name: datasetName.trim() || uploadedFileName.replace(/\.csv$/i, '') || 'Uploaded CSV Dataset',
            weights: {
              family_split: 100,
              elderly_no_heater: 50,
              guest_movement: 200,
              vip_distance: 0,
              warm_preference: 15,
            },
            guests: csvGuests,
            tables,
          },
          error: null,
        }
      }
      return { problem: null, error: null }
    }

    if (tab === 'paste') {
      if (!pasteText.trim()) return { problem: null, error: null }
      try {
        const raw = JSON.parse(pasteText)
        const normalized = normalizeDatasetJson(
          raw,
          datasetName.trim() || 'Pasted JSON Dataset'
        )
        if (datasetName.trim()) normalized.name = datasetName.trim()
        return { problem: normalized, error: null }
      } catch (err) {
        return { problem: null, error: err.message }
      }
    }

    if (tab === 'generate') {
      if (!generatedProblem) return { problem: null, error: null }
      return {
        problem: {
          ...generatedProblem,
          name: datasetName.trim() || generatedProblem.name,
        },
        error: null,
      }
    }

    return { problem: null, error: null }
  }, [
    tab,
    uploadKind,
    parsedJsonProblem,
    csvGuests,
    csvTables,
    autoTableConfig,
    datasetName,
    uploadedFileName,
    pasteText,
    generatedProblem,
  ])

  const summary = useMemo(
    () => (candidate.problem ? summarizeDataset(candidate.problem) : null),
    [candidate.problem]
  )

  const handleMainFile = async (file) => {
    if (!file) return
    setParseError(null)
    const name = file.name || 'dataset'
    const lower = name.toLowerCase()
    try {
      const text = await file.text()
      if (lower.endsWith('.json')) {
        const raw = JSON.parse(text)
        const normalized = normalizeDatasetJson(raw, name.replace(/\.json$/i, ''))
        setUploadKind('json')
        setParsedJsonProblem(normalized)
        setCsvGuests(null)
        setCsvTables(null)
        setCsvTablesFileName('')
        setUploadedFileName(name)
        setDatasetName(normalized.name)
      } else if (lower.endsWith('.csv')) {
        const guests = parseGuestsCsv(text)
        const wcCount = guests.filter((g) => g.wheelchair).length
        const gpCount = guests.filter((g) => g.grandparent).length
        const elderlyCount = guests.filter((g) => g.elderly || g.grandparent).length
        const warmPrefCount = guests.filter((g) => g.prefers_warm).length
        const cap = guests.length >= 30 ? 10 : 8
        const neededTables = Math.max(
          1,
          Math.ceil(
            guests.reduce((s, g) => s + Math.max(1, Number(g.space_required || 1)), 0) / cap
          )
        )
        setUploadKind('csv')
        setCsvGuests(guests)
        setParsedJsonProblem(null)
        setUploadedFileName(name)
        setDatasetName(name.replace(/\.csv$/i, ''))
        setAutoTableConfig({
          capacityPerTable: cap,
          extraBufferTables: guests.length >= 30 ? 1 : 0,
          accessibleCount: Math.max(1, Math.ceil(wcCount / 2)),
          heaterCount: Math.max(
            1,
            Math.min(
              neededTables,
              warmPrefCount > guests.length / 2
                ? Math.max(2, neededTables - 1)
                : Math.ceil(Math.max(gpCount, elderlyCount) / Math.max(1, Math.floor(cap * 0.6)))
            )
          ),
        })
      } else {
        throw new Error('Unsupported file type. Please upload a .json or .csv file.')
      }
    } catch (err) {
      setParseError(err.message)
      setUploadKind(null)
      setParsedJsonProblem(null)
      setCsvGuests(null)
    }
  }

  const handleTablesCsvFile = async (file) => {
    if (!file) return
    setParseError(null)
    try {
      const text = await file.text()
      const tables = parseTablesCsv(text)
      setCsvTables(tables)
      setCsvTablesFileName(file.name)
    } catch (err) {
      setParseError(`Tables CSV error: ${err.message}`)
    }
  }

  const handleGeneratePreview = async (e) => {
    e.preventDefault()
    setGenerating(true)
    setParseError(null)
    try {
      const safeGuests = Math.max(2, Number(genForm.numGuests) || 2)
      const safeCap = Math.max(2, Number(genForm.tableCapacity) || 10)
      const safeTables = Math.max(1, Number(genForm.numTables) || Math.ceil((safeGuests * 1.1) / safeCap))
      const res = await generateCustomDataset({
        name: genForm.name || datasetName,
        numGuests: safeGuests,
        numTables: safeTables,
        tableCapacity: safeCap,
        seed: Math.max(0, Number(genForm.seed) || 0),
      })
      setGeneratedProblem(res.problem)
      setDatasetName(res.problem.name)
    } catch (err) {
      setParseError(err.message)
    } finally {
      setGenerating(false)
    }
  }

  const handleConfirmLoad = async () => {
    if (!candidate.problem) return
    setSubmitting(true)
    setParseError(null)
    try {
      const validated = await validateCustomDataset(candidate.problem)
      const sourceLabel =
        tab === 'generate'
          ? 'Generated'
          : tab === 'paste'
            ? 'Pasted JSON'
            : uploadKind === 'csv'
              ? 'CSV Upload'
              : 'JSON Upload'

      onLoadDataset({
        id: `custom_${Date.now()}`,
        title: validated.problem.name || 'Custom Dataset',
        source: sourceLabel,
        createdAt: new Date().toISOString(),
        problem: validated.problem,
        targetPhase,
      })
      onClose()
    } catch (err) {
      setParseError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  if (!isOpen) return null

  const activeError = parseError || candidate.error

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-[#33101d]/60 backdrop-blur-xs p-4"
      onClick={onClose}
    >
      <div
        className="w-full max-w-3xl max-h-[90vh] flex flex-col rounded-2xl border border-[#dfb89e] bg-[#fffaf5] shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="jaipur-ribbon h-1.5 w-full shrink-0" />
        {/* Modal Header featuring Image 3: Royal Elephant */}
        <div className="jaipur-card-header px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3.5">
            <div className="h-12 w-10 jharokha-frame overflow-hidden border-2 border-[#d97706] shadow-sm shrink-0 bg-[#f6b8c4]">
              <img
                src="/jaipur/03-royal-elephant.jpg"
                alt="Royal Baraat Elephant"
                className="h-full w-full object-cover object-top scale-110"
              />
            </div>
            <div>
              <h2 className="font-royal text-xl font-bold text-[#7a1837]">
                Welcome the Baraat — Upload or Load Dataset
              </h2>
              <p className="text-xs text-[#7c5647]">
                Import your own JSON or CSV wedding guest list, paste JSON directly, or generate a custom scale dataset.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-[#8c6454] hover:bg-[#f4e0d2] hover:text-[#5a1730] transition cursor-pointer"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {/* Mode Tabs */}
        <div className="px-6 pt-3 border-b border-[#e5cab7] bg-[#fbf1e8]/75 flex items-center justify-between flex-wrap gap-3">
          <div className="flex gap-1">
            {[
              { id: 'upload', label: 'Upload File (JSON / CSV)', icon: FileSpreadsheet },
              { id: 'paste', label: 'Paste JSON', icon: Code2 },
              { id: 'generate', label: 'Generate Custom', icon: Sparkles },
            ].map((item) => {
              const Icon = item.icon
              const active = tab === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setTab(item.id)
                    setParseError(null)
                  }}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-2.5 text-xs font-semibold border-b-2 transition cursor-pointer ${
                    active
                      ? 'border-[#9f1d45] text-[#9f1d45] bg-[#fffaf5] rounded-t-lg'
                      : 'border-transparent text-[#7c5647] hover:text-[#4a1a28]'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              )
            })}
          </div>

          <div className="pb-2 flex items-center gap-2 text-[11px]">
            <span className="text-slate-400">Templates:</span>
            <button
              type="button"
              onClick={() =>
                downloadTextFile(
                  'sample_wedding_dataset.json',
                  JSON.stringify(SAMPLE_JSON_DATASET, null, 2),
                  'application/json'
                )
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 transition"
            >
              <Download className="h-3 w-3" /> JSON
            </button>
            <button
              type="button"
              onClick={() =>
                downloadTextFile('sample_guests.csv', SAMPLE_GUESTS_CSV, 'text/csv')
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 transition"
            >
              <Download className="h-3 w-3" /> Guests CSV
            </button>
            <button
              type="button"
              onClick={() =>
                downloadTextFile('sample_tables.csv', SAMPLE_TABLES_CSV, 'text/csv')
              }
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-1 font-medium text-slate-700 hover:bg-slate-100 transition"
            >
              <Download className="h-3 w-3" /> Tables CSV
            </button>
          </div>
        </div>

        {/* Scrollable Body */}
        <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">
          {/* Dataset Name Override */}
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Dataset Name
            </label>
            <input
              type="text"
              placeholder="e.g., Mehta-Kapoor Sangeet Night (60 guests)"
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/15 focus:outline-none"
            />
          </div>

          {/* TAB 1: UPLOAD FILE */}
          {tab === 'upload' && (
            <div className="space-y-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  setIsDragging(true)
                }}
                onDragLeave={() => setIsDragging(false)}
                onDrop={(e) => {
                  e.preventDefault()
                  setIsDragging(false)
                  const file = e.dataTransfer.files?.[0]
                  if (file) handleMainFile(file)
                }}
                onClick={() => mainFileInputRef.current?.click()}
                className={`cursor-pointer rounded-xl border-2 border-dashed p-7 text-center transition ${
                  isDragging
                    ? 'border-indigo-500 bg-indigo-50/70'
                    : uploadedFileName
                      ? 'border-emerald-300 bg-emerald-50/40'
                      : 'border-slate-300 bg-slate-50/60 hover:border-indigo-400 hover:bg-indigo-50/30'
                }`}
              >
                <input
                  ref={mainFileInputRef}
                  type="file"
                  accept=".json,.csv,application/json,text/csv"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) handleMainFile(f)
                    e.target.value = ''
                  }}
                />
                <div className="mx-auto mb-2.5 flex h-11 w-11 items-center justify-center rounded-full bg-white shadow-xs border border-slate-200">
                  {uploadKind === 'json' ? (
                    <FileJson className="h-5 w-5 text-indigo-600" />
                  ) : uploadKind === 'csv' ? (
                    <FileSpreadsheet className="h-5 w-5 text-emerald-600" />
                  ) : (
                    <Upload className="h-5 w-5 text-indigo-600" />
                  )}
                </div>
                {uploadedFileName ? (
                  <>
                    <div className="text-sm font-semibold text-slate-900">
                      Loaded: <span className="font-mono text-indigo-700">{uploadedFileName}</span>
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Click or drag another <code className="font-mono">.json</code> or{' '}
                      <code className="font-mono">.csv</code> file to replace it.
                    </p>
                  </>
                ) : (
                  <>
                    <div className="text-sm font-semibold text-slate-800">
                      Drop your <span className="text-indigo-600">.json</span> or{' '}
                      <span className="text-emerald-600">.csv</span> dataset here, or click to browse
                    </div>
                    <p className="mt-1 text-xs text-slate-500">
                      Supports full Shaadi JSON files (guests + tables) or a Guests CSV spreadsheet
                      (<code className="font-mono">id, name, family_id, elderly, wheelchair, conflicts</code>).
                    </p>
                  </>
                )}
              </div>

              {/* CSV Table Setup Section (only shown when a Guests CSV was uploaded) */}
              {uploadKind === 'csv' && csvGuests && (
                <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="text-xs font-semibold text-slate-900">
                        Tables Configuration for CSV Guests ({csvGuests.length} guests)
                      </h3>
                      <p className="text-[11px] text-slate-500">
                        Auto-generate tables below, or optionally upload a separate Tables CSV file.
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        ref={tablesFileInputRef}
                        type="file"
                        accept=".csv,text/csv"
                        className="hidden"
                        onChange={(e) => {
                          const f = e.target.files?.[0]
                          if (f) handleTablesCsvFile(f)
                          e.target.value = ''
                        }}
                      />
                      {csvTables ? (
                        <button
                          type="button"
                          onClick={() => {
                            setCsvTables(null)
                            setCsvTablesFileName('')
                          }}
                          className="rounded-md border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100"
                        >
                          Use Auto Tables Instead
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => tablesFileInputRef.current?.click()}
                          className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-white px-2.5 py-1 text-[11px] font-medium text-indigo-700 hover:bg-indigo-50"
                        >
                          <FileSpreadsheet className="h-3.5 w-3.5" /> Upload Tables CSV (Optional)
                        </button>
                      )}
                    </div>
                  </div>

                  {csvTables ? (
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2 text-xs text-emerald-800 flex items-center gap-2">
                      <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-600" />
                      <span>
                        Using <strong>{csvTables.length}</strong> tables from{' '}
                        <code className="font-mono">{csvTablesFileName}</code>
                      </span>
                    </div>
                  ) : (
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                      <div>
                        <label className="block text-[11px] font-medium text-slate-600 mb-1">
                          Seats / Table
                        </label>
                        <input
                          type="number"
                          min="2"
                          value={autoTableConfig.capacityPerTable}
                          onChange={(e) =>
                            setAutoTableConfig((p) => ({
                              ...p,
                              capacityPerTable: Math.max(2, Number(e.target.value) || 8),
                            }))
                          }
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-600 mb-1">
                          Extra Buffer Tables
                        </label>
                        <input
                          type="number"
                          min="0"
                          value={autoTableConfig.extraBufferTables}
                          onChange={(e) =>
                            setAutoTableConfig((p) => ({
                              ...p,
                              extraBufferTables: Math.max(0, Number(e.target.value) || 0),
                            }))
                          }
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-600 mb-1">
                          Accessible Tables
                        </label>
                        <input
                          type="number"
                          min="0"
                          value={autoTableConfig.accessibleCount}
                          onChange={(e) =>
                            setAutoTableConfig((p) => ({
                              ...p,
                              accessibleCount: Math.max(0, Number(e.target.value) || 0),
                            }))
                          }
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                        />
                      </div>
                      <div>
                        <label className="block text-[11px] font-medium text-slate-600 mb-1">
                          Heated Tables
                        </label>
                        <input
                          type="number"
                          min="0"
                          value={autoTableConfig.heaterCount}
                          onChange={(e) =>
                            setAutoTableConfig((p) => ({
                              ...p,
                              heaterCount: Math.max(0, Number(e.target.value) || 0),
                            }))
                          }
                          className="w-full rounded-md border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: PASTE JSON */}
          {tab === 'paste' && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between">
                <label className="text-xs font-semibold text-slate-700">
                  Raw Dataset JSON (<code className="font-mono font-normal">guests</code> &amp;{' '}
                  <code className="font-mono font-normal">tables</code>)
                </label>
                <button
                  type="button"
                  onClick={() => {
                    setPasteText(JSON.stringify(SAMPLE_JSON_DATASET, null, 2))
                    if (!datasetName) setDatasetName(SAMPLE_JSON_DATASET.name)
                    setParseError(null)
                  }}
                  className="text-xs font-medium text-indigo-600 hover:text-indigo-700 hover:underline"
                >
                  Insert example JSON
                </button>
              </div>
              <textarea
                rows={10}
                spellCheck={false}
                placeholder='{"name": "My Wedding", "guests": [...], "tables": [...]}'
                value={pasteText}
                onChange={(e) => {
                  setPasteText(e.target.value)
                  setParseError(null)
                }}
                className="w-full rounded-xl border border-slate-300 bg-slate-950 p-3.5 font-mono text-[11px] leading-relaxed text-slate-100 placeholder:text-slate-500 focus:border-indigo-500 focus:outline-none"
              />
            </div>
          )}

          {/* TAB 3: GENERATE CUSTOM */}
          {tab === 'generate' && (
            <form onSubmit={handleGeneratePreview} className="space-y-4">
              <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4 space-y-4">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Guests (any size, e.g. 2000+)
                    </label>
                    <input
                      type="number"
                      min="2"
                      value={genForm.numGuests}
                      onChange={(e) => {
                        const raw = e.target.value
                        if (raw === '') {
                          setGenForm((p) => ({ ...p, numGuests: '' }))
                          return
                        }
                        const g = Math.max(2, Number(raw) || 2)
                        const cap = Math.max(2, Number(genForm.tableCapacity) || 10)
                        const suggestedTables = Math.max(1, Math.ceil((g * 1.1) / cap))
                        setGenForm((p) => ({ ...p, numGuests: g, numTables: suggestedTables }))
                      }}
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 font-mono text-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Tables
                    </label>
                    <input
                      type="number"
                      min="1"
                      value={genForm.numTables}
                      onChange={(e) => {
                        const raw = e.target.value
                        setGenForm((p) => ({
                          ...p,
                          numTables: raw === '' ? '' : Math.max(1, Number(raw) || 1),
                        }))
                      }}
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 font-mono text-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Seats / Table
                    </label>
                    <input
                      type="number"
                      min="2"
                      value={genForm.tableCapacity}
                      onChange={(e) => {
                        const raw = e.target.value
                        if (raw === '') {
                          setGenForm((p) => ({ ...p, tableCapacity: '' }))
                          return
                        }
                        const cap = Math.max(2, Number(raw) || 8)
                        const g = Math.max(2, Number(genForm.numGuests) || 2)
                        const suggestedTables = Math.max(1, Math.ceil((g * 1.1) / cap))
                        setGenForm((p) => ({ ...p, tableCapacity: cap, numTables: suggestedTables }))
                      }}
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 font-mono text-slate-900"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-600 mb-1">
                      Random Seed
                    </label>
                    <input
                      type="number"
                      min="0"
                      max="999999"
                      value={genForm.seed}
                      onChange={(e) =>
                        setGenForm((p) => ({ ...p, seed: Math.max(0, Number(e.target.value) || 0) }))
                      }
                      className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-2 font-mono text-slate-900"
                    />
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    {[
                      { label: 'Classic (75)', g: 75, t: 9, c: 10 },
                      { label: 'Grand (400)', g: 400, t: 44, c: 10 },
                      { label: 'Royal (1,000)', g: 1000, t: 110, c: 10 },
                      { label: 'Mega (2,000)', g: 2000, t: 220, c: 10 },
                      { label: 'Imperial (5,000)', g: 5000, t: 550, c: 10 },
                    ].map((preset) => (
                      <button
                        key={preset.label}
                        type="button"
                        onClick={() =>
                          setGenForm((p) => ({
                            ...p,
                            numGuests: preset.g,
                            numTables: preset.t,
                            tableCapacity: preset.c,
                          }))
                        }
                        className="rounded-full border border-slate-200 bg-white px-2.5 py-1 font-medium text-slate-600 hover:border-indigo-300 hover:text-indigo-700 transition"
                      >
                        {preset.label}
                      </button>
                    ))}
                  </div>

                  <button
                    type="submit"
                    disabled={generating}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-50 transition"
                  >
                    <Sparkles className="h-3.5 w-3.5 text-amber-400" />
                    {generating ? 'Generating...' : 'Generate Preview'}
                  </button>
                </div>
              </div>
            </form>
          )}

          {/* Error Banner */}
          {activeError && (
            <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-xs text-red-700 flex items-start gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-red-600" />
              <div>
                <strong>Unable to parse dataset:</strong> {activeError}
              </div>
            </div>
          )}

          {/* Live Dataset Summary Preview */}
          {summary && !activeError && (
            <div className="rounded-xl border border-indigo-200 bg-indigo-50/40 p-4 space-y-3">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-semibold text-indigo-950">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  Dataset Ready to Load
                </div>
                <span className="font-mono text-[11px] text-indigo-700">
                  Seat utilisation: {summary.utilizationPct}%
                </span>
              </div>

              <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 text-center">
                {[
                  { label: 'Guests', value: summary.guestCount },
                  { label: 'Tables', value: summary.tableCount },
                  { label: 'Total Seats', value: summary.totalSeats },
                  { label: 'Families', value: summary.familyCount },
                  { label: 'Elderly / WC', value: `${summary.elderlyCount} / ${summary.wheelchairCount}` },
                  { label: 'Conflicts', value: summary.conflictPairs },
                ].map((stat) => (
                  <div
                    key={stat.label}
                    className="rounded-lg border border-indigo-100 bg-white px-2 py-2"
                  >
                    <div className="font-mono text-sm font-bold text-slate-900">{stat.value}</div>
                    <div className="text-[10px] font-medium text-slate-500">{stat.label}</div>
                  </div>
                ))}
              </div>

              {summary.warnings.length > 0 && (
                <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-[11px] text-amber-900 space-y-1">
                  <div className="font-semibold flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-600" />
                    Pre-check Notice (you can still load to test infeasibility):
                  </div>
                  {summary.warnings.map((w, idx) => (
                    <div key={idx} className="pl-5">
                      • {w}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer Actions */}
        <div className="px-6 py-3.5 border-t border-slate-200 bg-slate-50 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 text-xs">
            <span className="font-medium text-slate-600">Load into:</span>
            <div className="inline-flex rounded-lg border border-slate-200 bg-white p-0.5">
              <button
                type="button"
                onClick={() => setTargetPhase('phase1')}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  targetPhase === 'phase1'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Pre-Event Allocation
              </button>
              <button
                type="button"
                onClick={() => setTargetPhase('phase2')}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition ${
                  targetPhase === 'phase2'
                    ? 'bg-indigo-600 text-white'
                    : 'text-slate-600 hover:text-slate-900'
                }`}
              >
                Live-Event Reallocation
              </button>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100 transition"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={!candidate.problem || Boolean(activeError) || submitting}
              onClick={handleConfirmLoad}
              className="inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-indigo-700 disabled:opacity-45 disabled:cursor-not-allowed transition"
            >
              <Upload className="h-3.5 w-3.5" />
              {submitting
                ? 'Validating & Loading...'
                : `Load into ${targetPhase === 'phase1' ? 'Pre-Event Allocation' : 'Live-Event Reallocation'}`}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
