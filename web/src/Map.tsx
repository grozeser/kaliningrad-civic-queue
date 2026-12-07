import { useEffect, useRef, useState } from 'react'
import { Map, Marker, NavigationControl } from 'maplibre-gl'
import type { StyleSpecification } from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'

export type Address = { id: number; label: string; lng: number; lat: number }

const style: StyleSpecification = {
  version: 8,
  sources: {
    city: { type: 'geojson', data: '/schematic.geojson' },
  },
  layers: [
    { id: 'ground', type: 'background', paint: { 'background-color': '#e8ede7' } },
    { id: 'parks', type: 'fill', source: 'city', filter: ['==', ['get', 'kind'], 'park'], paint: { 'fill-color': '#d5e2d0' } },
    { id: 'water', type: 'line', source: 'city', filter: ['==', ['get', 'kind'], 'water'], paint: { 'line-color': '#a0c6d0', 'line-width': 16 }, layout: { 'line-join': 'round', 'line-cap': 'round' } },
    { id: 'streets', type: 'line', source: 'city', filter: ['==', ['get', 'kind'], 'road'], paint: { 'line-color': '#fcfcf7', 'line-width': 4 } },
  ],
}

export function CityMap({ points, selected, onSelect }: {
  points: Address[]; selected?: Address; onSelect: (address: Address) => void
}) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<Map | null>(null)
  const [unavailable, setUnavailable] = useState(false)

  useEffect(() => {
    try {
      map.current = new Map({
        container: container.current!, style, center: [20.514, 54.7085], zoom: 12.15,
        minZoom: 10, maxZoom: 17, dragRotate: false,
      })
      map.current.addControl(new NavigationControl({ showCompass: false }), 'top-right')
      return () => { map.current?.remove(); map.current = null }
    } catch {
      setUnavailable(true)
    }
  }, [])

  useEffect(() => {
    const current = map.current
    if (!current) return
    const markers = points.map(point => {
      const pin = document.createElement('button')
      pin.className = point.id === selected?.id ? 'pin selected' : 'pin'
      pin.type = 'button'
      pin.title = point.label
      pin.setAttribute('aria-label', point.label)
      pin.onclick = () => onSelect(point)
      return new Marker({ element: pin }).setLngLat([point.lng, point.lat]).addTo(current)
    })
    return () => markers.forEach(marker => marker.remove())
  }, [points, selected?.id, onSelect])

  useEffect(() => {
    if (selected) map.current?.easeTo({ center: [selected.lng, selected.lat], duration: 250 })
  }, [selected])

  return <div className="map-holder">
    <div ref={container} className="map" aria-label="Схема демонстрационных адресов" />
    {unavailable && <p className="map-note">Карта недоступна. Адрес можно выбрать в списке.</p>}
    <span className="map-credit">Калининград · демонстрационная схема</span>
  </div>
}
