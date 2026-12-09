import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { ArrowDownUp, ArrowRight, CalendarDays, ChartNoAxesColumnIncreasing, Check, ChevronRight, CloudSun, Info, Layers3, MapPin, Navigation, Radio, RotateCcw, Route, Truck, Wind } from 'lucide-react'
import { formatDuration, formatTime, localDeparture, requestPlan, riskColors, riskNames, routeColors, timeZones, toInstant } from './api'
import ForecastTimeline from './ForecastTimeline'
import example from './example.json'

const defaultZone = 'America/Denver'
const number = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const RouteMap = lazy(() => import('./RouteMap'))

function initialForm() {
  return {
    origin: example.trip.origin, destination: example.trip.destination,
    departure: localDeparture(Date.now() + 60 * 60 * 1000, defaultZone),
    zone: defaultZone, weight: '36000', interval: 25,
  }
}

function riskText(route) {
  if (route.blocked) return 'No travel'
  if (route.unknown_miles) return 'Incomplete forecast'
  return riskNames[route.risk_miles.findLastIndex((miles) => miles > 0)] || 'Low'
}

function riskColor(route) {
  if (route.blocked) return riskColors[4]
  if (route.unknown_miles) return '#617286'
  return riskColors[route.risk_miles.findLastIndex((miles) => miles > 0)] || riskColors[0]
}

function RiskBar({ route }) {
  const miles = [...route.risk_miles, route.unknown_miles]
  const colors = [...riskColors, '#a4afbc']
  const names = [...riskNames, 'Unknown']
  return <span className="risk-bar" role="img" aria-label={miles.map((distance, index) =>
    distance > 0 ? `${names[index]} ${number.format(distance)} mi` : null).filter(Boolean).join(', ')}>
    {miles.map((distance, index) => distance > 0 && <span key={names[index]}
      style={{ flexGrow: distance, backgroundColor: colors[index] }} title={`${names[index]} · ${number.format(distance)} mi`} />)}
  </span>
}

function recommendationReason(best, routes) {
  const eligible = routes.filter((route) => route.id !== best.id && !route.blocked && !route.unknown_miles)
  if (!eligible.length) return routes.length === 1
    ? 'The only available route has complete forecast coverage.'
    : 'Other routes have No Travel segments or missing forecasts.'

  const bySevere = eligible.filter((route) => route.risk_miles[3] === best.risk_miles[3])
  if (!bySevere.length) return 'Fewest Severe miles among routes with complete forecasts.'
  const byHigh = bySevere.filter((route) => route.risk_miles[2] === best.risk_miles[2])
  if (!byHigh.length) return 'Fewest High miles among routes tied on Severe miles.'
  if (byHigh.every((route) => route.average_risk !== best.average_risk)) {
    return 'Lowest average risk among routes tied on High and Severe miles.'
  }
  return 'Shortest drive among routes with the same risk scores.'
}

function Recommendation({ plan, zone, onSelect }) {
  const best = plan.routes.find((route) => route.id === plan.recommended_id)
  if (!best) return <div className="recommendation unavailable" role="status">
    <h3>No recommended route</h3>
    <p>Every route has a No Travel segment or missing forecast coverage.</p>
  </div>

  return <div className="recommendation">
    <button type="button" className="recommendation-title" onClick={() => onSelect(best.id)}>
      <span className="recommendation-icon"><Check size={15} strokeWidth={2.6} /></span>
      <span>Route {best.id} recommended</span><ChevronRight size={16} />
    </button>
    <div className="recommendation-metrics"><strong>{formatDuration(best.duration_seconds)}</strong><span>{number.format(best.miles)} mi</span></div>
    <p>{recommendationReason(best, plan.routes)}</p>
    <div className="recommendation-eta"><CalendarDays size={15} /> Arrives {formatTime(best.arrival, zone)}</div>
  </div>
}

function RouteList({ plan, active, setActive, zone }) {
  return <div className="comparison" aria-label="Route comparison">
    {plan.routes.map((route, index) => {
      const isBest = route.id === plan.recommended_id
      const risk = riskText(route)
      const riskSummary = route.blocked ? `${number.format(route.risk_miles[4])} mi affected`
        : route.unknown_miles ? `${number.format(route.unknown_miles)} mi missing`
          : `${number.format(route.risk_miles[2])} high · ${number.format(route.risk_miles[3])} severe mi`
      return <button type="button" className={`route-row ${active === route.id ? 'selected' : ''}`}
        key={route.id} aria-pressed={active === route.id} onClick={() => setActive(route.id)}>
        <span className="route-letter" style={{ '--route': routeColors[index] }}>{route.id}</span>
        <span className="route-name"><strong>Route {route.id}{isBest && <Check size={13} className="recommended-check" aria-label="Recommended" />}</strong>
          <small>{number.format(route.miles)} mi</small>
        </span>
        <span className="route-measure"><strong>{formatDuration(route.duration_seconds)}</strong><small>{formatTime(route.arrival, zone)}</small></span>
        <span className="route-risk"><span><i className="legend-dot" style={{ background: riskColor(route) }} />{risk}</span>
          <span>{riskSummary}</span></span>
        <RiskBar route={route} />
      </button>
    })}
  </div>
}

