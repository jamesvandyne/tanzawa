import { Controller } from "@hotwired/stimulus"
import L from 'leaflet';

// Draws a small, mostly static map on a Year in Review card from JSON rendered with json_script.
//   arc:    {"arc": [[lat, lon], ...], "start": {"name"}, "end": {"name"}} - a flight path
//   points: {"points": [{"lat", "lon", "name", "visits"}, ...]} - check-ins, sized by visits
export default class extends Controller {
    static get values() {
        return { source: String }
    }

    connect() {
        const data = JSON.parse(document.getElementById(this.sourceValue).textContent);
        // Cards scroll vertically, so the map must not swallow scroll or swipe gestures.
        const map = L.map(this.element, {
            zoomControl: false,
            scrollWheelZoom: false,
            dragging: !L.Browser.mobile,
            touchZoom: false,
            doubleClickZoom: false,
            attributionControl: true,
        });
        this.map = map;
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            referrerPolicy: 'strict-origin-when-cross-origin',
            maxZoom: 18,
            // Arcs may run past 180°; repeat the world so they stay on tiles.
            noWrap: false,
        }).addTo(map);

        const bounds = data.arc ? this.drawArc(data) : this.drawPoints(data.points);
        if (bounds && bounds.isValid()) {
            map.fitBounds(bounds, { padding: [24, 24], maxZoom: 12 });
        } else {
            map.setView([20, 0], 1);
        }
    }

    disconnect() {
        if (this.map) {
            this.map.remove();
        }
    }

    get color() {
        return getComputedStyle(document.documentElement).getPropertyValue('--color-secondary-800').trim() || '#7476d6';
    }

    drawArc(data) {
        const line = L.polyline(data.arc, { color: this.color, weight: 3, dashArray: '6 8' }).addTo(this.map);
        const ends = [[data.arc[0], data.start.name], [data.arc[data.arc.length - 1], data.end.name]];
        ends.forEach(([latLng, name]) => {
            L.circleMarker(latLng, { radius: 6, color: this.color, fillColor: this.color, fillOpacity: 1 })
                .bindTooltip(name, { permanent: true, direction: 'top', offset: [0, -6] })
                .addTo(this.map);
        });
        return line.getBounds();
    }

    drawPoints(points) {
        const markers = points.map(point => L.circleMarker([point.lat, point.lon], {
            radius: Math.min(4 + Math.sqrt(point.visits) * 2, 16),
            color: this.color,
            fillColor: this.color,
            fillOpacity: 0.5,
            weight: 1,
        }).bindTooltip(`${point.name} (${point.visits})`).addTo(this.map));
        return markers.length ? L.featureGroup(markers).getBounds() : null;
    }
}
