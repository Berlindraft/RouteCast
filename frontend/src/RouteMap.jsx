import { useEffect, useRef } from 'react'
import L from 'leaflet'
import SimpleHeat from 'simpleheat'
import { LocateFixed } from 'lucide-react'
import 'leaflet/dist/leaflet.css'
import { riskColors, riskNames, routeColors, formatTime } from './api'

const toLatLng = ([lon, lat]) => [lat, lon]

function fitRouteBounds(map, plan) {
  const bounds = L.latLngBounds(plan.routes.flatMap((route) => route.geometry.map(toLatLng)))
  if (bounds.isValid()) map.fitBounds(bounds.pad(0.14), { maxZoom: 12, animate: false })
}

class ForecastLayer extends L.Layer {
  onAdd(map) {
    this.map = map
    this.points = []
    this.canvas = L.DomUtil.create('canvas', 'leaflet-layer leaflet-zoom-hide', map.getPane('forecast'))
    this.canvas.setAttribute('aria-hidden', 'true')
    this.renderer = new SimpleHeat(this.canvas).max(1).radius(31, 27).gradient({
      0.15: '#54d8a7', 0.40: '#f2df51', 0.60: '#fa8c2c', 0.82: '#e64050', 1: '#a23d85',
    })
    map.on('moveend resize zoomend', this.schedule, this)
    this.schedule()
  }

  onRemove(map) {
    map.off('moveend resize zoomend', this.schedule, this)
    cancelAnimationFrame(this.frame)
    this.canvas.remove()
  }

  setPoints(points) {
    this.points = points
    this.schedule()
  }

  schedule() {
    if (this.frame) return
    this.frame = requestAnimationFrame(() => {
      this.frame = 0
      const size = this.map.getSize()
      if (!size.x || !size.y) return
      if (this.canvas.width !== size.x || this.canvas.height !== size.y) {
        this.canvas.width = size.x
        this.canvas.height = size.y
      }
      L.DomUtil.setPosition(this.canvas, this.map.containerPointToLayerPoint([0, 0]))
      const cells = new Map()
      for (const [lat, lon, risk] of this.points) {
        const { x, y } = this.map.latLngToContainerPoint([lat, lon])
        if (x < -60 || y < -60 || x > size.x + 60 || y > size.y + 60) continue
        const key = `${Math.floor(x / 23)},${Math.floor(y / 23)}`
        if (!cells.has(key) || cells.get(key)[2] < risk) cells.set(key, [x, y, risk])
      }
      this.renderer.data([...cells.values()]).draw(0.12)
    })
  }
}

function popup(label, detail) {
  const box = document.createElement('div')
  const title = document.createElement('strong')
  const copy = document.createElement('p')
  title.textContent = label
  copy.textContent = detail
  box.append(title, copy)
  return box
}

function endpointLabel(title) {
  const text = document.createElement('span')
  text.textContent = title.split(',')[0]
  return text
}

