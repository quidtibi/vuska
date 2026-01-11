/**
 * Map Page Controller
 * Manages the map view with station markers
 */

import { getStations, getMeasurements } from '../api.js';
import { measureTypeKey, showMessage, isOnlineFromGroupedMeasurements, isOnlineFromLastTimestamp } from '../core/utils.js';
import { PARAM_CONFIG, STATION_ONLINE_WINDOW_MINUTES } from '../core/config.js';
import { initializeMap, updateMapMarkers, updateLegend, fitMapToBounds } from '../components/map-view.js';
import { renderStationsList, selectStation } from '../components/station-list.js';
import { renderParameterSelector } from '../components/parameter-selector.js';

// Page state
let stationsData = [];
let currentParameter = 'temperatura';
let autoRefreshInterval = null;

/**
 * Initialize the map page
 */
export async function initializeMapPage() {
    // Render parameter selector
    renderParameterSelector('parameter-selector-root', currentParameter, handleParameterChange);

    // Initialize map
    initializeMap();

    // Load stations data
    await loadAllStationsData();

    // Setup event listeners
    setupEventListeners();

    // Start auto-refresh
    startAutoRefresh();
}

/**
 * Setup event listeners
 */
function setupEventListeners() {
    // Station select from sidebar - focus map only (no navigation)
    window.addEventListener('station-select', (e) => {
        const station = stationsData.find(s => s.id === e.detail.stationId);
        if (station) {
            selectStation(e.detail.stationId, stationsData);
        }
    });

    // Map marker click - navigate to station detail page
    window.addEventListener('station-marker-click', (e) => {
        const station = e.detail.station;
        window.location.href = `/station.html#stazione/${station.slug}`;
    });
}

/**
 * Handle parameter change from selector
 * @param {string} param - New parameter key
 */
function handleParameterChange(param) {
    currentParameter = param;
    updateMapMarkers(stationsData, currentParameter);
    updateLegend(currentParameter);
}

/**
 * Load all stations data with recent measurements
 */
async function loadAllStationsData() {
    try {
        stationsData = await getStations();
        console.log('Loaded stations:', stationsData.length);

        // Load most recent measurements for each station
        const deltaMinutes = 30;
        const stationSlugs = stationsData.map(s => s.slug);

        // Single call for all enabled stations
        const measurementsResponse = await getMeasurements({
            stations: stationSlugs,
            delta_minutes: deltaMinutes,
            limit: 10000
        });
        const byStation = buildMeasurementsByStation(measurementsResponse, stationsData);
        console.log('Grouped by station:', Object.keys(byStation).length, 'stations have data');

        for (const station of stationsData) {
            const measurementsArr = byStation[station.id] || [];
            station.measurements = measurementsArr;
            station.currentValues = calculateCurrentValues(measurementsArr, station.measure_types);
            station.isOnline = isOnlineFromLastTimestamp(station.last_measurement_at, STATION_ONLINE_WINDOW_MINUTES)
                || isOnlineFromGroupedMeasurements(measurementsResponse[station.slug], STATION_ONLINE_WINDOW_MINUTES);
            console.log(`Station ${station.name}: ${measurementsArr.length} measurements, currentValues:`, station.currentValues);
        }

        // Update UI
        renderStationsList(stationsData, 'map', new Set());
        updateMapMarkers(stationsData, currentParameter);
        updateLegend(currentParameter);
        fitMapToBounds(stationsData);

    } catch (error) {
        console.error('Errore loadAllStationsData:', error);
        showMessage('Errore nel caricamento delle stazioni', 'error');
    }
}

/**
 * Calculate current values (most recent) for each measure type
 * @param {Array} measurements - Array of measurements
 * @param {Array} measureTypes - Array of measure types
 * @returns {Object} Current values by measure type key
 */
function calculateCurrentValues(measurements, measureTypes) {
    const values = {};
    const now = Date.now();
    const onlineThresholdMs = STATION_ONLINE_WINDOW_MINUTES * 60 * 1000;

    measureTypes.forEach(mt => {
        // Find last measurement of this type
        const filtered = measurements
            .filter(m => m.measure_type_id === mt.id)
            .sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));

        if (filtered.length > 0) {
            const key = measureTypeKey(mt);
            const numericValue = Number(filtered[0].value);
            const timestamp = new Date(filtered[0].timestamp);
            const isRecent = now - timestamp.getTime() <= onlineThresholdMs;

            if (!isRecent) {
                return;
            }

            if (!key || !Number.isFinite(numericValue)) return;
            values[key] = {
                value: numericValue,
                timestamp: filtered[0].timestamp,
                measureType: mt
            };
        }
    });

    return values;
}

/**
 * Determine if a station is online based on recent measurements
 * @param {Array} measurements - Array of measurements
 * @returns {boolean} True if at least one measurement is within the online window
 */
function isStationOnline(measurements) {
    const now = Date.now();
    const onlineThresholdMs = STATION_ONLINE_WINDOW_MINUTES * 60 * 1000;

    return measurements.some(m => {
        const ts = new Date(m.timestamp).getTime();
        return now - ts <= onlineThresholdMs;
    });
}

/**
 * Change displayed parameter (for external calls)
 * @param {string} param - Parameter key (temperatura, umidita, etc.)
 */
export function changeParameter(param) {
    handleParameterChange(param);
}

/**
 * Group measurements by station and timestamp
 * @param {Object} response - API response
 * @param {Array} stationsData - All stations
 * @returns {Object} Grouped data by station
 */
function buildMeasurementsByStation(response, stationsData) {
    const byStation = {};
    if (!response) return byStation;

    stationsData.forEach(station => {
        const stationData = response[station.slug];
        const arr = [];
        if (stationData) {
            Object.entries(stationData).forEach(([mtName, entries]) => {
                const mt = station.measure_types?.find(m => m.name === mtName);
                if (!mt) return;
                entries.forEach(item => {
                    const ts = Object.keys(item)[0];
                    const val = item[ts];
                    arr.push({
                        station_id: station.id,
                        measure_type_id: mt.id,
                        value: val,
                        timestamp: ts
                    });
                });
            });
        }
        byStation[station.id] = arr;
    });

    return byStation;
}

/**
 * Refresh data
 */
export async function refreshData() {
    const btn = document.getElementById('refresh-btn');
    if (btn) {
        btn.disabled = true;
        btn.style.opacity = '0.5';
    }

    await loadAllStationsData();

    if (btn) {
        btn.disabled = false;
        btn.style.opacity = '1';
    }
    showMessage('Dati aggiornati', 'success');
}

/**
 * Start auto-refresh every 60 seconds
 */
function startAutoRefresh() {
    if (autoRefreshInterval) {
        clearInterval(autoRefreshInterval);
    }

    autoRefreshInterval = setInterval(() => {
        if (!document.hidden) {
            refreshData();
        }
    }, 60000);  // 60 seconds
}

// Export for global access (onclick handlers)
window.vuska = {
    changeParameter,
    refreshData
};
