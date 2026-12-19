/**
 * Utilities for parsing, validating, summarizing, storing, and exporting
 * custom wedding seating datasets (JSON & CSV).
 */

const STORAGE_KEY_PREFIX = 'shunya_custom_datasets_v2:'

export function parseBool(val, defaultVal = false) {
  if (typeof val === 'boolean') return val
  if (typeof val === 'number') return val !== 0
  if (val === null || val === undefined) return defaultVal
  const s = String(val).trim().toLowerCase()
  if (['true', '1', 'yes', 'y', 'on'].includes(s)) return true
  if (['false', '0', 'no', 'n', 'off', ''].includes(s)) return false
  return defaultVal
}

export function parseConflictList(val) {
  if (Array.isArray(val)) {
    return val
      .map((v) => parseInt(String(v).trim(), 10))
      .filter((n) => !Number.isNaN(n))
  }
  if (val === null || val === undefined) return []
  return String(val)
    .split(/[;|,\s]+/)
    .map((s) => parseInt(s.trim(), 10))
    .filter((n) => !Number.isNaN(n))
}

/**
 * RFC-4180 compliant lightweight CSV parser supporting quoted fields.
 */
export function parseCsvRows(text) {
  const rows = []
  let row = []
  let field = ''
  let inQuotes = false

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i]
    const next = text[i + 1]

    if (inQuotes) {
      if (ch === '"' && next === '"') {
        field += '"'
        i += 1
      } else if (ch === '"') {
        inQuotes = false
      } else {
        field += ch
      }
    } else if (ch === '"') {
      inQuotes = true
    } else if (ch === ',') {
      row.push(field.trim())
      field = ''
    } else if (ch === '\r' && next === '\n') {
      row.push(field.trim())
      rows.push(row)
      row = []
      field = ''
      i += 1
    } else if (ch === '\n' || ch === '\r') {
      row.push(field.trim())
      rows.push(row)
      row = []
      field = ''
    } else {
      field += ch
    }
  }

  if (field.length > 0 || row.length > 0) {
    row.push(field.trim())
    rows.push(row)
  }

  return rows.filter((r) => r.some((cell) => cell !== ''))
}

function parseStringList(val) {
  if (!val) return []
  if (Array.isArray(val)) {
    return val.map((item) => String(item).trim()).filter(Boolean)
  }
  return String(val)
    .split(/[;|,]/)
    .map((item) => item.trim())
    .filter(Boolean)
}

function normalizeHeader(h) {
  return String(h || '')
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_')
}

function getField(obj, candidates) {
  for (const key of candidates) {
    if (obj[key] !== undefined && obj[key] !== '') return obj[key]
  }
  return undefined
}

