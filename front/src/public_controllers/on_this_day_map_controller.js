import { Controller } from "@hotwired/stimulus"
import L from 'leaflet';

// Distinct colours that read well on OSM tiles; years cycle through them.
const YEAR_COLORS = [
    "#e6194b", "#3cb44b", "#4363d8", "#f58231", "#911eb4",
    "#008080", "#f032e6", "#9a6324", "#800000", "#000075",
];

export default class extends Controller {
    static get targets() {
        return ["map", "entry", "swatch"]
    }

    colorFor(year) {
        return this.yearColors[year] || YEAR_COLORS[0];
    }

    connect() {
        // Assign colours in the order years are listed so a single day never repeats one.
        this.yearColors = {};
        this.swatchTargets.forEach((swatch, index) => {
            this.yearColors[swatch.dataset.year] = YEAR_COLORS[index % YEAR_COLORS.length];
        });
        this.swatchTargets.forEach(swatch => {
            swatch.style.backgroundColor = this.colorFor(swatch.dataset.year);
        });

        const map = L.map(this.mapTarget.id, { zoomSnap: 0.1 });
        this.map = map;
        // The site sends Referrer-Policy: same-origin, which strips the Referer that
        // OSM's tile usage policy requires, so opt the tile requests back in.
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            referrerPolicy: 'strict-origin-when-cross-origin',
        }).addTo(map);

        const bounds = new L.LatLngBounds();
        const pointsByYear = {};

        this.entryTargets.forEach(entry => {
            const lat = entry.dataset.lat;
            const lon = entry.dataset.lon;
            if (!lat || !lon) {
                return;
            }
            const year = entry.dataset.year;
            const color = this.colorFor(year);
            const marker = L.circleMarker([lat, lon], {
                radius: 7,
                color: color,
                fillColor: color,
                fillOpacity: 0.8,
                weight: 2,
            });
            const popup = document.createElement("p");
            popup.textContent = `${entry.dataset.name} (${year})`;
            marker.bindPopup(popup);
            marker.on({
                mouseover: function () { this.openPopup() },
                mouseout: function () { this.closePopup() },
                click: function () { window.location.href = entry.dataset.bookmark },
            });
            entry.addEventListener("mouseenter", () => marker.openPopup());
            entry.addEventListener("mouseleave", () => marker.closePopup());
            marker.addTo(map);
            bounds.extend(marker.getLatLng());
            (pointsByYear[year] = pointsByYear[year] || []).push(marker.getLatLng());
        });

        // Join each year's checkins in time order so a day out reads as a route.
        Object.entries(pointsByYear).forEach(([year, points]) => {
            if (points.length > 1) {
                L.polyline(points, {
                    color: this.colorFor(year),
                    weight: 3,
                    opacity: 0.6,
                    dashArray: "4 6",
                }).addTo(map);
            }
        });

        if (bounds.isValid()) {
            map.fitBounds(bounds, { padding: [30, 30], maxZoom: 15 });
        } else {
            map.setView([35.6812, 139.7671], 4);
        }
    }

    disconnect() {
        if (this.map) {
            this.map.remove();
        }
    }
}
