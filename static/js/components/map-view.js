/**
 * Map View Component
 * Pure map management with Leaflet
 */

import { PARAM_CONFIG } from '../core/config.js';

// Map state
let map = null;
let markers = [];

/**
 * Initialize the Leaflet map
 */
export function initializeMap() {
    // Centro Italia (default)
    const defaultCenter = [41.9, 15.7];
    const defaultZoom = 8;

    // Crea mappa Leaflet
    map = L.map('map', {
        center: defaultCenter,
        zoom: defaultZoom,
        zoomControl: true
    });

    // Aggiungi tile layer OpenStreetMap
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '&copy; OpenStreetMap contributors',
        maxZoom: 18
    }).addTo(map);

    return map;
}

/**
 * Get current map instance
 */
export function getMap() {
    return map;
}

/**
 * Update markers on the map based on current parameter
 * @param {Array} stationsData - Array of station objects with current values
 * @param {string} currentParameter - Current parameter to display
 */
export function updateMapMarkers(stationsData, currentParameter) {
    console.log('updateMapMarkers called with:', currentParameter, 'stations:', stationsData.length);

    // Rimuovi marcatori esistenti
    markers.forEach(marker => marker.remove());
    markers = [];

    const config = PARAM_CONFIG[currentParameter];
    if (!config) {
        console.error('No config found for parameter:', currentParameter);
        return;
    }

    let markersCreated = 0;
    stationsData.forEach(station => {
        if (station.latitude == null || station.longitude == null) {
            const label = station?.name || station?.slug || station?.id || 'sconosciuta';
            console.warn(`Station ${label}: missing coordinates, skipping marker`);
            return;
        }

        markersCreated++;

        const value = getParameterValue(station, currentParameter);
        const hasValue = Number.isFinite(value);

        // Calcola colore basato su valore
        const colorCss = hasValue
            ? `rgb(${getColorForValue(value, config).join(', ')})`
            : 'rgb(150, 150, 150)';

        // Crea HTML per il marcatore
        const markerHtml = `
            <div class="station-marker" style="background-color: ${colorCss};">
                ${hasValue ? value.toFixed(1) : 'N.A.'}
            </div>
        `;

        // Crea marcatore custom
        const icon = L.divIcon({
            className: '',  // Rimuovi classe default di Leaflet
            html: markerHtml,
            iconSize: null,  // Auto-size
            iconAnchor: [30, 15]  // Centro del marker
        });

        const marker = L.marker([station.latitude, station.longitude], {
            icon: icon,
            title: station.name
        });

        // Evento click per aprire modale
        marker.on('click', () => {
            // Trigger event for modal opening
            window.dispatchEvent(new CustomEvent('station-marker-click', {
                detail: { station }
            }));
        });

        marker.addTo(map);
        markers.push(marker);
    });

    console.log(`Created ${markersCreated} markers for ${currentParameter}`);
}

/**
 * Get parameter value from station current values
 * @param {Object} station - Station object
 * @param {string} parameter - Parameter key
 * @returns {number|null} Parameter value
 */
function getParameterValue(station, parameter) {
    if (!station.currentValues) return null;

    const config = PARAM_CONFIG[parameter];
    if (!config) return null;

    // Cerca il measure_type che corrisponde al parametro (substring match)
    const matchingTerms = config.measureTypeMatch || [parameter];

    for (const [key, data] of Object.entries(station.currentValues)) {
        // Check if any matching term is contained in the key
        const matches = matchingTerms.some(term =>
            key.toLowerCase().includes(term.toLowerCase())
        );

        if (matches) {
            // currentValues[key] is an object like {value, timestamp, measureType}
            return typeof data === 'object' && data !== null ? data.value : data;
        }
    }

    return null;
}

/**
 * Calculate color for a value based on config
 * @param {number} value - The value to map
 * @param {Object} config - Parameter configuration
 * @returns {Array} RGB color array [r, g, b]
 */
export function getColorForValue(value, config) {
    const { min, max, colorStart, colorEnd } = config;

    // Normalizza valore tra 0 e 1
    const normalized = Math.max(0, Math.min(1, (value - min) / (max - min)));

    // Interpolazione lineare RGB
    const r = Math.round(colorStart[0] + (colorEnd[0] - colorStart[0]) * normalized);
    const g = Math.round(colorStart[1] + (colorEnd[1] - colorStart[1]) * normalized);
    const b = Math.round(colorStart[2] + (colorEnd[2] - colorStart[2]) * normalized);

    return [r, g, b];
}

/**
 * Update the map legend
 * @param {string} currentParameter - Current parameter being displayed
 */
export function updateLegend(currentParameter) {
    const config = PARAM_CONFIG[currentParameter];
    if (!config) return;

    const legendEl = document.querySelector('.map-legend');
    if (!legendEl) return;

    const gradientCss = `linear-gradient(to right,
        rgb(${config.colorStart.join(',')}),
        rgb(${config.colorEnd.join(',')})
    )`;

    legendEl.innerHTML = `
        <div class="legend-title">${config.label}</div>
        <div class="legend-gradient" style="background: ${gradientCss};"></div>
        <div class="legend-labels">
            <span>${config.min}</span>
            <span>${config.max}</span>
        </div>
    `;
}

/**
 * Fit map bounds to show all stations
 * @param {Array} stationsData - Array of station objects
 */
export function fitMapToBounds(stationsData) {
    if (!map || stationsData.length === 0) return;

    const bounds = L.latLngBounds(
        stationsData.map(s => [s.latitude, s.longitude])
    );

    map.fitBounds(bounds, {
        padding: [50, 50],
        maxZoom: 12
    });
}
