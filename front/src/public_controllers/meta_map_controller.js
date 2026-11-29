import { Controller } from "@hotwired/stimulus"
import L from 'leaflet';

const MIN_ZOOM = 4;
const MAX_ZOOM = 14;
const MIN_RADIUS = 10;
const MAX_RADIUS = 30;
// Zoom stops used when clicking/tapping (no hover on touch devices).
const CLICK_STOPS = [MIN_ZOOM, 8, MAX_ZOOM];
// Fraction of the remaining distance to the target zoom covered each frame.
const EASING = 0.15;
const TILE_URL = 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png';
const TILE_REFERRER_POLICY = 'strict-origin-when-cross-origin';
const TILE_SIZE = 256;

export default class extends Controller {
    static get targets() {
        return ["map", "summary"]
    }

    connect() {
        const defaultLat = this.mapTarget.dataset.defaultLat;
        const defaultLon = this.mapTarget.dataset.defaultLon;
        this.latlng = L.latLng(defaultLat, defaultLon);
        const osm = this.osm = L.tileLayer(TILE_URL,
            {
                      minZoom: 0,
                      maxZoom: 20,
                      attribution: '&copy; OpenStreetMap contributors',
                      referrerPolicy: TILE_REFERRER_POLICY});
        this.map = L.map(
            this.mapTarget.id,
            {
                zoomControl: false,
                dragging: false,
                doubleClickZoom: false,
                scrollWheelZoom: false,
                zoomAnimation: false,
                boxZoom: false,
                fadeAnimation: true,
                zoomSnap: 0,
            }
            ).setView(this.latlng, MIN_ZOOM);
        this.address = {
            'locality': this.mapTarget.dataset.locality,
            'region': this.mapTarget.dataset.region,
            'country': this.mapTarget.dataset.country,
        };
        // An HTML marker rather than an SVG circleMarker: markers reposition on
        // every 'zoom' event, while SVG paths only re-project on 'zoomend' and
        // would drift/scale during the per-frame zoom below.
        this.marker = L.marker(this.latlng, {
            interactive: false,
            keyboard: false,
            icon: L.divIcon({className: '', iconSize: null}),
        });

        osm.addTo(this.map);
        this.marker.addTo(this.map);
        Object.assign(this.marker.getElement().style, {
            boxSizing: 'border-box',
            borderRadius: '50%',
            border: `3px solid ${this.color}`,
            backgroundColor: this.fillColor + '80', // 50% opacity
        });
        this.setRadius(MIN_RADIUS);
        // Once the visible tiles are in, warm the browser cache with every
        // zoom level we can reach so zooming in never shows blank tiles.
        osm.once('load', () => this.prefetchTiles());

        this.currentZoom = MIN_ZOOM;
        this.targetZoom = MIN_ZOOM;
        this.frame = null;

        // setup event handlers
        this.map.on('mousemove', event => this.mouseMoved(event));
        this.map.on('click', event => this.mapClicked(event));
        this.mapTarget.addEventListener('mouseleave', () => this.setTarget(MIN_ZOOM));
    }

    disconnect() {
        if(this.frame) {
            cancelAnimationFrame(this.frame);
        }
        this.map.remove();
    }

    mouseMoved(event) {
        // The marker stays pinned to the same screen position while zooming,
        // so measure how far the cursor is from it in container pixels.
        const markerPoint = this.map.latLngToContainerPoint(this.latlng);
        const distance = markerPoint.distanceTo(event.containerPoint);
        const t = 1 - Math.min(distance / this.maxDistance(markerPoint), 1);
        // Ease-in so most of the zooming happens close to the marker.
        this.setTarget(MIN_ZOOM + t * t * (MAX_ZOOM - MIN_ZOOM));
    }

    mapClicked(event) {
        const next = CLICK_STOPS.find(zoom => zoom > this.targetZoom + 0.5);
        this.setTarget(next === undefined ? MIN_ZOOM : next);
    }

    maxDistance(markerPoint) {
        // Distance from the marker to the farthest corner of the map,
        // so the whole map area contributes to the zoom gradient.
        const size = this.map.getSize();
        const dx = Math.max(markerPoint.x, size.x - markerPoint.x);
        const dy = Math.max(markerPoint.y, size.y - markerPoint.y);
        return Math.max(Math.sqrt(dx * dx + dy * dy), 1);
    }

    setTarget(zoom) {
        this.targetZoom = zoom;
        if(!this.frame) {
            this.frame = requestAnimationFrame(() => this.step());
        }
    }

    step() {
        const delta = this.targetZoom - this.currentZoom;
        const done = Math.abs(delta) < 0.01;
        if(done) {
            this.currentZoom = this.targetZoom;
            this.frame = null;
        } else {
            this.currentZoom += delta * EASING;
            this.frame = requestAnimationFrame(() => this.step());
        }
        // Move the map the same way Leaflet's own flyTo does on each frame.
        // The public setView/setZoom (without animation) reset the view, which
        // makes the tile layer throw away every tile and flash gray. The
        // {flyTo: true} flag tells the tile layer to keep the old zoom level's
        // tiles on screen until the new ones have loaded.
        this.map._move(this.latlng, this.currentZoom, {flyTo: true});
        if(done) {
            // Lets the tile layer prune tiles from levels we've left.
            this.map._moveEnd(true);
        }
        const t = (this.currentZoom - MIN_ZOOM) / (MAX_ZOOM - MIN_ZOOM);
        this.setRadius(MIN_RADIUS + t * (MAX_RADIUS - MIN_RADIUS));
    }

    setRadius(radius) {
        const size = `${radius * 2}px`;
        const offset = `${-radius}px`;
        Object.assign(this.marker.getElement().style, {
            width: size, height: size, marginLeft: offset, marginTop: offset,
        });
    }

    prefetchTiles() {
        // At a fractional zoom Leaflet shows tiles from the nearest whole level,
        // scaled up to ~1.4x, so cover a bit more than the map's size.
        const half = this.map.getSize().multiplyBy(0.75);
        const subdomains = this.osm.options.subdomains;
        this.prefetched = [];
        for(let z = MIN_ZOOM; z <= MAX_ZOOM; z++) {
            const center = this.map.project(this.latlng, z);
            const min = center.subtract(half).divideBy(TILE_SIZE).floor();
            const max = center.add(half).divideBy(TILE_SIZE).floor();
            for(let x = min.x; x <= max.x; x++) {
                for(let y = min.y; y <= max.y; y++) {
                    const img = new Image();
                    // Send the same Referer as the tile layer (OSM's tile policy requires one).
                    img.referrerPolicy = TILE_REFERRER_POLICY;
                    // Same subdomain choice as Leaflet so the URLs match the cache.
                    const s = subdomains[Math.abs(x + y) % subdomains.length];
                    img.src = L.Util.template(TILE_URL, {s, x, y, z});
                    this.prefetched.push(img);
                }
            }
        }
    }

    get color() {
        // bianca-500
        return "#fbf7ef";
    }

    get fillColor() {
        // bianca-900
        return "#7b7975";
    }

}
