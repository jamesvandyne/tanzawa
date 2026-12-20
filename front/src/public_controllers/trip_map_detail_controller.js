import { Controller } from "@hotwired/stimulus"
import L from 'leaflet';

// Zoom used when the map follows the active post.
const ACTIVE_ZOOM = 12;
// Opacity of pins that are not the active post.
const INACTIVE_OPACITY = 0.5;
// Every post reserves a transparent left border; the active one colours it in,
// so the text doesn't move when a post becomes active.
const ACTIVE_BORDER_CLASS = "border-l-secondary-800";
const INACTIVE_BORDER_CLASS = "border-l-transparent";

export default class extends Controller {
    static get targets() {
        return ["map", "entry", "list"]
    }

    connect() {
        if(this.mapTarget.dataset.showMap === "False") {
            return;
        }

const osm = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
            {
                  minZoom: 0,
                  maxZoom: 15,
                  attribution: '&copy; OpenStreetMap contributors',
                  referrerPolicy: 'strict-origin-when-cross-origin'
            });
        const bounds = new L.LatLngBounds();
        this.map = L.map(this.mapTarget.id);
        this.markersByEntry = new Map();
        this.activeEntry = null;

        const map = this.map;
        var hasMarker = false;
        const start = new L.LatLng(this.mapTarget.dataset.startLat, this.mapTarget.dataset.startLon);
        const pointList = [start];
        bounds.extend(start);
        this.entryTargets.forEach(entry => {
            const lat = entry.dataset.lat;
            const lon = entry.dataset.lon;
            if (lat && lon) {
                const marker = L.marker([lat, lon]).addTo(map);
                marker.bindPopup(entry.querySelector(".p-name").textContent);
                marker.on({
                    mouseover: function () {
                        this.openPopup()
                    },
                    mouseout: function () {
                        this.closePopup()
                    },
                    click: () => {
                        this.scrollToEntry(entry);
                    }
                });
                this.markersByEntry.set(entry, marker);
                pointList.push(marker.getLatLng());
                bounds.extend(marker.getLatLng());
                hasMarker = true;
            }
        });

        const firstpolyline = new L.Polyline(pointList, {
            color: 'red',
            weight: 3,
            opacity: 0.5,
            smoothFactor: 1,
            lineCap: 'round'
        });
        firstpolyline.addTo(this.map);
        map.fitBounds(bounds);
        // // setup base layer
        osm.addTo(this.map);
        if (hasMarker) {
            map.fitBounds(bounds);
            this.observeEntries();
        }
    }

    disconnect() {
        if (this.observer) {
            this.observer.disconnect();
        }
        if (this.map) {
            this.map.remove();
        }
    }

    // Watch a thin band across the middle of the post list. The post crossing
    // that band becomes the active one, so only one post can be active at a time.
    observeEntries() {
        const root = this.hasListTarget && this.listTarget.scrollHeight > this.listTarget.clientHeight
            ? this.listTarget
            : null;
        if (root) {
            // Let the last posts scroll up far enough to reach the middle band.
            root.style.paddingBottom = "45vh";
        }
        this.observer = new IntersectionObserver(entries => {
            entries.forEach(observed => {
                if (observed.isIntersecting) {
                    this.activate(observed.target);
                }
            });
        }, {root: root, rootMargin: "-45% 0px -45% 0px", threshold: 0});
        this.markersByEntry.forEach((marker, entry) => this.observer.observe(entry));
    }

    activate(entry) {
        if (entry === this.activeEntry) {
            return;
        }
        const marker = this.markersByEntry.get(entry);
        if (!marker) {
            return;
        }
        if (this.activeEntry) {
            this.activeEntry.classList.replace(ACTIVE_BORDER_CLASS, INACTIVE_BORDER_CLASS);
        }
        entry.classList.replace(INACTIVE_BORDER_CLASS, ACTIVE_BORDER_CLASS);
        this.activeEntry = entry;
        this.markersByEntry.forEach(other => {
            other.setOpacity(other === marker ? 1 : INACTIVE_OPACITY);
            other.setZIndexOffset(other === marker ? 1000 : 0);
        });
        const zoom = Math.max(this.map.getZoom(), ACTIVE_ZOOM);
        if (this.prefersReducedMotion()) {
            this.map.setView(marker.getLatLng(), zoom);
        } else {
            this.map.flyTo(marker.getLatLng(), zoom, {duration: 1.2});
        }
    }

    scrollToEntry(entry) {
        const behavior = this.prefersReducedMotion() ? "auto" : "smooth";
        entry.scrollIntoView({behavior: behavior, block: "center"});
        this.activate(entry);
    }

    prefersReducedMotion() {
        return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }
}
