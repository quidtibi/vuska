/**
 * Charts Page Controller
 * Manages multi-station chart view with station selection
 */

import { getStations, getMeasurements } from '../api.js';
import { measureTypeKey, showMessage, isOnlineFromGroupedMeasurements, isOnlineFromLastTimestamp } from '../core/utils.js';
import { PARAM_CONFIG, STATION_ONLINE_WINDOW_MINUTES } from '../core/config.js';
import { renderStationsList, toggleStationSelection as toggleStationSelectionUtil, selectAllStations as selectAllStationsUtil, deselectAllStations as deselectAllStationsUtil } from '../components/station-list.js';
import { renderMultiStationChart } from '../components/d3-charts.js';
import { renderParameterSelector } from '../components/parameter-selector.js';
import { renderPeriodSelector } from '../components/period-selector.js';

// Page state
let stationsData = [];
let selectedStationIds = new Set();
let currentParameter = 'temperatura';
let currentPeriod = 24;  // hours (default 24h)
let autoRefreshInterval = null;

/**
 * Initialize the charts page
 */
export async function initializeChartsPage() {
    console.log('Initializing charts page...');

    // Load stations data
    await loadAllStationsData();

    // Show selection controls
    const selectionControls = document.getElementById('station-selection-controls');
    if (selectionControls) {
        selectionControls.style.display = 'block';
    }

    // Select all stations by default
    selectAllStations();

    // Setup event listeners
    setupEventListeners();

    // Setup overlay controls
    setupOverlayControls();

    // Start auto-refresh
    startAutoRefresh();
}

/**
 * Setup event listeners
 */
function setupEventListeners() {
    // Listen to station toggle events from sidebar
    window.addEventListener('station-toggle', (e) => {
        toggleStationSelection(e.detail.stationId);
    });
}

/**
 * Setup overlay controls (parameter, period, legend dropdowns)
 */
function setupOverlayControls() {
    const toggleBtn = document.getElementById('controls-toggle');
    const controlsPanel = document.getElementById('controls-panel');

    // Toggle controls panel visibility
    if (toggleBtn && controlsPanel) {
        toggleBtn.addEventListener('click', () => {
            controlsPanel.classList.toggle('collapsed');
        });
    }

    // Parameter dropdown
    setupDropdown('param-btn', 'param-dropdown', (value) => {
        currentParameter = value;
        document.getElementById('param-value').textContent = getParamLabel(value);
        loadMultiStationData();
    });

    // Period dropdown
    setupDropdown('period-btn', 'period-dropdown', (value) => {
        const newPeriod = parseInt(value);
        console.log('Period changing from', currentPeriod, 'to', newPeriod);
        currentPeriod = newPeriod;
        document.getElementById('period-value').textContent = getPeriodLabel(value);
        loadMultiStationData();
    });

    // Legend dropdown
    setupDropdown('legend-btn', 'legend-dropdown');

    // Close dropdowns when clicking outside
    document.addEventListener('click', (e) => {
        if (!e.target.closest('.control-group')) {
            closeAllDropdowns();
        }
    });
}

/**
 * Setup a single dropdown
 */
function setupDropdown(btnId, dropdownId, onSelect) {
    const btn = document.getElementById(btnId);
    const dropdown = document.getElementById(dropdownId);

    if (!btn || !dropdown) return;

    btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const isOpen = dropdown.classList.contains('open');

        // Close all other dropdowns
        closeAllDropdowns();

        // Toggle this dropdown
        if (!isOpen) {
            dropdown.classList.add('open');
            btn.classList.add('open');
        }
    });

    // Handle item selection
    if (onSelect) {
        dropdown.querySelectorAll('.dropdown-item').forEach(item => {
            item.addEventListener('click', (e) => {
                e.stopPropagation();
                const value = item.dataset.param || item.dataset.period;

                console.log('Dropdown item clicked:', btnId, 'value:', value);

                // Mark as active
                dropdown.querySelectorAll('.dropdown-item').forEach(i => i.classList.remove('active'));
                item.classList.add('active');

                // Call callback
                onSelect(value);

                // Close dropdown
                dropdown.classList.remove('open');
                btn.classList.remove('open');
            });
        });
    }
}

/**
 * Close all open dropdowns
 */
function closeAllDropdowns() {
    document.querySelectorAll('.dropdown-menu.open').forEach(d => d.classList.remove('open'));
    document.querySelectorAll('.control-btn.open').forEach(b => b.classList.remove('open'));
}

/**
 * Get parameter label with icon and unit
 */
function getParamLabel(param) {
    const labels = {
        temperatura: '🌡️ Temperatura [°C]',
        umidita: '💧 Umidità [%]',
        pressione: '📊 Pressione [hPa]',
        pioggia: '🌧️ Pioggia [mm]',
        vento: '💨 Vento [km/h]'
    };
    return labels[param] || param;
}

/**
 * Get period label with icon
 */
function getPeriodLabel(hours) {
    return `⏱️ ${hours}h`;
}

/**
 * Load all stations data
 */
async function loadAllStationsData() {
    try {
        stationsData = await getStations();
        console.log('Loaded stations:', stationsData.length);

        // Calculate online status based on recent measurements
        const deltaMinutes = 3 * 60;
        const stationSlugs = stationsData.map(s => s.slug);

        for (const station of stationsData) {
            station.isOnline = isOnlineFromLastTimestamp(station.last_measurement_at, STATION_ONLINE_WINDOW_MINUTES);
        }

        // Render sidebar station list in chart mode
        renderStationsList(stationsData, 'chart', selectedStationIds);

    } catch (error) {
        console.error('Error loading stations data:', error);
        showMessage('Errore nel caricamento delle stazioni', 'error');
    }
}

