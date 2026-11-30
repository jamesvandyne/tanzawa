import { Controller } from "@hotwired/stimulus"
import L from 'leaflet';

// Photos closer together than this many pixels at the current zoom are grouped.
const CELL_SIZE = 56;
const PIN_SIZE = 48;
const MAX_ZOOM = 18;

export default class extends Controller {
    static get targets() {
        return ["map", "photo"]
    }

    connect() {
        // Targets are rendered newest first, so the first photo in a group is its newest.
        this.photos = this.photoTargets
            .filter(el => el.dataset.lat && el.dataset.lon)
            .map(el => ({
                latLng: L.latLng(parseFloat(el.dataset.lat), parseFloat(el.dataset.lon)),
                thumbnail: el.dataset.thumbnail,
                post: el.dataset.post,
                caption: el.dataset.caption,
                date: el.dataset.date,
            }));

        const map = L.map(this.mapTarget.id, { zoomSnap: 0.1, maxZoom: MAX_ZOOM });
        this.map = map;
        // The site sends Referrer-Policy: same-origin, which strips the Referer that
        // OSM's tile usage policy requires, so opt the tile requests back in.
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            attribution: '&copy; OpenStreetMap contributors',
            referrerPolicy: 'strict-origin-when-cross-origin',
            maxZoom: MAX_ZOOM,
        }).addTo(map);
        this.layer = L.layerGroup().addTo(map);

        if (this.photos.length) {
            map.fitBounds(L.latLngBounds(this.photos.map(p => p.latLng)), { padding: [40, 40], maxZoom: 15 });
        } else {
            map.setView([20, 0], 2);
        }
        map.on("zoomend", () => this.render());
        this.render();
    }

    disconnect() {
        if (this.map) {
            this.map.remove();
        }
    }

    render() {
        const zoom = Math.round(this.map.getZoom());
        const cells = new Map();
        this.photos.forEach(photo => {
            const point = this.map.project(photo.latLng, zoom);
            const key = `${Math.floor(point.x / CELL_SIZE)}:${Math.floor(point.y / CELL_SIZE)}`;
            if (!cells.has(key)) {
                cells.set(key, []);
            }
            cells.get(key).push(photo);
        });

        this.layer.clearLayers();
        cells.forEach(group => this.layer.addLayer(this.markerFor(group)));
    }

    markerFor(group) {
        const lat = group.reduce((sum, p) => sum + p.latLng.lat, 0) / group.length;
        const lng = group.reduce((sum, p) => sum + p.latLng.lng, 0) / group.length;
        const marker = L.marker([lat, lng], {
            icon: L.divIcon({
                className: "",
                html: this.pinElement(group),
                iconSize: [PIN_SIZE, PIN_SIZE],
                iconAnchor: [PIN_SIZE / 2, PIN_SIZE / 2],
            }),
            title: group.length > 1 ? `${group.length} photos` : group[0].caption,
        });

        if (group.length === 1) {
            marker.bindPopup(() => this.photoPopup(group[0]), { maxWidth: 280 });
            return marker;
        }

        const bounds = L.latLngBounds(group.map(p => p.latLng));
        const canSplit = !bounds.getNorthEast().equals(bounds.getSouthWest())
            && this.map.getZoom() < MAX_ZOOM;
        if (canSplit) {
            marker.on("click", () => this.map.fitBounds(bounds, { padding: [60, 60] }));
        } else {
            // Photos from the same post share one location, so zooming can't separate them.
            marker.bindPopup(() => this.groupPopup(group), { maxWidth: 300 });
        }
        return marker;
    }

    pinElement(group) {
        const pin = document.createElement("div");
        pin.className = "relative w-12 h-12 rounded-full border-2 border-white shadow-md bg-secondary-600 cursor-pointer";
        const img = document.createElement("img");
        img.src = group[0].thumbnail;
        img.alt = "";
        img.loading = "lazy";
        img.className = "w-full h-full rounded-full object-cover";
        pin.appendChild(img);
        if (group.length > 1) {
            const badge = document.createElement("span");
            badge.className = "absolute -top-1 -right-1 min-w-5 rounded-full bg-secondary px-1 text-center text-xs leading-5 text-white";
            badge.textContent = group.length > 99 ? "99+" : String(group.length);
            pin.appendChild(badge);
        }
        return pin;
    }

    photoPopup(photo) {
        const container = document.createElement("div");
        // Leaflet measures popups before their images load, so give them fixed sizes.
        container.className = "w-64";
        const link = document.createElement("a");
        link.href = photo.post;
        const img = document.createElement("img");
        img.src = photo.thumbnail.replace("s=128", "s=512");
        img.alt = photo.caption;
        img.className = "w-full h-48 object-cover rounded";
        link.appendChild(img);
        container.appendChild(link);
        container.appendChild(this.captionElement(photo));
        return container;
    }

    groupPopup(group) {
        const container = document.createElement("div");
        container.className = "w-64";
        const grid = document.createElement("div");
        grid.className = "grid grid-cols-3 gap-1 max-h-64 overflow-y-auto";
        group.forEach(photo => {
            const link = document.createElement("a");
            link.href = photo.post;
            link.title = `${photo.caption} · ${photo.date}`;
            const img = document.createElement("img");
            img.src = photo.thumbnail;
            img.alt = photo.caption;
            img.loading = "lazy";
            img.className = "w-full aspect-square object-cover rounded";
            link.appendChild(img);
            grid.appendChild(link);
        });
        container.appendChild(grid);
        // A caption only makes sense when every photo belongs to the same post.
        if (group.every(photo => photo.post === group[0].post)) {
            container.appendChild(this.captionElement(group[0]));
        }
        return container;
    }

    captionElement(photo) {
        const caption = document.createElement("p");
        caption.className = "mt-1 mb-0";
        const name = document.createElement("a");
        name.href = photo.post;
        name.textContent = photo.caption;
        const date = document.createElement("span");
        date.className = "block text-xs text-secondary";
        date.textContent = photo.date;
        caption.appendChild(name);
        caption.appendChild(date);
        return caption;
    }
}
