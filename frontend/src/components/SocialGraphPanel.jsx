import { useEffect, useMemo, useState } from 'react'
import {
  ChevronDown,
  ChevronUp,
  HelpCircle,
  Network,
  Plus,
  Search,
  Sparkles,
  Trash2,
  Users,
} from 'lucide-react'
import { fetchRelationshipGraph, seedDemoRelationships } from '../api'

const RELATIONSHIP_OPTIONS = [
  { value: 'immediate_family', label: 'Immediate Family (+10)', defaultWeight: 10 },
  { value: 'close_friends', label: 'Close Friends (+8)', defaultWeight: 8 },
  { value: 'extended_family', label: 'Extended Family (+6)', defaultWeight: 6 },
  { value: 'colleagues', label: 'Colleagues (+4)', defaultWeight: 4 },
  { value: 'acquaintances', label: 'Acquaintances (+2)', defaultWeight: 2 },
  { value: 'neutral', label: 'Neutral / Unknown (0)', defaultWeight: 0 },
  { value: 'prefer_to_avoid', label: 'Prefer to Avoid (-5)', defaultWeight: -5 },
  { value: 'strong_dislike', label: 'Strong Dislike (-10)', defaultWeight: -10 },
  { value: 'strict_conflict', label: 'Strict Conflict (Hard Constraint)', defaultWeight: null },
]

const FAMILY_COLORS = [
  '#9f1d45',
  '#1f2a68',
  '#0d9488',
  '#d97706',
  '#7c3aed',
  '#059669',
  '#2563eb',
  '#c2410c',
  '#be185d',
  '#475569',
]

function getNodeColor(familyId, familyMap) {
  if (!familyId) return '#64748b'
  const idx = familyMap.get(familyId) ?? 0
  return FAMILY_COLORS[idx % FAMILY_COLORS.length]
}