/**
 * Handle parameter change from selector
 * @param {string} param - New parameter key
 */
function handleParameterChange(param) {
    currentParameter = param;
    console.log('Parameter changed to:', currentParameter);
    loadMultiStationData();
}

/**
 * Handle period change from selector
 * @param {number} period - New period in hours
 */
function handlePeriodChange(period) {
    currentPeriod = period;
    console.log('Period changed to:', currentPeriod);
    loadMultiStationData();
}

/**
 * Change parameter (for external calls)
 * @param {string} param - Parameter key
 */
export function changeParameter(param) {
    handleParameterChange(param);
}

/**
 * Change period (for external calls)
 * @param {number} hours - Period in hours
 */
export function changePeriod(hours) {
    handlePeriodChange(hours);
}

/**
 * Toggle station selection
 * @param {number} stationId - Station ID to toggle
 */
function toggleStationSelection(stationId) {
    selectedStationIds = toggleStationSelectionUtil(stationId, selectedStationIds);

    // Re-render station list to update checkboxes
    renderStationsList(stationsData, 'chart', selectedStationIds);

    // Reload chart
    loadMultiStationData();
}

/**
 * Select all stations
 */
export function selectAllStations() {
    selectedStationIds = selectAllStationsUtil(stationsData);
    renderStationsList(stationsData, 'chart', selectedStationIds);
    loadMultiStationData();
}

/**
 * Deselect all stations
 */
export function deselectAllStations() {
    selectedStationIds = deselectAllStationsUtil();
    renderStationsList(stationsData, 'chart', selectedStationIds);
    loadMultiStationData();
}

/**
 * Load multi-station data and render chart
 */
async function loadMultiStationData() {
    console.log('loadMultiStationData - period:', currentPeriod, 'parameter:', currentParameter, 'selectedStations:', selectedStationIds.size);

    const chartContainer = document.getElementById('multi-station-chart');

    if (selectedStationIds.size === 0) {
        chartContainer.innerHTML = '<div class="no-data-message">Seleziona almeno una stazione</div>';
        return;
    }

    try {
        const now = new Date();
        const deltaMinutes = currentPeriod * 60;
        const startDate = new Date(now - currentPeriod * 60 * 60 * 1000);
        console.log('Loading data from', startDate.toISOString(), 'to', now.toISOString());

        // Get selected stations
        const selectedStations = stationsData.filter(s => selectedStationIds.has(s.id));
        const stationSlugs = selectedStations.map(s => s.slug);

        // Find measure_type name for current parameter
        const config = PARAM_CONFIG[currentParameter];
        if (!config) return;

        let measureTypeName = null;
        for (const station of selectedStations) {
            const mt = station.measure_types?.find(mt => {
                const key = measureTypeKey(mt);
                return config.measureTypeMatch.some(term =>
                    key && key.includes(term.toLowerCase())
                );
            });
            if (mt) {
                measureTypeName = mt.name;
                break;
            }
        }

        if (!measureTypeName) {
            chartContainer.innerHTML = '<div class="no-data-message">Nessun sensore disponibile per questo parametro</div>';
            return;
        }

        // Call API endpoint
        const measurementsResponse = await getMeasurements({
            stations: stationSlugs,
            delta_minutes: deltaMinutes,
            measure_types: [measureTypeName],
            limit: 5000
        });

        // Build multi-station data from grouped response
        const multiStationData = buildMultiStationDataFromGrouped(measurementsResponse, stationsData);

        // Render chart
        renderMultiStationChart(multiStationData, currentParameter);

    } catch (error) {
        console.error('Error loading multi-station data:', error);
        showMessage('Errore nel caricamento dati', 'error');
    }
}

/**
 * Build multi-station data structure from grouped API response
 * @param {Object} response - Grouped measurements response
 * @param {Array} allStations - All stations array
 * @returns {Object} Multi-station data structure for D3 chart
 */
function buildMultiStationDataFromGrouped(response, allStations) {
    const grouped = {};
    if (!response) return { data: grouped };

    Object.entries(response).forEach(([slug, mtMap]) => {
        const station = allStations.find(s => s.slug === slug);
        if (!station) return;

        if (!grouped[slug]) {
            grouped[slug] = {
                metadata: {
                    id: station.id,
                    name: station.name,
                    latitude: station.latitude,
                    longitude: station.longitude,
                    slug: station.slug
                },
                measurements: {}
            };
        }

        Object.entries(mtMap || {}).forEach(([mtName, entries]) => {
            const mt = station.measure_types?.find(m => m.name === mtName);
            if (!mt) return;

            entries.forEach(item => {
                const ts = Object.keys(item)[0];
                const val = item[ts];
                if (!grouped[slug].measurements[ts]) {
                    grouped[slug].measurements[ts] = {};
                }
                grouped[slug].measurements[ts][mtName] = val;
            });
        });
    });

    return { data: grouped };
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
    await loadMultiStationData();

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

// Export for global access (onclick handlers in HTML)
window.chartsPage = {
    changeParameter,
    changePeriod,
    selectAllStations,
    deselectAllStations,
    refreshData
};