export function parseGuestsCsv(csvText) {
  const rows = parseCsvRows(csvText)
  if (rows.length < 2) {
    throw new Error('Guests CSV must include a header row and at least one guest row.')
  }
  const headers = rows[0].map(normalizeHeader)
  const guests = []
  let autoId = 101

  for (let i = 1; i < rows.length; i += 1) {
    const cells = rows[i]
    const record = {}
    headers.forEach((h, idx) => {
      record[h] = cells[idx] ?? ''
    })

    const rawId = getField(record, ['id', 'guest_id', 'gid'])
    const parsedId = rawId !== undefined ? parseInt(rawId, 10) : autoId
    const id = Number.isNaN(parsedId) ? autoId : parsedId
    autoId = Math.max(autoId, id) + 1

    const name =
      getField(record, ['name', 'guest_name', 'full_name', 'guest']) || `Guest ${id}`
    const familyId = getField(record, ['family_id', 'family', 'group', 'group_id']) || null
    const elderly = parseBool(getField(record, ['elderly', 'is_elderly', 'senior']), false)
    const wheelchair = parseBool(
      getField(record, ['wheelchair', 'is_wheelchair', 'accessible_needed', 'needs_accessible']),
      false
    )
    const grandparent = parseBool(
      getField(record, ['grandparent', 'is_grandparent', 'away_from_draught', 'draught_sensitive']),
      false
    )
    const prefersWarm = parseBool(
      getField(record, ['prefers_warm', 'warm_preference', 'prefers_heater', 'warm_table']),
      false
    )
    const rawSpace = getField(record, ['space_required', 'seat_units', 'physical_space', 'wheelchair_space'])
    const parsedSpace = rawSpace !== undefined ? parseInt(rawSpace, 10) : NaN
    const spaceRequired = !Number.isNaN(parsedSpace) ? Math.max(1, parsedSpace) : wheelchair ? 2 : 1
    const vip = parseBool(getField(record, ['vip', 'is_vip']), false)
    const rawVipPriority = getField(record, ['vip_priority', 'vip_tier'])
    const parsedVipPriority = rawVipPriority !== undefined ? parseInt(rawVipPriority, 10) : NaN
    const vipPriority = !Number.isNaN(parsedVipPriority)
      ? Math.max(0, parsedVipPriority)
      : vip
        ? 1
        : 0
    const socialGroups = parseStringList(
      getField(record, ['social_groups', 'circles', 'communities', 'tags'])
    )
    const comfortPrefs = parseStringList(
      getField(record, ['comfort_preferences', 'comfort', 'facilities_needed'])
    )
    const mustSitWith = parseConflictList(
      getField(record, ['must_sit_with', 'mandatory_with', 'companion_ids'])
    )
    const ageCategory = String(getField(record, ['age_category', 'age_group']) || (grandparent ? 'grandparent' : elderly ? 'elderly' : 'adult')).trim() || 'adult'
    const locked = parseBool(getField(record, ['locked', 'is_locked']), false)
    const conflicts = parseConflictList(
      getField(record, ['conflicts', 'conflict_ids', 'avoid', 'cannot_sit_with'])
    )
    const rawPrev = getField(record, ['previous_table', 'prev_table', 'table_id'])
    const prevParsed = rawPrev !== undefined ? parseInt(rawPrev, 10) : NaN

    guests.push({
      id,
      name: String(name),
      family_id: familyId ? String(familyId).trim() : null,
      social_groups: socialGroups,
      age_category: ageCategory,
      elderly,
      wheelchair,
      grandparent,
      prefers_warm: prefersWarm,
      comfort_preferences: comfortPrefs,
      space_required: spaceRequired,
      vip: vip || vipPriority > 0,
      vip_priority: vipPriority,
      conflicts,
      must_sit_with: mustSitWith,
      previous_table: Number.isNaN(prevParsed) ? null : prevParsed,
      locked,
      cancelled: false,
      is_new: false,
      arrival_status: 'confirmed',
    })
  }

  if (guests.length === 0) {
    throw new Error('No guests found in CSV file.')
  }
  return guests
}

export function parseTablesCsv(csvText) {
  const rows = parseCsvRows(csvText)
  if (rows.length < 2) {
    throw new Error('Tables CSV must include a header row and at least one table row.')
  }
  const headers = rows[0].map(normalizeHeader)
  const tables = []

  for (let i = 1; i < rows.length; i += 1) {
    const cells = rows[i]
    const record = {}
    headers.forEach((h, idx) => {
      record[h] = cells[idx] ?? ''
    })

    const rawId = getField(record, ['id', 'table_id', 'tid'])
    const parsedId = rawId !== undefined ? parseInt(rawId, 10) : i
    const id = Number.isNaN(parsedId) ? i : parsedId

    const rawCap = getField(record, ['capacity', 'seats', 'max_seats', 'size'])
    const parsedCap = rawCap !== undefined ? parseInt(rawCap, 10) : 8
    const capacity = Number.isNaN(parsedCap) ? 8 : Math.max(0, parsedCap)

    const nearHeater = parseBool(getField(record, ['near_heater', 'heater', 'heated']), false)
    const accessible = parseBool(
      getField(record, ['accessible', 'wheelchair_accessible', 'is_accessible']),
      false
    )
    const available = parseBool(getField(record, ['available', 'is_available', 'active']), true)
    const draughtFree = parseBool(
      getField(record, ['draught_free', 'draft_free', 'away_from_draught', 'no_draught']),
      true
    )
    const rawWcSpots = getField(record, ['wheelchair_spots', 'wc_spots', 'wheelchair_bays', 'max_wheelchairs'])
    const parsedWcSpots = rawWcSpots !== undefined && rawWcSpots !== '' ? parseInt(rawWcSpots, 10) : NaN
    const wheelchairSpots = !Number.isNaN(parsedWcSpots) ? Math.max(0, parsedWcSpots) : null
    const rawDist = getField(record, ['distance_from_stage', 'distance', 'row'])
    const parsedDist = rawDist !== undefined ? parseInt(rawDist, 10) : 1
    const tableName = getField(record, ['name', 'table_name', 'label'])
    const rawReserved = getField(record, ['reserved_seats', 'reserved', 'buffer_seats'])
    const parsedReserved = rawReserved !== undefined ? parseInt(rawReserved, 10) : 0
    const facilities = parseStringList(getField(record, ['facilities', 'amenities']))
    const zone = getField(record, ['zone', 'venue_zone', 'section']) || 'Main Hall'

    tables.push({
      id,
      name: tableName ? String(tableName).trim() : `Table ${id}`,
      capacity,
      reserved_seats: Number.isNaN(parsedReserved) ? 0 : Math.max(0, parsedReserved),
      near_heater: nearHeater,
      accessible,
      draught_free: draughtFree,
      wheelchair_spots: wheelchairSpots,
      facilities,
      zone: String(zone).trim() || 'Main Hall',
      distance_from_stage: Number.isNaN(parsedDist) ? 1 : Math.max(0, parsedDist),
      available,
    })
  }

  if (tables.length === 0) {
    throw new Error('No tables found in CSV file.')
  }
  return tables
}