export default function SocialGraphPanel({
  problem,
  assignments = null,
  greedyBreakdown = null,
  cpsatBreakdown = null,
  beforeRelationshipScore = null,
  onUpsertRelationship,
  onRemoveRelationship,
  onUpsertGroup,
  onReplaceProblem,
  onInspectGuest,
  disabled = false,
}) {
  const [expanded, setExpanded] = useState(true)
  const [graphData, setGraphData] = useState(null)
  const [loadingGraph, setLoadingGraph] = useState(false)
  const [seeding, setSeeding] = useState(false)
  const [graphError, setGraphError] = useState(null)

  const [selectedNodeId, setSelectedNodeId] = useState(null)
  const [selectedEdgeKey, setSelectedEdgeKey] = useState(null)
  const [searchQuery, setSearchQuery] = useState('')
  const [familyFilter, setFamilyFilter] = useState('ALL')
  const [edgeFilter, setEdgeFilter] = useState('ALL') // ALL | POSITIVE | NEGATIVE | CONFLICT

  // Add/Edit Pairwise Relationship Form
  const [guestA, setGuestA] = useState('')
  const [guestB, setGuestB] = useState('')
  const [relType, setRelType] = useState('close_friends')
  const [customWeight, setCustomWeight] = useState('')

  // Add Relationship Group Form
  const [showGroupForm, setShowGroupForm] = useState(false)
  const [groupLabel, setGroupLabel] = useState('')
  const [groupType, setGroupType] = useState('close_friends')
  const [groupMembersText, setGroupMembersText] = useState('')

  useEffect(() => {
    if (!problem) return
    let cancelled = false
    async function loadGraph() {
      setLoadingGraph(true)
      setGraphError(null)
      try {
        const res = await fetchRelationshipGraph(problem, assignments)
        if (!cancelled) {
          setGraphData(res)
          const active = (problem.guests || []).filter((g) => !g.cancelled)
          if (active.length >= 2) {
            setGuestA((prev) => (prev && active.some((g) => String(g.id) === String(prev)) ? prev : String(active[0].id)))
            setGuestB((prev) => (prev && active.some((g) => String(g.id) === String(prev)) ? prev : String(active[1].id)))
          }
        }
      } catch (err) {
        if (!cancelled) setGraphError(err.message)
      } finally {
        if (!cancelled) setLoadingGraph(false)
      }
    }
    loadGraph()
    return () => {
      cancelled = true
    }
  }, [problem, assignments])

  const activeGuests = useMemo(
    () => (problem?.guests || []).filter((g) => !g.cancelled),
    [problem]
  )

  const families = useMemo(() => {
    const s = new Set()
    activeGuests.forEach((g) => {
      if (g.family_id) s.add(g.family_id)
    })
    return Array.from(s).sort()
  }, [activeGuests])

  const familyColorMap = useMemo(() => {
    const m = new Map()
    families.forEach((fid, i) => m.set(fid, i))
    return m
  }, [families])

  const allEdges = graphData?.edges || []
  const allNodes = graphData?.nodes || []

  // Filter edges & nodes for legible rendering even on 400+ guest weddings
  const { visibleNodes, visibleEdges, isTruncatedView } = useMemo(() => {
    const q = searchQuery.trim().toLowerCase()
    let edges = allEdges.filter((e) => {
      if (edgeFilter === 'POSITIVE') return !e.is_hard_conflict && (e.raw_weight ?? 0) > 0
      if (edgeFilter === 'NEGATIVE') return !e.is_hard_conflict && (e.raw_weight ?? 0) < 0
      if (edgeFilter === 'CONFLICT') return e.is_hard_conflict
      return true
    })

    // Determine candidate nodes matching search/family filter
    let matchedNodeIds = new Set(
      allNodes
        .filter((n) => {
          if (familyFilter !== 'ALL' && n.family_id !== familyFilter) return false
          if (!q) return true
          return (
            String(n.id).includes(q) ||
            (n.name || '').toLowerCase().includes(q) ||
            (n.family_id || '').toLowerCase().includes(q)
          )
        })
        .map((n) => n.id)
    )

    // If a node is clicked, include its 1-hop ego neighbourhood
    if (selectedNodeId != null) {
      allEdges.forEach((e) => {
        if (e.guest_a === selectedNodeId) matchedNodeIds.add(e.guest_b)
        if (e.guest_b === selectedNodeId) matchedNodeIds.add(e.guest_a)
      })
      matchedNodeIds.add(selectedNodeId)
    }

    // For large weddings (> 56 nodes) with no explicit filter, focus on nodes with social/conflict edges (up to 56)
    let truncated = false
    if (allNodes.length > 56 && !q && familyFilter === 'ALL') {
      const connectedIds = new Set()
      edges.forEach((e) => {
        connectedIds.add(e.guest_a)
        connectedIds.add(e.guest_b)
      })
      if (selectedNodeId != null) connectedIds.add(selectedNodeId)
      let ordered = allNodes.filter((n) => connectedIds.has(n.id) && matchedNodeIds.has(n.id))
      if (ordered.length === 0) {
        ordered = allNodes.slice(0, 40)
      } else if (ordered.length > 56) {
        ordered = ordered.slice(0, 56)
      }
      truncated = ordered.length < allNodes.length
      const keep = new Set(ordered.map((n) => n.id))
      return {
        visibleNodes: ordered,
        visibleEdges: edges.filter((e) => keep.has(e.guest_a) && keep.has(e.guest_b)),
        isTruncatedView: truncated,
      }
    }

    const nodes = allNodes.filter((n) => matchedNodeIds.has(n.id)).slice(0, 64)
    if (nodes.length < allNodes.length && !q && familyFilter === 'ALL') truncated = true
    const keep = new Set(nodes.map((n) => n.id))
    return {
      visibleNodes: nodes,
      visibleEdges: edges.filter((e) => keep.has(e.guest_a) && keep.has(e.guest_b)),
      isTruncatedView: truncated,
    }
  }, [allNodes, allEdges, searchQuery, familyFilter, edgeFilter, selectedNodeId])

  // Deterministic family-clustered circular SVG coordinates
  const svgW = 680
  const svgH = 420
  const cx = svgW / 2
  const cy = svgH / 2
  const radius = Math.min(cx, cy) - 52

  const nodePositions = useMemo(() => {
    const sorted = [...visibleNodes].sort((a, b) => {
      const fa = a.family_id || 'ZZZ'
      const fb = b.family_id || 'ZZZ'
      if (fa !== fb) return fa.localeCompare(fb)
      return a.id - b.id
    })
    const pos = new Map()
    const n = Math.max(1, sorted.length)
    sorted.forEach((node, idx) => {
      const angle = (2 * Math.PI * idx) / n - Math.PI / 2
      pos.set(node.id, {
        x: cx + Math.cos(angle) * radius,
        y: cy + Math.sin(angle) * radius,
        angle,
      })
    })
    return pos
  }, [visibleNodes, cx, cy, radius])

  const selectedEdge = useMemo(() => {
    if (!selectedEdgeKey) return null
    return allEdges.find((e) => `${e.guest_a}-${e.guest_b}` === selectedEdgeKey) || null
  }, [allEdges, selectedEdgeKey])

  const selectedNode = useMemo(
    () => allNodes.find((n) => n.id === selectedNodeId) || null,
    [allNodes, selectedNodeId]
  )

  const handleAddEdgeSubmit = (e) => {
    e.preventDefault()
    const a = Number(guestA)
    const b = Number(guestB)
    if (!a || !b || a === b) return
    const edgePayload = {
      guest_a: Math.min(a, b),
      guest_b: Math.max(a, b),
      relation_type: relType,
      weight:
        relType === 'strict_conflict' || customWeight === ''
          ? null
          : Number(customWeight),
    }
    if (onUpsertRelationship) {
      onUpsertRelationship(edgePayload)
    } else if (onReplaceProblem && problem) {
      const filtered = (problem.relationships || []).filter((r) => {
        const ra = Math.min(Number(r.guest_a), Number(r.guest_b))
        const rb = Math.max(Number(r.guest_a), Number(r.guest_b))
        return !(ra === edgePayload.guest_a && rb === edgePayload.guest_b)
      })
      onReplaceProblem({
        ...problem,
        relationships: [...filtered, edgePayload],
      })
    }
    setCustomWeight('')
  }

  const handleDeleteEdge = (edge) => {
    if (!edge) return
    if (onRemoveRelationship) {
      onRemoveRelationship(edge.guest_a, edge.guest_b)
    } else if (onReplaceProblem && problem) {
      const filtered = (problem.relationships || []).filter((r) => {
        const ra = Math.min(Number(r.guest_a), Number(r.guest_b))
        const rb = Math.max(Number(r.guest_a), Number(r.guest_b))
        return !(ra === edge.guest_a && rb === edge.guest_b)
      })
      onReplaceProblem({
        ...problem,
        relationships: filtered,
      })
    }
    setSelectedEdgeKey(null)
  }

  const handleAddGroupSubmit = (e) => {
    e.preventDefault()
    if (!groupLabel.trim()) return
    const memberIds = groupMembersText
      .split(',')
      .map((s) => parseInt(s.trim(), 10))
      .filter((n) => !Number.isNaN(n))
    if (memberIds.length < 2) return
    const groupPayload = {
      group_id: `grp_${Date.now().toString(36)}`,
      label: groupLabel.trim(),
      relation_type: groupType,
      member_ids: memberIds,
    }
    if (onUpsertGroup) {
      onUpsertGroup(groupPayload)
    } else if (onReplaceProblem && problem) {
      onReplaceProblem({
        ...problem,
        relationship_groups: [...(problem.relationship_groups || []), groupPayload],
      })
    }
    setGroupLabel('')
    setGroupMembersText('')
    setShowGroupForm(false)
  }

  const handleSeedDemo = async () => {
    if (!problem || seeding) return
    setSeeding(true)
    setGraphError(null)
    try {
      const res = await seedDemoRelationships(problem, 42)
      if (onReplaceProblem) {
        onReplaceProblem(res.problem)
      }
    } catch (err) {
      setGraphError(err.message)
    } finally {
      setSeeding(false)
    }
  }

  const metrics = graphData?.metrics
  const stats = graphData?.graph_stats

  return (
    <section className="jaipur-card rounded-2xl overflow-hidden">
      {/* Header */}
      <div className="jaipur-card-header px-5 py-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="h-10 w-10 rounded-xl overflow-hidden border border-[#e391b0] shadow-xs shrink-0 bg-[#f9d7e4]">
            <img
              src="/jaipur/06-lotus-hands.jpg"
              alt="Social Harmony Graph"
              className="h-full w-full object-cover object-center scale-110"
            />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <h2 className="font-royal text-xl font-bold text-[#7a1837] leading-tight">
                Social Relationship Graph
              </h2>
              <span className="rounded-full bg-[#fdf0f5] border border-[#e5a3ba] px-2 py-0.5 font-mono text-[10px] font-bold text-[#9f1d45]">
                {allEdges.length} sparse edges
              </span>
            </div>
            <p className="text-[11px] text-[#7c5647] mt-0.5">
              Weighted friendships (+2 to +10), dislikes (-5 to -10), and strict conflicts. Click any guest node to highlight ties or inspect &ldquo;Why this seat?&rdquo;.
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          {onReplaceProblem && (
            <button
              type="button"
              disabled={disabled || seeding}
              onClick={handleSeedDemo}
              className="inline-flex items-center gap-1.5 rounded-xl border border-[#e5a3ba] bg-[#fdf0f5] px-3 py-1.5 text-xs font-semibold text-[#9f1d45] hover:bg-[#fae0ea] disabled:opacity-50 transition cursor-pointer"
              title="Explicitly populate sample cross-family friendships & dislikes for testing"
            >
              <Sparkles className="h-3.5 w-3.5" />
              {seeding ? 'Seeding...' : 'Load Sample Social Ties'}
            </button>
          )}
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            className="inline-flex items-center gap-1 rounded-xl border border-[#dfbda7] bg-white px-3 py-1.5 text-xs font-semibold text-[#5a2232] hover:bg-[#fff6ee] transition cursor-pointer"
          >
            {expanded ? (
              <>
                Collapse <ChevronUp className="h-3.5 w-3.5" />
              </>
            ) : (
              <>
                Expand Graph <ChevronDown className="h-3.5 w-3.5" />
              </>
            )}
          </button>
        </div>
      </div>

      {/* Relationship Compatibility Metrics Strip */}
      <div className="px-5 py-3 bg-[#fffaf4]/85 border-b border-[#ecd5c5] grid grid-cols-2 sm:grid-cols-5 gap-2.5 text-xs">
        <div className="rounded-xl border border-[#e6cbb8] bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
            Compatibility Score
          </div>
          <div className="mt-0.5 font-mono text-base font-bold text-emerald-700">
            {metrics ? (metrics.relationship_score >= 0 ? `+${metrics.relationship_score}` : metrics.relationship_score) : '—'}
          </div>
          {greedyBreakdown && cpsatBreakdown && (
            <div className="text-[10px] font-mono text-[#7c5647]">
              Greedy: {greedyBreakdown.relationship_score ?? 0} · CP-SAT: {cpsatBreakdown.relationship_score ?? 0}
            </div>
          )}
          {beforeRelationshipScore !== null && metrics && (
            <div className="text-[10px] font-mono text-[#7c5647]">
              Before event: {beforeRelationshipScore} → Now: {metrics.relationship_score}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-[#e6cbb8] bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
            Positive Bonds Seated Together
          </div>
          <div className="mt-0.5 font-mono text-base font-bold text-emerald-800">
            {metrics
              ? `${metrics.positive_relationships_satisfied} / ${metrics.positive_relationships_total}`
              : `${allEdges.filter((e) => !e.is_hard_conflict && (e.raw_weight ?? 0) > 0).length} defined`}
          </div>
        </div>

        <div className="rounded-xl border border-[#e6cbb8] bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
            Dislikes Separated
          </div>
          <div className="mt-0.5 font-mono text-base font-bold text-[#1f2a68]">
            {metrics
              ? `${metrics.negative_relationships_avoided} / ${metrics.negative_relationships_total}`
              : `${allEdges.filter((e) => !e.is_hard_conflict && (e.raw_weight ?? 0) < 0).length} defined`}
          </div>
        </div>

        <div className="rounded-xl border border-[#e6cbb8] bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
            Strict Conflicts Respected
          </div>
          <div className="mt-0.5 font-mono text-base font-bold text-[#9f1d45]">
            {metrics
              ? `${metrics.strict_conflicts_respected} / ${metrics.strict_conflicts_total}`
              : `${allEdges.filter((e) => e.is_hard_conflict).length} hard`}
          </div>
        </div>

        <div className="rounded-xl border border-[#e6cbb8] bg-white px-3 py-2">
          <div className="text-[10px] font-bold uppercase tracking-wider text-[#8a5a48]">
            Sparse Graph Density
          </div>
          <div className="mt-0.5 font-mono text-base font-bold text-[#3b1521]">
            {stats ? `${(stats.density * 100).toFixed(1)}%` : '0.0%'}
            <span className="text-[10px] font-normal text-[#8c6454]">
              {' '}
              ({stats?.sparse_edges ?? 0}/{stats?.max_dense_edges ?? 0})
            </span>
          </div>
        </div>
      </div>

      {graphError && (
        <div className="mx-5 mt-3 rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">
          {graphError}
        </div>
      )}

      {expanded && (
        <div className="p-5 grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Left 7 cols: Interactive SVG Social Network */}
          <div className="lg:col-span-7 space-y-3">
            {/* Search & Filter Controls */}
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="relative flex-1 min-w-[180px]">
                <Search className="h-3.5 w-3.5 text-slate-400 absolute left-2.5 top-2" />
                <input
                  type="text"
                  placeholder="Search guest name, ID, or family..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  className="w-full rounded-lg border border-[#e2c2ad] bg-white pl-8 pr-2.5 py-1.5 text-xs focus:border-[#9f1d45] focus:outline-none"
                />
              </div>

              <select
                value={familyFilter}
                onChange={(e) => setFamilyFilter(e.target.value)}
                className="rounded-lg border border-[#e2c2ad] bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="ALL">All Families ({families.length})</option>
                {families.map((fid) => (
                  <option key={fid} value={fid}>
                    Family {fid}
                  </option>
                ))}
              </select>

              <select
                value={edgeFilter}
                onChange={(e) => setEdgeFilter(e.target.value)}
                className="rounded-lg border border-[#e2c2ad] bg-white px-2.5 py-1.5 text-xs"
              >
                <option value="ALL">All Edges</option>
                <option value="POSITIVE">Positive (+)</option>
                <option value="NEGATIVE">Dislikes (-)</option>
                <option value="CONFLICT">Hard Conflicts</option>
              </select>
            </div>

            {isTruncatedView && (
              <div className="rounded-lg bg-amber-50 border border-amber-200 px-3 py-1.5 text-[11px] text-amber-900">
                Showing {visibleNodes.length} relationship-active guests out of {allNodes.length} to keep the graph legible. Use search or family filter above to inspect any guest.
              </div>
            )}

            <div className="rounded-2xl border border-[#e5cab7] bg-white/95 overflow-hidden relative">
              <svg viewBox={`0 0 ${svgW} ${svgH}`} className="w-full h-auto max-h-[410px]">
                {/* Edges */}
                {visibleEdges.map((edge) => {
                  const pa = nodePositions.get(edge.guest_a)
                  const pb = nodePositions.get(edge.guest_b)
                  if (!pa || !pb) return null
                  const key = `${edge.guest_a}-${edge.guest_b}`
                  const isEdgeSelected = selectedEdgeKey === key
                  const touchesSelectedNode =
                    selectedNodeId == null ||
                    edge.guest_a === selectedNodeId ||
                    edge.guest_b === selectedNodeId

                  let stroke = '#94a3b8'
                  let dash = undefined
                  if (edge.is_hard_conflict) {
                    stroke = '#991b1b'
                    dash = '5 3'
                  } else if ((edge.raw_weight ?? 0) > 0) {
                    stroke = '#059669'
                  } else if ((edge.raw_weight ?? 0) < 0) {
                    stroke = '#dc2626'
                  }

                  const absW = edge.is_hard_conflict ? 10 : Math.abs(edge.raw_weight ?? 2)
                  const width = Math.max(1.5, Math.min(4.8, 1.2 + absW * 0.3))

                  return (
                    <g
                      key={key}
                      className="cursor-pointer"
                      onClick={() => setSelectedEdgeKey(isEdgeSelected ? null : key)}
                      style={{ opacity: touchesSelectedNode ? 0.92 : 0.16 }}
                    >
                      <line
                        x1={pa.x}
                        y1={pa.y}
                        x2={pb.x}
                        y2={pb.y}
                        stroke={stroke}
                        strokeWidth={isEdgeSelected ? width + 2 : width}
                        strokeDasharray={dash}
                      />
                      {/* Invisible wider hit target for easy clicking */}
                      <line
                        x1={pa.x}
                        y1={pa.y}
                        x2={pb.x}
                        y2={pb.y}
                        stroke="transparent"
                        strokeWidth={11}
                      />
                    </g>
                  )
                })}

                {/* Guest Nodes */}
                {visibleNodes.map((node) => {
                  const p = nodePositions.get(node.id)
                  if (!p) return null
                  const isSelected = selectedNodeId === node.id
                  const isNeighbor =
                    selectedNodeId != null &&
                    visibleEdges.some(
                      (e) =>
                        (e.guest_a === selectedNodeId && e.guest_b === node.id) ||
                        (e.guest_b === selectedNodeId && e.guest_a === node.id)
                    )
                  const dimmed = selectedNodeId != null && !isSelected && !isNeighbor
                  const fill = getNodeColor(node.family_id, familyColorMap)

                  return (
                    <g
                      key={node.id}
                      transform={`translate(${p.x}, ${p.y})`}
                      className="cursor-pointer"
                      style={{ opacity: dimmed ? 0.25 : 1 }}
                      onClick={() => {
                        setSelectedNodeId(isSelected ? null : node.id)
                        setSelectedEdgeKey(null)
                      }}
                    >
                      {isSelected && (
                        <circle r={17} fill="none" stroke="#d97706" strokeWidth={2.5} />
                      )}
                      <circle
                        r={12}
                        fill={fill}
                        stroke="#ffffff"
                        strokeWidth={1.8}
                      />
                      <text
                        y={3.5}
                        textAnchor="middle"
                        fontSize="8.5"
                        fontWeight="700"
                        fontFamily="JetBrains Mono, ui-monospace, monospace"
                        fill="#ffffff"
                        pointerEvents="none"
                      >
                        {node.id}
                      </text>
                      {visibleNodes.length <= 28 && (
                        <text
                          y={23}
                          textAnchor="middle"
                          fontSize="8.5"
                          fontWeight="600"
                          fill="#3b1521"
                          pointerEvents="none"
                        >
                          {(node.name || '').split(' ')[0]}
                        </text>
                      )}
                    </g>
                  )
                })}
              </svg>

              {visibleEdges.length === 0 && !loadingGraph && (
                <div className="px-4 py-2.5 bg-[#fdf5ee] border-t border-[#ebd5c4] text-[11px] text-[#7c5647] flex items-center justify-between">
                  <span>
                    No explicit social edges match this filter yet. Add a relationship on the right or click &ldquo;Load Sample Social Ties&rdquo;.
                  </span>
                </div>
              )}
            </div>

            {/* Legend */}
            <div className="flex flex-wrap items-center gap-4 text-[11px] text-[#6e4b3d]">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-1 w-5 rounded bg-emerald-600 inline-block" /> Positive (+2..+10)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-1 w-5 rounded bg-red-600 inline-block" /> Negative (-5..-10)
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-5 border-t-2 border-dashed border-red-900 inline-block" /> Strict Conflict (Hard)
              </span>
              <span className="text-[#8c6454]">Thickness = |weight|</span>
            </div>

            {/* Selected Node or Edge Contextual Inspector */}
            {selectedNode && (
              <div className="rounded-xl border border-[#dfbda7] bg-[#fff9f3] p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-bold text-[#3b1521]">
                    Guest #{selectedNode.id} · {selectedNode.name}
                    {selectedNode.family_id ? ` (${selectedNode.family_id})` : ''}
                    {selectedNode.table_id ? ` · Seated at Table ${selectedNode.table_id}` : ''}
                  </div>
                  <div className="text-[11px] text-[#7c5647] mt-0.5">
                    {selectedNode.degree} explicit social connection(s) in sparse graph.
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {onInspectGuest && assignments && selectedNode.table_id && (
                    <button
                      type="button"
                      onClick={() => onInspectGuest(selectedNode.id)}
                      className="inline-flex items-center gap-1 rounded-lg bg-[#9f1d45] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#7a1837] transition cursor-pointer"
                    >
                      <HelpCircle className="h-3.5 w-3.5" /> Why this seat?
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setSelectedNodeId(null)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-600"
                  >
                    Clear Focus
                  </button>
                </div>
              </div>
            )}

            {selectedEdge && (
              <div className="rounded-xl border border-[#dfbda7] bg-[#fff9f3] p-3.5 flex flex-wrap items-center justify-between gap-3 text-xs">
                <div>
                  <div className="font-bold text-[#3b1521]">
                    #{selectedEdge.guest_a} {selectedEdge.guest_a_name} ↔ #{selectedEdge.guest_b}{' '}
                    {selectedEdge.guest_b_name}
                  </div>
                  <div className="text-[11px] text-[#7c5647] mt-0.5 flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-[#9f1d45]">{selectedEdge.label}</span>
                    {selectedEdge.superseded_by_family_group && (
                      <span className="rounded bg-amber-100 px-1.5 py-0.2 text-[10px] text-amber-900">
                        Covered by shared family_id (no double-count)
                      </span>
                    )}
                    {selectedEdge.same_table !== null && (
                      <span className="font-mono">
                        {selectedEdge.same_table ? 'Seated together' : 'Seated at separate tables'}
                      </span>
                    )}
                  </div>
                </div>
                {selectedEdge.source !== 'guest_conflicts' && (
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => handleDeleteEdge(selectedEdge)}
                    className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100 cursor-pointer"
                  >
                    <Trash2 className="h-3.5 w-3.5" /> Remove Edge
                  </button>
                )}
              </div>
            )}
          </div>

          {/* Right 5 cols: Organiser Relationship & Group Editor */}
          <div className="lg:col-span-5 space-y-4">
            <form
              onSubmit={handleAddEdgeSubmit}
              className="rounded-xl border border-[#e6cbb8] bg-white/90 p-4 space-y-3 text-xs"
            >
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-bold uppercase tracking-wider text-[#9f1d45] flex items-center gap-1.5">
                  <Network className="h-3.5 w-3.5" /> Add / Update Relationship Edge
                </span>
                <span className="text-[10px] text-slate-500">Organiser-verified only</span>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">Guest A</label>
                  <select
                    value={guestA}
                    onChange={(e) => setGuestA(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-[11px]"
                  >
                    {activeGuests.slice(0, 250).map((g) => (
                      <option key={g.id} value={g.id}>
                        #{g.id} {g.name}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">Guest B</label>
                  <select
                    value={guestB}
                    onChange={(e) => setGuestB(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-[11px]"
                  >
                    {activeGuests.slice(0, 250).map((g) => (
                      <option key={g.id} value={g.id}>
                        #{g.id} {g.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <div className="sm:col-span-2">
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">
                    Relationship Type
                  </label>
                  <select
                    value={relType}
                    onChange={(e) => setRelType(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs"
                  >
                    {RELATIONSHIP_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] font-medium text-slate-600 mb-1">
                    Custom Wt
                  </label>
                  <input
                    type="number"
                    disabled={relType === 'strict_conflict'}
                    placeholder="Default"
                    value={customWeight}
                    onChange={(e) => setCustomWeight(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 font-mono text-xs disabled:bg-slate-100"
                  />
                </div>
              </div>

              {guestA && guestB && guestA === guestB && (
                <p className="text-[11px] text-amber-700">Select two distinct guests.</p>
              )}

              <button
                type="submit"
                disabled={disabled || !guestA || !guestB || guestA === guestB}
                className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-[#9f1d45] to-[#c96228] px-3 py-2 text-xs font-semibold text-white shadow-xs hover:brightness-105 disabled:opacity-50 transition cursor-pointer"
              >
                <Plus className="h-3.5 w-3.5" /> Save Relationship
              </button>
            </form>

            {/* Social Group Shortcut */}
            <div className="rounded-xl border border-[#e6cbb8] bg-white/90 p-3.5 space-y-2.5 text-xs">
              <div className="flex items-center justify-between">
                <span className="font-semibold text-[#3b1521] flex items-center gap-1.5">
                  <Users className="h-3.5 w-3.5 text-[#1f2a68]" /> Social Circles / Groups (
                  {(graphData?.groups || []).length})
                </span>
                <button
                  type="button"
                  onClick={() => setShowGroupForm((v) => !v)}
                  className="text-[11px] font-semibold text-[#9f1d45] hover:underline cursor-pointer"
                >
                  {showGroupForm ? 'Cancel' : '+ New Group'}
                </button>
              </div>

              {showGroupForm && (
                <form onSubmit={handleAddGroupSubmit} className="space-y-2 pt-1">
                  <input
                    type="text"
                    required
                    placeholder="Group name (e.g. College Friends)"
                    value={groupLabel}
                    onChange={(e) => setGroupLabel(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  />
                  <select
                    value={groupType}
                    onChange={(e) => setGroupType(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5"
                  >
                    {RELATIONSHIP_OPTIONS.filter((o) => (o.defaultWeight ?? 0) > 0).map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                  <input
                    type="text"
                    required
                    placeholder="Guest IDs comma-separated (e.g. 101, 104, 108)"
                    value={groupMembersText}
                    onChange={(e) => setGroupMembersText(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono"
                  />
                  <button
                    type="submit"
                    disabled={disabled}
                    className="w-full rounded-lg bg-[#1f2a68] py-1.5 text-xs font-semibold text-white hover:bg-[#161e4f] cursor-pointer"
                  >
                    Create Social Circle
                  </button>
                </form>
              )}

              {/* Active Edges Scrollable List */}
              <div className="max-h-44 overflow-y-auto divide-y divide-slate-100 border-t border-slate-100 pt-2">
                {allEdges.slice(0, 40).map((e) => {
                  const key = `${e.guest_a}-${e.guest_b}`
                  return (
                    <div
                      key={key}
                      onClick={() => setSelectedEdgeKey(key)}
                      className="py-1.5 px-1 flex items-center justify-between gap-2 hover:bg-slate-50 rounded cursor-pointer"
                    >
                      <span className="truncate text-[11px] text-slate-800">
                        <span className="font-mono text-slate-500">
                          #{e.guest_a}↔#{e.guest_b}
                        </span>{' '}
                        {e.guest_a_name.split(' ')[0]} &amp; {e.guest_b_name.split(' ')[0]}
                      </span>
                      <span
                        className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[10px] font-bold ${
                          e.is_hard_conflict
                            ? 'bg-red-100 text-red-900'
                            : (e.raw_weight ?? 0) > 0
                              ? 'bg-emerald-50 text-emerald-800'
                              : 'bg-rose-50 text-rose-800'
                        }`}
                      >
                        {e.is_hard_conflict
                          ? 'CONFLICT'
                          : (e.raw_weight ?? 0) >= 0
                            ? `+${e.raw_weight}`
                            : e.raw_weight}
                      </span>
                    </div>
                  )
                })}
                {allEdges.length === 0 && (
                  <p className="text-[11px] text-slate-400 italic py-2">
                    No explicit social relationships declared yet.
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