export default function RouteMap({ plan, active, hour, showHeat, zone, onSelect }) {
  const container = useRef(null)
  const mapRef = useRef(null)
  const lines = useRef(null)
  const heat = useRef(null)

  useEffect(() => {
    const map = L.map(container.current, { scrollWheelZoom: false, zoomControl: false, zoomSnap: 0.25, zoomDelta: 0.75 })
      .setView([39.3, -106.5], 6)
    L.control.zoom({ position: 'bottomright' }).addTo(map)
    const topo = L.tileLayer('https://basemap.nationalmap.gov/arcgis/rest/services/USGSTopo/MapServer/tile/{z}/{y}/{x}', {
      attribution: '<a href="https://www.usgs.gov/programs/national-geospatial-program/national-map">USGS National Geospatial Program</a>',
      maxNativeZoom: 16, maxZoom: 19,
    })
    let tileErrors = 0
    topo.on('tileerror', () => {
      if (++tileErrors !== 2) return
      topo.remove()
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
        maxZoom: 19,
      }).addTo(map)
    }).addTo(map)
    map.createPane('forecast')
    map.getPane('forecast').style.zIndex = '350'
    map.getPane('forecast').style.pointerEvents = 'none'
    lines.current = L.layerGroup().addTo(map)
    heat.current = new ForecastLayer().addTo(map)
    mapRef.current = map
    return () => map.remove()
  }, [])

  useEffect(() => {
    const map = mapRef.current
    fitRouteBounds(map, plan)
    let previousWidth = map.getSize().x
    const observer = new ResizeObserver(() => {
      map.invalidateSize({ pan: false })
      const width = map.getSize().x
      if (width === previousWidth) return
      previousWidth = width
      fitRouteBounds(map, plan)
    })
    observer.observe(container.current)
    return () => observer.disconnect()
  }, [plan])

  useEffect(() => {
    const group = lines.current
    group.clearLayers()
    const ordered = [...plan.routes].sort((a, b) => Number(a.id === active) - Number(b.id === active))
    for (const route of ordered) {
      const selected = route.id === active
      const color = routeColors[route.id.charCodeAt(0) - 65]
      const coordinates = route.geometry.map(toLatLng)
      L.polyline(coordinates, { color, weight: selected ? 14 : 10, interactive: false, opacity: 0.29 }).addTo(group)
      L.polyline(coordinates, { color: '#f1faff', weight: selected ? 8 : 6, interactive: false, opacity: 0.96 }).addTo(group)
      L.polyline(coordinates, { color, weight: selected ? 5.2 : 3.7, opacity: selected ? 1 : 0.93 })
        .on('click', () => onSelect(route.id)).addTo(group)
      if (!selected) continue
      for (const [index, checkpoint] of route.checkpoints.entries()) {
        const endpoint = index === 0 || index === route.checkpoints.length - 1
        const title = endpoint ? (index === 0 ? plan.trip.origin : plan.trip.destination) : `Mile ${Math.round(checkpoint.mile)}`
        const [level, wind, rain, snow] = checkpoint.weather || []
        const label = level === undefined ? 'Forecast unavailable' : `${riskNames[level]} · ${wind} mph wind · ${rain} in/h rain · ${snow} in/h snow`
        const detail = `${formatTime(checkpoint.eta, zone)} · ${label}`
        if (endpoint) {
          const direction = checkpoint.point[0] > route.checkpoints.at(index === 0 ? -1 : 0).point[0] ? 'left' : 'right'
          L.marker(toLatLng(checkpoint.point), {
            title, icon: L.divIcon({ className: 'route-endpoint-pin', iconSize: [21, 21], iconAnchor: [10, 14] }),
          }).bindTooltip(endpointLabel(title), { className: 'route-endpoint-label', direction, offset: [0, -4], permanent: route.miles >= 90 })
            .bindPopup(popup(title, detail)).addTo(group)
        } else {
          L.circleMarker(toLatLng(checkpoint.point), {
            radius: 3.7, color: '#f9fcfd', fillColor: riskColors[level] || '#5b677a',
            fillOpacity: 1, weight: 1.7,
          }).bindPopup(popup(title, detail)).addTo(group)
        }
      }
    }
  }, [plan, active, zone, onSelect])

  useEffect(() => {
    const points = new Map()
    if (showHeat) {
      for (const route of plan.routes) {
        for (const checkpoint of route.checkpoints) {
          const reading = plan.forecast_series[checkpoint.series]?.[hour]
          if (!reading) continue
          const key = checkpoint.point.join(',')
          points.set(key, [...toLatLng(checkpoint.point), [0.14, 0.36, 0.62, 0.83, 1][reading[0]]])
        }
      }
    }
    heat.current.setPoints([...points.values()])
  }, [plan, showHeat, hour])

  return <div className="map-frame">
    <div ref={container} className="leaflet-map" role="region" aria-label="Interactive map of route options and forecast risk" />
    <button className="map-recenter" type="button" aria-label="Fit map to routes" title="Fit map to routes"
      onClick={() => fitRouteBounds(mapRef.current, plan)}><LocateFixed size={18} /></button>
  </div>
}