export function buildAutoTables({
  guestCount,
  totalSpaceNeeded = null,
  capacityPerTable = 10,
  extraBufferTables = 1,
  accessibleCount = 2,
  heaterCount = 3,
}) {
  const cap = Math.max(1, Number(capacityPerTable) || 10)
  const requiredSpace = totalSpaceNeeded !== null ? Math.max(guestCount, totalSpaceNeeded) : guestCount
  const baseTables = Math.max(1, Math.ceil(Math.max(1, requiredSpace) / cap))
  const totalTables = baseTables + Math.max(0, Number(extraBufferTables) || 0)
  const accCount = Math.min(totalTables, Math.max(0, Number(accessibleCount) || 0))
  const heatCount = Math.min(totalTables, Math.max(0, Number(heaterCount) || 0))

  return Array.from({ length: totalTables }, (_, idx) => ({
    id: idx + 1,
    capacity: cap,
    near_heater: idx < heatCount,
    accessible: idx < accCount,
    draught_free: idx < heatCount || idx < totalTables - 1,
    wheelchair_spots: idx < accCount ? Math.max(2, Math.floor(cap / 4)) : 0,
    distance_from_stage: Math.floor(idx / 4) + 1,
    available: true,
  }))
}

export function normalizeDatasetJson(raw, fallbackName = 'Custom Uploaded Dataset') {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error('Dataset JSON must be an object with "guests" and "tables" arrays.')
  }
  if (!Array.isArray(raw.guests) || raw.guests.length === 0) {
    throw new Error('Dataset must include a non-empty "guests" array.')
  }
  if (!Array.isArray(raw.tables) || raw.tables.length === 0) {
    throw new Error('Dataset must include a non-empty "tables" array.')
  }

  const seenGuestIds = new Set()
  const guests = raw.guests.map((g, idx) => {
    if (!g || typeof g !== 'object') {
      throw new Error(`Guest at index ${idx} must be an object.`)
    }
    const id = g.id !== undefined ? parseInt(g.id, 10) : 101 + idx
    if (Number.isNaN(id)) {
      throw new Error(`Guest at index ${idx} has a non-numeric id.`)
    }
    if (seenGuestIds.has(id)) {
      throw new Error(`Duplicate guest id detected: ${id}. Every guest must have a unique integer ID.`)
    }
    seenGuestIds.add(id)

    const vipFlag = parseBool(g.vip, false)
    const vipPriority =
      g.vip_priority !== undefined && g.vip_priority !== null
        ? Math.max(0, parseInt(g.vip_priority, 10) || 0)
        : vipFlag
          ? 1
          : 0

    return {
      id,
      name: String(g.name || `Guest ${id}`).trim(),
      family_id:
        g.family_id !== null && g.family_id !== undefined && String(g.family_id).trim() !== ''
          ? String(g.family_id).trim()
          : null,
      social_groups: parseStringList(g.social_groups),
      age_category: String(
        g.age_category || (parseBool(g.grandparent, false) ? 'grandparent' : parseBool(g.elderly, false) ? 'elderly' : 'adult')
      ).trim(),
      elderly: parseBool(g.elderly, false),
      wheelchair: parseBool(g.wheelchair, false),
      grandparent: parseBool(g.grandparent, false),
      prefers_warm: parseBool(g.prefers_warm, false),
      accessibility_needs: parseStringList(g.accessibility_needs),
      comfort_preferences: parseStringList(g.comfort_preferences),
      space_required:
        g.space_required !== undefined ? Math.max(1, parseInt(g.space_required, 10) || 1) : 1,
      vip: vipFlag || vipPriority > 0,
      vip_priority: vipPriority,
      conflicts: parseConflictList(g.conflicts),
      must_sit_with: parseConflictList(g.must_sit_with),
      previous_table:
        g.previous_table !== null && g.previous_table !== undefined
          ? parseInt(g.previous_table, 10)
          : null,
      locked: parseBool(g.locked, false),
      cancelled: parseBool(g.cancelled, false),
      is_new: parseBool(g.is_new, false),
      arrival_status: String(g.arrival_status || (parseBool(g.cancelled, false) ? 'cancelled' : parseBool(g.is_new, false) ? 'walk_in' : 'confirmed')),
      custom_requirements:
        g.custom_requirements && typeof g.custom_requirements === 'object' ? g.custom_requirements : {},
    }
  })

  const seenTableIds = new Set()
  const tables = raw.tables.map((t, idx) => {
    if (!t || typeof t !== 'object') {
      throw new Error(`Table at index ${idx} must be an object.`)
    }
    const id = t.id !== undefined ? parseInt(t.id, 10) : idx + 1
    if (Number.isNaN(id)) {
      throw new Error(`Table at index ${idx} has a non-numeric id.`)
    }
    if (seenTableIds.has(id)) {
      throw new Error(`Duplicate table id detected: ${id}. Every table must have a unique integer ID.`)
    }
    seenTableIds.add(id)

    const capacity = parseInt(t.capacity, 10)
    if (Number.isNaN(capacity) || capacity < 0) {
      throw new Error(`Table ${id} has an invalid capacity (${t.capacity}).`)
    }

    return {
      id,
      name: t.name ? String(t.name).trim() : `Table ${id}`,
      capacity,
      reserved_seats:
        t.reserved_seats !== undefined && t.reserved_seats !== null
          ? Math.max(0, parseInt(t.reserved_seats, 10) || 0)
          : 0,
      near_heater: parseBool(t.near_heater, false),
      accessible: parseBool(t.accessible, false),
      draught_free: parseBool(t.draught_free, true),
      wheelchair_spots:
        t.wheelchair_spots !== null && t.wheelchair_spots !== undefined
          ? Math.max(0, parseInt(t.wheelchair_spots, 10) || 0)
          : null,
      facilities: parseStringList(t.facilities),
      zone: String(t.zone || 'Main Hall').trim() || 'Main Hall',
      x: t.x !== null && t.x !== undefined && Number.isFinite(Number(t.x)) ? Number(t.x) : null,
      y: t.y !== null && t.y !== undefined && Number.isFinite(Number(t.y)) ? Number(t.y) : null,
      landmark_distances:
        t.landmark_distances && typeof t.landmark_distances === 'object' ? t.landmark_distances : {},
      distance_from_stage:
        t.distance_from_stage !== undefined ? Math.max(0, parseInt(t.distance_from_stage, 10) || 1) : 1,
      available: parseBool(t.available, true),
      custom_attributes:
        t.custom_attributes && typeof t.custom_attributes === 'object' ? t.custom_attributes : {},
    }
  })

  const rawWeights = raw.weights && typeof raw.weights === 'object' ? raw.weights : {}
  const weights = {
    family_split: Number.isFinite(Number(rawWeights.family_split)) ? Number(rawWeights.family_split) : 100,
    social_group_split: Number.isFinite(Number(rawWeights.social_group_split))
      ? Number(rawWeights.social_group_split)
      : 40,
    elderly_no_heater: Number.isFinite(Number(rawWeights.elderly_no_heater))
      ? Number(rawWeights.elderly_no_heater)
      : 50,
    guest_movement: Number.isFinite(Number(rawWeights.guest_movement))
      ? Number(rawWeights.guest_movement)
      : 200,
    vip_distance: Number.isFinite(Number(rawWeights.vip_distance)) ? Number(rawWeights.vip_distance) : 10,
    warm_preference: Number.isFinite(Number(rawWeights.warm_preference))
      ? Number(rawWeights.warm_preference)
      : 15,
    comfort_facility: Number.isFinite(Number(rawWeights.comfort_facility))
      ? Number(rawWeights.comfort_facility)
      : 35,
    spatial_distance: Number.isFinite(Number(rawWeights.spatial_distance))
      ? Number(rawWeights.spatial_distance)
      : 0,
  }

  return {
    name: String(raw.name || fallbackName).trim() || fallbackName,
    description: raw.description ? String(raw.description) : undefined,
    event_config: raw.event_config && typeof raw.event_config === 'object' ? raw.event_config : undefined,
    constraints: raw.constraints && typeof raw.constraints === 'object' ? raw.constraints : undefined,
    weights,
    guests,
    tables,
    relationships: Array.isArray(raw.relationships) ? raw.relationships : [],
    relationship_groups: Array.isArray(raw.relationship_groups) ? raw.relationship_groups : [],
  }
}

