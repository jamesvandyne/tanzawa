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
// Dash units for the travelled route. The SVG path's pathLength is set to this,
// so dash offsets are a fraction of the route whatever the zoom level.
const ROUTE_LENGTH = 1000;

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
        this.pointIndexByEntry = new Map();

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
                this.pointIndexByEntry.set(entry, pointList.length);
                pointList.push(marker.getLatLng());
                bounds.extend(marker.getLatLng());
                hasMarker = true;
            }
        });

        // The whole route, faded. The travelled part is drawn over it.
        const firstpolyline = new L.Polyline(pointList, {
            color: 'red',
            weight: 3,
            opacity: 0.2,
            smoothFactor: 1,
            lineCap: 'round'
        });
        firstpolyline.addTo(this.map);
        map.fitBounds(bounds);
        this.addTravelledRoute(pointList);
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

    // Draw the route a second time, dashed so that only the part up to the active
    // post shows. noClip keeps Leaflet from cutting the path to the view, which
    // would change its length; smoothFactor 0 keeps every point.
    addTravelledRoute(pointList) {
        this.travelledRoute = new L.Polyline(pointList, {
            color: 'red',
            weight: 3,
            opacity: 0.8,
            smoothFactor: 0,
            noClip: true,
            lineCap: 'round',
            interactive: false
        }).addTo(this.map);
        const path = this.travelledRoute.getElement();
        if (!path) {
            return;
        }
        path.setAttribute("pathLength", ROUTE_LENGTH);
        path.style.strokeDasharray = `${ROUTE_LENGTH} ${ROUTE_LENGTH}`;
        path.style.strokeDashoffset = ROUTE_LENGTH;
        this.routeFractions = this.cumulativeFractions(pointList);
        this.routeFraction = 0;
        this.map.on("move", () => this.followCamera());
        this.map.on("moveend", () => this.finishRoute());
    }

    // How far along the route each point is, from 0 to 1. Measured in projected
    // map units, because that's what the SVG path's length is made of.
    cumulativeFractions(pointList) {
        const projected = pointList.map(latLng => this.map.project(latLng, 0));
        const distances = [0];
        for (let i = 1; i < projected.length; i++) {
            distances.push(distances[i - 1] + projected[i].distanceTo(projected[i - 1]));
        }
        const total = distances[distances.length - 1];
        return distances.map(distance => total ? distance / total : 0);
    }

    // Start drawing the route towards the entry's point. The line is drawn as the
    // camera flies (see followCamera), so the two arrive together.
    showTravelledRoute(entry) {
        if (!this.routeFractions) {
            return;
        }
        const target = this.markersByEntry.get(entry).getLatLng();
        this.routeAnimation = {
            from: this.routeFraction,
            to: this.routeFractions[this.pointIndexByEntry.get(entry)],
            target: this.map.project(target, 0),
            startDistance: this.map.project(this.map.getCenter(), 0).distanceTo(this.map.project(target, 0))
        };
        if (this.prefersReducedMotion() || this.routeAnimation.startDistance === 0) {
            this.finishRoute();
        }
    }

    // Draw as much of the line as the camera has covered on its way to the target.
    followCamera() {
        const animation = this.routeAnimation;
        if (!animation) {
            return;
        }
        const remaining = this.map.project(this.map.getCenter(), 0).distanceTo(animation.target);
        const progress = Math.min(Math.max(1 - remaining / animation.startDistance, 0), 1);
        this.setRouteFraction(animation.from + (animation.to - animation.from) * progress);
        // Leaflet only re-projects and redraws vector layers when a move ends, so
        // during a long flight the route slides out of the drawn area and
        // disappears. Re-project and redraw them every frame. _reset is private,
        // but stable across Leaflet 1.x.
        const renderer = this.travelledRoute.options.renderer || this.map.getRenderer(this.travelledRoute);
        renderer._reset();
    }

    finishRoute() {
        if (!this.routeAnimation) {
            return;
        }
        this.setRouteFraction(this.routeAnimation.to);
        this.routeAnimation = null;
    }

    setRouteFraction(fraction) {
        const path = this.travelledRoute.getElement();
        this.routeFraction = fraction;
        if (path) {
            path.style.strokeDashoffset = ROUTE_LENGTH * (1 - fraction);
        }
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
        this.showTravelledRoute(entry);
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
