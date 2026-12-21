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
// Moves longer than this follow the route instead of flying straight, so the
// camera stays on the line when it curves (long-haul flights).
const LONG_MOVE_KM = 300;
// How long a long move takes: MIN at LONG_MOVE_KM, plus PER_TENFOLD for each
// tenfold increase in distance, up to MAX. Haneda → Heathrow (~9,500km) is ~4s.
const MIN_LONG_MOVE_SECONDS = 1.8;
const LONG_MOVE_SECONDS_PER_TENFOLD = 1.5;
const MAX_LONG_MOVE_SECONDS = 5;
// Moves that include a flight zoom out to show the whole flight, draw the line
// across it, then zoom in on the arrival. Drawing takes MIN at LONG_MOVE_KM,
// plus PER_TENFOLD for each tenfold increase in distance, up to MAX.
const FLIGHT_ZOOM_SECONDS = 1.2;
const MIN_FLIGHT_DRAW_SECONDS = 1.2;
const FLIGHT_DRAW_SECONDS_PER_TENFOLD = 0.8;
const MAX_FLIGHT_DRAW_SECONDS = 3;

const smoothstep = t => t * t * (3 - 2 * t);
// Posts between two airports count as made in flight (e.g. a note over in-flight
// Wi-Fi) if they're within this far of the flight's great circle.
const IN_FLIGHT_MAX_OFF_ARC_KM = 150;
const EARTH_RADIUS_KM = 6371;

const toRadians = degrees => degrees * Math.PI / 180;

// The angle between two places, seen from the centre of the earth, in radians.
function angularDistance(from, to) {
    const lat1 = toRadians(from.lat), lat2 = toRadians(to.lat);
    return 2 * Math.asin(Math.sqrt(
        Math.sin((lat2 - lat1) / 2) ** 2 +
        Math.cos(lat1) * Math.cos(lat2) * Math.sin(toRadians(to.lng - from.lng) / 2) ** 2
    ));
}

function initialBearing(from, to) {
    const lat1 = toRadians(from.lat), lat2 = toRadians(to.lat), deltaLng = toRadians(to.lng - from.lng);
    return Math.atan2(
        Math.sin(deltaLng) * Math.cos(lat2),
        Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(deltaLng)
    );
}

// Whether a place lies along the great circle between two others: within
// maxOffArcKm of it, and between its ends rather than beyond them.
function isAlongGreatCircle(from, to, place, maxOffArcKm) {
    const toPlace = angularDistance(from, place);
    const bearingDifference = initialBearing(from, place) - initialBearing(from, to);
    const crossTrack = Math.asin(Math.sin(toPlace) * Math.sin(bearingDifference));
    if (Math.abs(crossTrack) * EARTH_RADIUS_KM > maxOffArcKm) {
        return false;
    }
    const alongTrack = Math.acos(Math.min(1, Math.cos(toPlace) / Math.cos(crossTrack)));
    return Math.cos(bearingDifference) >= 0 && alongTrack <= angularDistance(from, to);
}

function nearestPointIndex(points, place) {
    let nearest = 0;
    points.forEach((point, i) => {
        if (angularDistance(point, place) < angularDistance(points[nearest], place)) {
            nearest = i;
        }
    });
    return nearest;
}

// Points along the great circle from one place to another, excluding the start.
// One point per degree of arc, so long-haul flights curve smoothly.
function greatCircle(from, to) {
    const toDegrees = radians => radians * 180 / Math.PI;
    const lat1 = toRadians(from.lat), lng1 = toRadians(from.lng);
    const lat2 = toRadians(to.lat), lng2 = toRadians(to.lng);
    const angle = 2 * Math.asin(Math.sqrt(
        Math.sin((lat2 - lat1) / 2) ** 2 + Math.cos(lat1) * Math.cos(lat2) * Math.sin((lng2 - lng1) / 2) ** 2
    ));
    if (angle === 0) {
        return [to];
    }
    const segments = Math.max(2, Math.ceil(toDegrees(angle)));
    const points = [];
    for (let i = 1; i <= segments; i++) {
        const fraction = i / segments;
        const a = Math.sin((1 - fraction) * angle) / Math.sin(angle);
        const b = Math.sin(fraction * angle) / Math.sin(angle);
        const x = a * Math.cos(lat1) * Math.cos(lng1) + b * Math.cos(lat2) * Math.cos(lng2);
        const y = a * Math.cos(lat1) * Math.sin(lng1) + b * Math.cos(lat2) * Math.sin(lng2);
        const z = a * Math.sin(lat1) + b * Math.sin(lat2);
        points.push(L.latLng(toDegrees(Math.atan2(z, Math.sqrt(x * x + y * y))), toDegrees(Math.atan2(y, x))));
    }
    return points;
}