export function summarizeDataset(problem) {
  if (!problem) return null
  const guests = problem.guests || []
  const activeGuests = guests.filter((g) => !g.cancelled)
  const tables = problem.tables || []
  const availTables = tables.filter((t) => t.available !== false)
  const enforceReserved = problem?.constraints?.reserved_seats !== false

  const familyGroups = new Map()
  const socialGroupSet = new Set()
  const mustSitSet = new Set()
  activeGuests.forEach((g) => {
    if (g.family_id) {
      familyGroups.set(g.family_id, (familyGroups.get(g.family_id) || 0) + 1)
    }
    ;(g.social_groups || []).forEach((tag) => {
      if (tag) socialGroupSet.add(tag)
    })
    ;(g.must_sit_with || []).forEach((otherId) => {
      if (otherId !== g.id) {
        const a = Math.min(g.id, otherId)
        const b = Math.max(g.id, otherId)
        mustSitSet.add(`${a}-${b}`)
      }
    })
  })
  const multiMemberFamilies = Array.from(familyGroups.values()).filter((c) => c >= 2).length

  const validIds = new Set(activeGuests.map((g) => g.id))
  const conflictPairs = new Set()
  activeGuests.forEach((g) => {
    ;(g.conflicts || []).forEach((otherId) => {
      if (otherId !== g.id && validIds.has(otherId)) {
        const a = Math.min(g.id, otherId)
        const b = Math.max(g.id, otherId)
        conflictPairs.add(`${a}-${b}`)
      }
    })
  })

  const totalSeats = availTables.reduce((sum, t) => sum + Number(t.capacity || 0), 0)
  const reservedSeats = enforceReserved
    ? availTables.reduce((sum, t) => sum + Math.max(0, Number(t.reserved_seats || 0)), 0)
    : 0
  const allocatableSeats = Math.max(0, totalSeats - reservedSeats)
  const accessibleSeats = availTables
    .filter((t) => t.accessible)
    .reduce(
      (sum, t) =>
        sum + Math.max(0, Number(t.capacity || 0) - (enforceReserved ? Number(t.reserved_seats || 0) : 0)),
      0
    )
  const heaterSeats = availTables
    .filter((t) => t.near_heater)
    .reduce(
      (sum, t) =>
        sum + Math.max(0, Number(t.capacity || 0) - (enforceReserved ? Number(t.reserved_seats || 0) : 0)),
      0
    )

  const elderlyCount = activeGuests.filter((g) => g.elderly).length
  const grandparentCount = activeGuests.filter((g) => g.grandparent).length
  const wheelchairCount = activeGuests.filter((g) => g.wheelchair).length
  const vipCount = activeGuests.filter((g) => g.vip || Number(g.vip_priority || 0) > 0).length

  const warnings = []
  if (activeGuests.length > allocatableSeats) {
    warnings.push(
      `Seat shortage: ${activeGuests.length} guests vs ${allocatableSeats} allocatable seats (${reservedSeats} reserved) — Best-Possible mode will seat up to capacity safely.`
    )
  }
  if (wheelchairCount > accessibleSeats) {
    warnings.push(
      `Accessibility shortage: ${wheelchairCount} wheelchair guest(s) vs ${accessibleSeats} accessible seats.`
    )
  }

  return {
    guestCount: activeGuests.length,
    tableCount: availTables.length,
    totalSeats,
    reservedSeats,
    allocatableSeats,
    accessibleSeats,
    heaterSeats,
    familyCount: multiMemberFamilies,
    socialGroupCount: socialGroupSet.size,
    mandatoryGroupCount: mustSitSet.size,
    elderlyCount,
    grandparentCount,
    wheelchairCount,
    vipCount,
    conflictPairs: conflictPairs.size,
    utilizationPct:
      allocatableSeats > 0 ? Math.min(100, Math.round((activeGuests.length / allocatableSeats) * 100)) : 0,
    warnings,
  }
}

