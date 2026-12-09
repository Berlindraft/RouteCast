import { useEffect, useMemo } from 'react'
import { ArrowDown, CloudSun, Pause, Play } from 'lucide-react'
import { formatTime, riskColors, riskNames } from './api'

const TICKS = [0, 12, 24, 36, 48]
const LAST_HOUR = 48

function RiskProfile({ profile }) {
  const chart = useMemo(() => {
    const runs = []
    let run = []
    for (const [index, level] of profile.entries()) {
      if (level === null) {
        if (run.length) runs.push(run)
        run = []
        continue
      }
      run.push([index, 24 - level * 5])
    }
    if (run.length) runs.push(run)
    return runs.map((points) => {
      const path = points.map(([x, y], index) => `${index === 0 ? 'M' : 'L'}${x},${y}`).join(' ')
      return { path, area: `${path} L${points.at(-1)[0]},31 L${points[0][0]},31 Z` }
    })
  }, [profile])

  return <svg className="forecast-profile" viewBox="0 0 48 33" preserveAspectRatio="none" aria-hidden="true">
    <defs>
      <linearGradient id="forecast-risk-colors" gradientUnits="userSpaceOnUse" x1="0" x2="48" y1="0" y2="0">
        {profile.map((level, hour) => <stop key={hour} offset={hour / LAST_HOUR}
          stopColor={level === null ? 'transparent' : riskColors[level]} />)}
      </linearGradient>
    </defs>
    {chart.map(({ path, area }) => <g key={path}>
      <path d={area} fill="url(#forecast-risk-colors)" opacity=".22" />
      <path d={path} fill="none" stroke="url(#forecast-risk-colors)" strokeWidth="2.5" vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
    </g>)}
  </svg>
}

export default function ForecastTimeline({ plan, route, hour, onHourChange, zone, playing, setPlaying }) {
  const profile = useMemo(() => plan.forecast_times.map((_, hourIndex) => {
    let worst = null
    for (const checkpoint of route.checkpoints) {
      const level = plan.forecast_series[checkpoint.series]?.[hourIndex]?.[0]
      if (level !== undefined && (worst === null || level > worst)) worst = level
    }
    return worst
  }), [plan, route])
  const forecastTime = formatTime(plan.forecast_times[hour], zone, true)
  const peakRisk = profile[hour] === null
    ? `Forecast unavailable for Route ${route.id}`
    : `Highest checkpoint risk on Route ${route.id} is ${riskNames[profile[hour]]}`

  useEffect(() => {
    if (!playing) return
    if (hour >= LAST_HOUR) return
    const timeout = setTimeout(() => {
      const next = hour + 1
      onHourChange(next)
      if (next === LAST_HOUR) setPlaying(false)
    }, 460)
    return () => clearTimeout(timeout)
  }, [playing, hour, onHourChange, setPlaying])

  const isPlaying = playing && hour < LAST_HOUR

  function togglePlayback() {
    if (isPlaying) {
      setPlaying(false)
      return
    }
    if (hour === LAST_HOUR) onHourChange(0)
    setPlaying(true)
  }

  return <div className="forecast" id="forecast" tabIndex={-1}>
    <div className="forecast-heading">
      <div className="forecast-label"><CloudSun size={27} /><div>
        <label htmlFor="forecast-hour">Corridor forecast</label>
        <span>{forecastTime}</span>
      </div></div>
      <output htmlFor="forecast-hour">+{hour} h</output>
    </div>
    <div className="forecast-controls">
      <button type="button" className="play-button" onClick={togglePlayback}
        aria-label={isPlaying ? 'Pause forecast' : 'Play forecast'}>
        {isPlaying ? <Pause size={17} fill="currentColor" /> : <Play size={17} fill="currentColor" />}
      </button>
      <div className="forecast-scrubber">
        <RiskProfile profile={profile} />
        <input id="forecast-hour" type="range" min="0" max={LAST_HOUR} step="1" value={hour}
          aria-valuetext={`Plus ${hour} hours, ${forecastTime}. ${peakRisk}.`}
          onChange={(event) => {
            setPlaying(false)
            onHourChange(Number(event.target.value))
          }} />
        <div className="ticks" aria-hidden="true">{TICKS.map((tick) => <span key={tick}>{tick} h</span>)}</div>
      </div>
    </div>
    <div className="legend" aria-label="Weather risk legend">
      {riskNames.map((name, index) => <span key={name}><i style={{ background: riskColors[index] }} className="legend-dot" />{name}</span>)}
    </div>
    <a className="compare-link" href="#compare">Compare {plan.routes.length} {plan.routes.length === 1 ? 'route' : 'routes'} <ArrowDown size={14} /></a>
  </div>
}