// Shift longitudes by 360° where needed so no step is more than 180°, so a
// route that crosses the date line goes the short way instead of round the world.
function unwrapLongitudes(points) {
    return points.reduce((route, point) => {
        let lng = point.lng;
        if (route.length) {
            const previous = route[route.length - 1].lng;
            while (lng - previous > 180) lng -= 360;
            while (lng - previous < -180) lng += 360;
        }
        route.push(L.latLng(point.lat, lng));
        return route;
    }, []);
}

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
        const stops = [{latLng: start, entry: null, airport: null}];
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
                stops.push({latLng: marker.getLatLng(), entry: entry, airport: entry.dataset.airport || null});
                bounds.extend(marker.getLatLng());
                hasMarker = true;
            }
        });

        const pointList = this.buildRoute(stops);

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

    // The points of the route through every stop, with flights drawn along the
    // great circle. Records which point each post is at in pointIndexByEntry.
    buildRoute(stops) {
        const route = [stops[0].latLng];
        // [departure, arrival] point indexes of each flight in the route.
        this.flightRanges = [];
        let i = 1;
        while (i < stops.length) {
            const arrival = this.findFlightArrival(stops, i);
            if (arrival === null) {
                route.push(stops[i].latLng);
                this.pointIndexByEntry.set(stops[i].entry, route.length - 1);
                i++;
                continue;
            }
            const arc = greatCircle(stops[i - 1].latLng, stops[arrival].latLng);
            // Posts made in flight sit at the nearest point on the arc.
            for (let k = i; k < arrival; k++) {
                this.pointIndexByEntry.set(stops[k].entry, route.length + nearestPointIndex(arc, stops[k].latLng));
            }
            const departureIndex = route.length - 1;
            route.push(...arc);
            this.flightRanges.push([departureIndex, route.length - 1]);
            this.pointIndexByEntry.set(stops[arrival].entry, route.length - 1);
            i = arrival + 1;
        }
        return unwrapLongitudes(route);
    }

    // If the stop before stops[i] is at an airport and the next airport stop is a
    // different one, that's a flight: return the arrival's index. Stops in
    // between must lie along the flight's great circle, as if posted in flight.
    // Otherwise (no flight, or a trip over land between airports) return null.
    findFlightArrival(stops, i) {
        const departure = stops[i - 1];
        if (!departure.airport) {
            return null;
        }
        let arrival = i;
        while (arrival < stops.length && !stops[arrival].airport) {
            arrival++;
        }
        if (arrival === stops.length || stops[arrival].airport === departure.airport) {
            return null;
        }
        for (let k = i; k < arrival; k++) {
            if (!isAlongGreatCircle(departure.latLng, stops[arrival].latLng, stops[k].latLng, IN_FLIGHT_MAX_OFF_ARC_KM)) {
                return null;
            }
        }
        return arrival;
    }

    disconnect() {
        if (this.observer) {
            this.observer.disconnect();
        }
        if (this.leadIn) {
            window.removeEventListener("resize", this.sizeLeadIn);
            this.leadIn.remove();
        }
        if (this.map) {
            this.stopTravelling();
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
            this.addLeadIn(root);
        }
        // Show the whole trip until the visitor scrolls: the post that happens to
        // be in the band on load isn't activated until then.
        this.hasScrolled = false;
        this.entryInBand = null;
        this.observer = new IntersectionObserver(entries => {
            entries.forEach(observed => {
                if (observed.isIntersecting) {
                    this.entryInBand = observed.target;
                    if (this.hasScrolled) {
                        this.activate(observed.target);
                    }
                }
            });
        }, {root: root, rootMargin: "-45% 0px -45% 0px", threshold: 0});
        this.markersByEntry.forEach((marker, entry) => this.observer.observe(entry));
        (root || window).addEventListener("scroll", () => {
            this.hasScrolled = true;
            if (this.entryInBand) {
                this.activate(this.entryInBand);
            }
        }, {once: true, passive: true});
    }

    // Put space above the first post, so it starts below the middle band and
    // scrolling brings each post into the band in turn. Without it, the posts
    // that fit above the middle on load could never become active.
    addLeadIn(root) {
        const first = this.entryTargets[0];
        this.leadIn = document.createElement("p");
        this.leadIn.className = "help-text ml-2 md:ml-0";
        this.leadIn.textContent = "Scroll to follow the trip";
        first.parentElement.before(this.leadIn);
        this.sizeLeadIn = () => {
            this.leadIn.style.paddingBottom = "0px";
            const firstTop = first.getBoundingClientRect().top - root.getBoundingClientRect().top + root.scrollTop;
            this.leadIn.style.paddingBottom = `${Math.max(0, root.clientHeight * 0.55 - firstTop + 16)}px`;
        };
        this.sizeLeadIn();
        window.addEventListener("resize", this.sizeLeadIn);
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
        // Let the visitor take over the map mid-move.
        L.DomEvent.on(this.map.getContainer(), "mousedown touchstart wheel", () => this.stopTravelling());
    }

    // How far along the route each point is, from 0 to 1. Measured in projected
    // map units, because that's what the SVG path's length is made of.
    cumulativeFractions(pointList) {
        const projected = pointList.map(latLng => this.map.project(latLng, 0));
        this.routeProjected = projected;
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
        if (this.flightTravel) {
            this.redrawVectorLayers();
        }
        const animation = this.routeAnimation;
        if (!animation) {
            return;
        }
        const remaining = this.map.project(this.map.getCenter(), 0).distanceTo(animation.target);
        const progress = Math.min(Math.max(1 - remaining / animation.startDistance, 0), 1);
        this.setRouteFraction(animation.from + (animation.to - animation.from) * progress);
        this.redrawVectorLayers();
    }

    // Leaflet only re-projects and redraws vector layers when a move ends, so
    // during a long flight the route slides out of the drawn area and
    // disappears. Call this every frame of a move. _reset is private, but stable
    // across Leaflet 1.x.
    redrawVectorLayers() {
        const renderer = this.travelledRoute.options.renderer || this.map.getRenderer(this.travelledRoute);
        renderer._reset();
    }

    // The place a given fraction of the way along the route.
    pointAtFraction(fraction) {
        const fractions = this.routeFractions;
        const points = this.routeProjected;
        if (points.length === 1) {
            return this.map.unproject(points[0], 0);
        }
        let i = 1;
        while (i < fractions.length - 1 && fractions[i] < fraction) {
            i++;
        }
        const span = fractions[i] - fractions[i - 1];
        const along = span ? (fraction - fractions[i - 1]) / span : 1;
        return this.map.unproject(points[i - 1].add(points[i].subtract(points[i - 1]).multiplyBy(along)), 0);
    }

    // Move the camera along the route to the entry's point, zooming out on the
    // way, with the line drawn to the centre of the map. Leaflet's flyTo goes in
    // a straight line, which leaves the camera behind when the route curves.
    // This drives the map the way flyTo does internally (_moveStart, _move,
    // _moveEnd: private, but stable across Leaflet 1.x).
    travelAlongRoute(entry, zoom) {
        const from = this.routeFraction;
        const to = this.routeFractions[this.pointIndexByEntry.get(entry)];
        const target = this.markersByEntry.get(entry).getLatLng();
        // How far the camera starts from the route (e.g. after the visitor has
        // panned). It's faded out early in the move, so the camera joins the route.
        const startOffset = this.map.project(this.map.getCenter(), 0)
            .subtract(this.map.project(this.pointAtFraction(from), 0));
        const startZoom = this.map.getZoom();

        // Zoom out far enough to see the stretch of route being travelled.
        const low = Math.min(from, to), high = Math.max(from, to);
        const bounds = L.latLngBounds([this.pointAtFraction(low), this.pointAtFraction(high)]);
        this.routeFractions.forEach((fraction, i) => {
            if (fraction > low && fraction < high) {
                bounds.extend(this.map.unproject(this.routeProjected[i], 0));
            }
        });
        const midZoom = Math.min(startZoom, zoom, this.map.getBoundsZoom(bounds, false, L.point(40, 40)));

        const km = this.map.distance(this.map.getCenter(), target) / 1000;
        const seconds = Math.min(
            MAX_LONG_MOVE_SECONDS,
            MIN_LONG_MOVE_SECONDS + LONG_MOVE_SECONDS_PER_TENFOLD * Math.log10(km / LONG_MOVE_KM)
        );

        this.map.stop();
        this.routeAnimation = null;
        this.map._moveStart(true, false);
        const started = performance.now();
        const frame = now => {
            const t = Math.min((now - started) / (seconds * 1000), 1);
            const fraction = from + (to - from) * smoothstep(t);
            const centre = this.map.project(this.pointAtFraction(fraction), 0)
                .add(startOffset.multiplyBy(1 - smoothstep(Math.min(t / 0.3, 1))));
            const frameZoom = t < 0.5
                ? startZoom + (midZoom - startZoom) * smoothstep(t * 2)
                : midZoom + (zoom - midZoom) * smoothstep(t * 2 - 1);
            this.setRouteFraction(fraction);
            this.map._move(this.map.unproject(centre, 0), frameZoom);
            this.redrawVectorLayers();
            if (t < 1) {
                this.travelFrame = requestAnimationFrame(frame);
            } else {
                this.travelFrame = null;
                this.map._moveEnd(true);
            }
        };
        this.travelFrame = requestAnimationFrame(frame);
    }

    // Whether the stretch of route between two fractions includes a flight.
    includesFlight(fromFraction, toFraction) {
        const low = Math.min(fromFraction, toFraction), high = Math.max(fromFraction, toFraction);
        return this.flightRanges.some(([departure, arrival]) =>
            this.routeFractions[departure] < high && this.routeFractions[arrival] > low
        );
    }

    // Zoom out to show the whole stretch of route, draw the line across it while
    // the map holds still, then zoom in on the entry's point.
    flyOverFlight(entry, zoom) {
        const from = this.routeFraction;
        const to = this.routeFractions[this.pointIndexByEntry.get(entry)];
        const target = this.markersByEntry.get(entry).getLatLng();
        const low = Math.min(from, to), high = Math.max(from, to);
        const bounds = L.latLngBounds([this.pointAtFraction(low), this.pointAtFraction(high)]);
        this.routeFractions.forEach((fraction, i) => {
            if (fraction > low && fraction < high) {
                bounds.extend(this.map.unproject(this.routeProjected[i], 0));
            }
        });
        const km = this.map.distance(this.pointAtFraction(from), target) / 1000;
        const drawSeconds = Math.min(
            MAX_FLIGHT_DRAW_SECONDS,
            Math.max(MIN_FLIGHT_DRAW_SECONDS, MIN_FLIGHT_DRAW_SECONDS + FLIGHT_DRAW_SECONDS_PER_TENFOLD * Math.log10(km / LONG_MOVE_KM))
        );

        // Each phase checks it's still the current flight, in case the visitor
        // moved on or grabbed the map.
        const flight = {entry: entry};
        this.flightTravel = flight;
        this.routeAnimation = null;
        const current = () => this.flightTravel === flight;

        const zoomIn = () => {
            if (!current()) {
                return;
            }
            this.map.once("moveend", () => {
                if (current()) {
                    this.flightTravel = null;
                    const next = this.pendingEntry;
                    this.pendingEntry = null;
                    if (next) {
                        this.activate(next);
                    }
                }
            });
            this.map.flyTo(target, zoom, {duration: FLIGHT_ZOOM_SECONDS});
        };
        const draw = () => {
            if (!current()) {
                return;
            }
            const started = performance.now();
            const frame = now => {
                if (!current()) {
                    return;
                }
                const t = Math.min((now - started) / (drawSeconds * 1000), 1);
                this.setRouteFraction(from + (to - from) * smoothstep(t));
                if (t < 1) {
                    this.travelFrame = requestAnimationFrame(frame);
                } else {
                    this.travelFrame = null;
                    zoomIn();
                }
            };
            this.travelFrame = requestAnimationFrame(frame);
        };
        this.map.stop();
        this.map.once("moveend", draw);
        this.map.flyToBounds(bounds, {padding: L.point(40, 40), duration: FLIGHT_ZOOM_SECONDS});
    }

    stopTravelling() {
        this.pendingEntry = null;
        if (this.flightTravel) {
            this.flightTravel = null;
            if (this.travelFrame) {
                cancelAnimationFrame(this.travelFrame);
                this.travelFrame = null;
            }
            this.map.stop();
            return;
        }
        if (this.travelFrame) {
            cancelAnimationFrame(this.travelFrame);
            this.travelFrame = null;
            this.map._moveEnd(true);
        }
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
        // Finish a flight before moving on to a later post, so scrolling on
        // doesn't cut it off mid-air. Scrolling back interrupts it.
        if (this.flightTravel && this.entryTargets.indexOf(entry) > this.entryTargets.indexOf(this.flightTravel.entry)) {
            this.pendingEntry = entry;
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
        this.stopTravelling();
        const zoom = Math.max(this.map.getZoom(), ACTIVE_ZOOM);
        if (this.prefersReducedMotion()) {
            this.showTravelledRoute(entry);
            this.map.setView(marker.getLatLng(), zoom);
        } else if (this.routeFractions && this.includesFlight(this.routeFraction, this.routeFractions[this.pointIndexByEntry.get(entry)])) {
            this.flyOverFlight(entry, zoom);
        } else if (this.routeFractions && this.map.distance(this.map.getCenter(), marker.getLatLng()) > LONG_MOVE_KM * 1000) {
            this.travelAlongRoute(entry, zoom);
        } else {
            this.showTravelledRoute(entry);
            this.map.flyTo(marker.getLatLng(), zoom, {duration: 1.2});
        }
    }

    scrollToEntry(entry) {
        this.hasScrolled = true;
        const behavior = this.prefersReducedMotion() ? "auto" : "smooth";
        entry.scrollIntoView({behavior: behavior, block: "center"});
        this.activate(entry);
    }

    prefersReducedMotion() {
        return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    }
}