export function loadSavedCustomDatasets(scopeKey = '') {
  if (!scopeKey) return []
  try {
    const raw = window.localStorage.getItem(`${STORAGE_KEY_PREFIX}${scopeKey}`)
    if (!raw) return []
    const parsed = JSON.parse(raw)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

export function saveCustomDatasets(datasets, scopeKey = '') {
  if (!scopeKey) return
  try {
    window.localStorage.setItem(`${STORAGE_KEY_PREFIX}${scopeKey}`, JSON.stringify(datasets.slice(0, 20)))
  } catch {
    // ignore storage quota errors
  }
}

export function downloadTextFile(filename, content, mimeType = 'application/json') {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export const SAMPLE_JSON_DATASET = {
  name: 'Custom Reception (12 guests, 2 tables)',
  weights: {
    family_split: 100,
    elderly_no_heater: 50,
    guest_movement: 200,
    vip_distance: 0,
  },
  guests: [
    { id: 101, name: 'Dadi Savitri Sharma', family_id: 'F01', elderly: true, wheelchair: true, conflicts: [109] },
    { id: 102, name: 'Rajesh Sharma', family_id: 'F01', elderly: false, wheelchair: false, conflicts: [] },
    { id: 103, name: 'Sunita Sharma', family_id: 'F01', elderly: false, wheelchair: false, conflicts: [] },
    { id: 104, name: 'Aarav Sharma', family_id: 'F01', elderly: false, wheelchair: false, conflicts: [] },
    { id: 105, name: 'Nana Harish Verma', family_id: 'F02', elderly: true, wheelchair: false, conflicts: [] },
    { id: 106, name: 'Nani Kamala Verma', family_id: 'F02', elderly: true, wheelchair: false, conflicts: [] },
    { id: 107, name: 'Vikram Verma', family_id: 'F02', elderly: false, wheelchair: false, conflicts: [] },
    { id: 108, name: 'Ananya Verma', family_id: 'F02', elderly: false, wheelchair: false, conflicts: [] },
    { id: 109, name: 'Mahesh Kapoor', family_id: 'F03', elderly: false, wheelchair: false, conflicts: [101] },
    { id: 110, name: 'Nisha Kapoor', family_id: 'F03', elderly: false, wheelchair: false, conflicts: [] },
    { id: 111, name: 'Rhea Kapoor', family_id: 'F03', elderly: false, wheelchair: false, conflicts: [] },
    { id: 112, name: 'Siddharth Rao', family_id: null, elderly: false, wheelchair: false, conflicts: [] },
  ],
  tables: [
    { id: 1, capacity: 7, near_heater: true, accessible: true, available: true },
    { id: 2, capacity: 7, near_heater: false, accessible: false, available: true },
  ],
}

export const SAMPLE_GUESTS_CSV = `id,name,family_id,elderly,wheelchair,conflicts
101,Dadi Savitri Sharma,F01,true,true,109
102,Rajesh Sharma,F01,false,false,
103,Sunita Sharma,F01,false,false,
104,Aarav Sharma,F01,false,false,
105,Nana Harish Verma,F02,true,false,
106,Nani Kamala Verma,F02,true,false,
107,Vikram Verma,F02,false,false,
108,Ananya Verma,F02,false,false,
109,Mahesh Kapoor,F03,false,false,101
110,Nisha Kapoor,F03,false,false,
111,Rhea Kapoor,F03,false,false,
112,Siddharth Rao,,false,false,
`

export const SAMPLE_TABLES_CSV = `id,capacity,near_heater,accessible,available
1,7,true,true,true
2,7,false,false,true
`
