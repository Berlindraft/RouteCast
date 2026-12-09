export const timeZones = [
  ['America/New_York', 'Eastern'],
  ['America/Chicago', 'Central'],
  ['America/Denver', 'Mountain'],
  ['America/Los_Angeles', 'Pacific'],
  ['America/Phoenix', 'Arizona'],
  ['America/Anchorage', 'Alaska'],
  ['Pacific/Honolulu', 'Hawaii'],
]

function localParts(date, zone) {
  return Object.fromEntries(new Intl.DateTimeFormat('en-CA', {
    timeZone: zone, hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit',
  }).formatToParts(date).map(({ type, value }) => [type, value]))
}

export function localDeparture(date, zone) {
  const { year, month, day, hour, minute } = localParts(date, zone)
  return `${year}-${month}-${day}T${hour}:${minute}`
}

export function toInstant(value, zone) {
  const naive = Date.parse(`${value}:00Z`)
  if (!Number.isFinite(naive)) throw new Error('Choose a valid departure date and time.')
  // Test offsets on both sides of the date to detect daylight-saving transitions.
  const offsets = [-24, 24].map((h) => {
    const probe = naive + h * 3600_000
    const { year, month, day, hour, minute } = localParts(probe, zone)
    return Date.UTC(+year, +month - 1, +day, +hour, +minute) - probe
  })
  const candidates = [...new Set(offsets)].map((offset) => naive - offset)
    .filter((instant) => localDeparture(instant, zone) === value)
  if (candidates.length !== 1) throw new Error('That local time is ambiguous or skipped by daylight saving. Choose a different time.')
  return new Date(candidates[0]).toISOString()
}

export async function requestPlan(data, signal) {
  const response = await fetch('/api/routecast/plan', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-App-ID': 'routecast' },
    body: JSON.stringify(data),
    signal,
  })
  const payload = await response.json().catch(() => null)
  if (!response.ok || !payload?.routes) {
    throw new Error(payload?.error || (response.status === 404
      ? 'The shared backend does not have the RouteCast endpoint deployed yet.'
      : 'The planner did not return a result. Try again shortly.'))
  }
  return payload
}

export function formatTime(value, timeZone, withDate = false) {
  return new Intl.DateTimeFormat('en-US', {
    timeZone, hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
    ...(withDate ? { weekday: 'short', month: 'short', day: 'numeric' } : {}),
  }).format(new Date(value))
}

export function formatDuration(seconds) {
  const minutes = Math.round(seconds / 60)
  return `${Math.floor(minutes / 60)}h ${String(minutes % 60).padStart(2, '0')}m`
}

export const riskNames = ['Low', 'Moderate', 'High', 'Severe', 'No travel']
export const riskColors = ['#0dab74', '#e6a527', '#f27343', '#df405c', '#a161db']
export const routeColors = ['#2866e4', '#008f77', '#8756c7']