function Checkpoints({ route, zone }) {
  return <details className="checkpoints">
    <summary><span>Route {route.id} checkpoints</span><small>{route.checkpoints.length} forecast locations</small></summary>
    <div className="table-scroll" tabIndex="0" aria-label="Checkpoint forecast table">
      <table>
        <thead><tr><th>Mile</th><th>ETA</th><th>Risk</th><th>Wind</th><th>Rain</th><th>Snow</th></tr></thead>
        <tbody>{route.checkpoints.map((checkpoint) => {
          const [level, wind, rain, snow] = checkpoint.weather || []
          return <tr key={checkpoint.mile}><td>{number.format(checkpoint.mile)}</td><td>{formatTime(checkpoint.eta, zone)}</td>
            <td><span className="legend-dot" style={{ background: riskColors[level] || '#6a7483' }} />{riskNames[level] || 'Unavailable'}</td>
            <td>{wind === undefined ? '—' : `${wind} mph`}</td>
            <td>{rain === undefined ? '—' : `${rain} in/h`}</td>
            <td>{snow === undefined ? '—' : `${snow} in/h`}</td></tr>
        })}</tbody>
      </table>
    </div>
  </details>
}

export default function App() {
  const [form, setForm] = useState(initialForm)
  const [plan, setPlan] = useState(example)
  const [planZone, setPlanZone] = useState(defaultZone)
  const [active, setActive] = useState(example.recommended_id || example.routes[0].id)
  const [hour, setHour] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [showHeat, setShowHeat] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const request = useRef(null)
  const results = useRef(null)
  const isExample = plan.mode === 'example'
  const route = plan.routes.find((item) => item.id === active) || plan.routes[0]
  const setField = (key, value) => setForm((current) => ({ ...current, [key]: value }))
  const swapLocations = () => setForm((current) => ({ ...current, origin: current.destination, destination: current.origin }))
  useEffect(() => () => request.current?.abort(), [])

  async function planTrip(event) {
    event.preventDefault()
    request.current?.abort()
    const controller = new AbortController()
    request.current = controller
    setError('')
    setBusy(true)
    try {
      const result = await requestPlan({
        origin: form.origin, destination: form.destination, departure: toInstant(form.departure, form.zone),
        load_lbs: Number(form.weight), interval_miles: form.interval,
      }, controller.signal)
      if (controller.signal.aborted) return
      setPlan(result)
      setPlanZone(form.zone)
      setActive(result.recommended_id || result.routes[0].id)
      setHour(0)
      setPlaying(false)
      if (window.matchMedia('(max-width: 680px)').matches) {
        requestAnimationFrame(() => results.current?.scrollIntoView({ block: 'start' }))
      }
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  function loadExample() {
    request.current?.abort()
    setBusy(false)
    setError('')
    setForm(initialForm())
    setPlan(example)
    setPlanZone(defaultZone)
    setActive(example.recommended_id || example.routes[0].id)
    setHour(0)
    setPlaying(false)
    setShowHeat(true)
  }

  return <div className="app-shell">
    <div className="alpine-sky" aria-hidden="true"><span className="sky-trail trail-one" /><span className="sky-trail trail-two" /></div>
    <header className="topbar">
      <a className="brand" href="#planner"><span className="brand-mark"><Wind size={24} strokeWidth={2.25} /></span><strong>RouteCast</strong></a>
      <nav className="top-nav" aria-label="Dashboard shortcuts">
        <a href="#planner"><Route size={17} /> Routing</a>
        <a href="#forecast"><CloudSun size={17} /> Forecast</a>
        <a href="#compare"><ChartNoAxesColumnIncreasing size={17} /> Compare</a>
      </nav>
      <div className="header-tools">
        <div className={`mode ${isExample ? 'example' : ''}`} role="status"><Radio size={14} />{isExample ? 'Example forecast' : 'Live forecast'}</div>
        <button type="button" className="quiet-button" aria-label="Load example" title="Load example" onClick={loadExample}><RotateCcw size={15} /><span>Load example</span></button>
      </div>
    </header>
    <main className="workspace">
      <div className="intro">
        <div><p className="intro-kicker">Weather-aware routing</p><h1>Plan smarter routes.<em>Stay ahead of weather.</em></h1></div>
        <p className="intro-copy">Compare weather risk and arrival times to choose the best route for your load.</p>
      </div>
      <div className="workspace-grid">
        <aside className="side">
          <form className="planner panel" id="planner" onSubmit={planTrip} aria-busy={busy} tabIndex={-1}>
            <div className="panel-title"><span className="panel-icon trip-icon"><Truck size={22} /></span><h2>Trip details</h2></div>
            <div className="locations">
              <label htmlFor="origin">Origin</label>
              <div className="input-icon"><Navigation size={15} /><input id="origin" value={form.origin} maxLength={120}
                onChange={(e) => setField('origin', e.target.value)} placeholder="City, ST" required /></div>
              <button type="button" className="swap-button" aria-label="Swap origin and destination" title="Swap origin and destination" onClick={swapLocations}><ArrowDownUp size={16} /></button>
              <label htmlFor="destination">Destination</label>
              <div className="input-icon"><MapPin size={16} /><input id="destination" value={form.destination} maxLength={120}
                onChange={(e) => setField('destination', e.target.value)} placeholder="City, ST" required /></div>
            </div>
            <div className="field">
              <label htmlFor="departure">Departure</label>
              <div className="input-icon"><CalendarDays size={16} /><input id="departure" type="datetime-local" value={form.departure}
                onChange={(e) => setField('departure', e.target.value)} required /></div>
              <select aria-label="Departure time zone" value={form.zone} onChange={(e) => setField('zone', e.target.value)}>
                {timeZones.map(([zone, name]) => <option key={zone} value={zone}>{name} time</option>)}
              </select>
            </div>
            <div className="field">
              <label htmlFor="weight">Load weight</label>
              <div className="input-icon"><Truck size={17} /><input id="weight" type="number" min="0" max="100000"
                value={form.weight} onChange={(e) => setField('weight', e.target.value)} required /><span className="unit">lb</span></div>
            </div>
            <fieldset className="interval">
              <legend>Checkpoint spacing</legend>
              <div className="segments">
                {[10, 25, 50].map((miles) => <label key={miles}>
                  <input type="radio" name="interval" value={miles} checked={form.interval === miles}
                    onChange={() => setField('interval', miles)} /><span>{miles} mi</span>
                </label>)}
              </div>
            </fieldset>
            <button className="plan-button" type="submit" disabled={busy}><Route size={20} /><span>{busy ? 'Checking routes and weather…' : 'Compare routes'}</span><span className="plan-arrow"><ArrowRight size={18} /></span></button>
            {error && <p className="notice error" role="alert">{error}</p>}
          </form>
          <p className="side-note"><Info size={16} /> Road routes use a standard driving profile. Check truck restrictions before departure.</p>
        </aside>
        <section ref={results} className="results" aria-label="Route and forecast results" aria-busy={busy}>
          <div className="map-panel panel">
            <div className="map-heading">
              <div><h2>{plan.trip.origin}<ArrowRight size={17} />{plan.trip.destination}</h2>
                <p>{plan.trip.interval_miles} mi checkpoints · {number.format(plan.trip.load_lbs)} lb load
                  {isExample && <span className="sample-note"> · Simulated forecast</span>}</p>
              </div>
              <button className="layer-button" type="button" aria-pressed={showHeat} onClick={() => setShowHeat(!showHeat)}>
                <Layers3 size={17} /> Heatmap
              </button>
            </div>
            <Suspense fallback={<div className="leaflet-map map-loading" role="status">Loading map…</div>}>
              <RouteMap plan={plan} active={active} hour={hour} showHeat={showHeat} zone={planZone} onSelect={setActive} />
            </Suspense>
            <ForecastTimeline plan={plan} route={route} hour={hour} onHourChange={setHour} zone={planZone}
              playing={playing} setPlaying={setPlaying} />
          </div>
          <section className="panel route-panel" id="compare" aria-labelledby="compare-title" tabIndex={-1}>
            <div className="panel-title spread"><span className="panel-icon comparison-icon"><ChartNoAxesColumnIncreasing size={21} /></span>
              <h2 id="compare-title">Route comparison</h2><span className="option-count">{plan.routes.length} options</span></div>
            <p className="comparison-caption">Risk scored at each checkpoint’s arrival time.</p>
            {!isExample && plan.routes.length < 3 && <p className="notice">Only {plan.routes.length} distinct {plan.routes.length === 1 ? 'route was' : 'routes were'} available for this trip.</p>}
            <Recommendation plan={plan} zone={planZone} onSelect={setActive} />
            <RouteList plan={plan} active={active} setActive={setActive} zone={planZone} />
          </section>
          <section className="panel checkpoint-panel" aria-label="Selected route checkpoints">
            <Checkpoints route={route} zone={planZone} />
          </section>
        </section>
      </div>
    </main>
    <footer className="footer">
      Routing by {plan.routing_profile?.replace(' standard driving', '') || 'OSRM'} · {isExample
        ? 'Simulated forecast'
        : `Forecasts by ${plan.weather_source || 'Open-Meteo'}`}
      {plan.weather_source?.includes('NOAA/NWS') && ' · NWS precipitation rates are averaged over forecast periods'}
    </footer>
  </div>
}
