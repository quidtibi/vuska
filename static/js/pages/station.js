/**
 * Station detail page controller
 * Reuses sidebar and renders former modal content inline.
 */
import { getStations, getSamples } from '../api.js';
import { renderStationsList, highlightStationInSidebar } from '../components/station-list.js';
import { renderD3Charts, switchChart as switchD3Chart } from '../components/d3-charts.js';
import { measureTypeName, measureTypeKey, inferUnitFromLabel, showMessage, isOnlineFromGroupedSamples, isOnlineFromLastTimestamp } from '../core/utils.js';
import { STATION_ONLINE_WINDOW_MINUTES } from '../core/config.js';

let stationsData = [];
let currentStation = null;
let currentPeriod = 3; // hours
let refreshTimer = null;

export async function init() {
    try {
        await loadStations();
        setupEventListeners();

        // Handle initial hash or load first station
        const hash = window.location.hash;
        if (hash) {
            handleHashChange();
        } else if (stationsData.length > 0) {
            // Default to first station if no hash
            const firstStation = stationsData[0];
            window.location.hash = `#stazione/${firstStation.slug}`;
        }
    } catch (error) {
        console.error(error);
        showMessage('Errore nel caricamento delle stazioni', 'error');
    }
}

async function loadStations() {
    stationsData = await getStations();
    applyOnlineFromLastTimestamp();
    renderStationsList(stationsData, 'station', new Set());
    startAutoRefresh();
}

function setupEventListeners() {
    // Listen to hash changes for station navigation
    window.addEventListener('hashchange', handleHashChange);

    // Period buttons
    document.querySelectorAll('.period-btn').forEach(btn => {
        btn.addEventListener('click', async () => {
            const hours = parseInt(btn.dataset.period);
            await changePeriod(hours);
        });
    });

    // View toggle buttons (chart/table)
    const chartViewBtn = document.getElementById('chart-view-btn');
    const tableViewBtn = document.getElementById('table-view-btn');
    if (chartViewBtn && tableViewBtn) {
        chartViewBtn.addEventListener('click', () => switchView('chart'));
        tableViewBtn.addEventListener('click', () => switchView('table'));
    }

    // Chart tabs
    document.querySelectorAll('.chart-tab').forEach(tab => {
        tab.addEventListener('click', () => {
            document.querySelectorAll('.chart-tab').forEach(t => t.classList.remove('active'));
            tab.classList.add('active');
            if (currentStation) {
                switchD3Chart(currentStation, tab.dataset.chartType);
            }
        });
    });
}

/**
 * Handle hash change for station navigation
 * Hash format: #stazione/{slug}
 */
function handleHashChange() {
    const hash = window.location.hash;
    const match = hash.match(/^#stazione\/(.+)$/);

    if (match) {
        const slug = decodeURIComponent(match[1]);
        const station = stationsData.find(s => s.slug === slug);

        if (station) {
            loadStationDetail(station.id);
        } else {
            console.warn('Station not found for slug:', slug);
            showMessage('Stazione non trovata', 'error');
        }
    }
}

async function loadStationDetail(stationId) {
    const detailContainer = document.getElementById('station-detail-content');
    if (detailContainer) {
        detailContainer.classList.add('loading');
    }

    try {
        const station = stationsData.find(s => s.id === stationId);
        if (!station) {
            throw new Error('Stazione non trovata');
        }

        currentStation = { ...station };
        await loadStationSamples();

        // Highlight station in sidebar
        highlightStationInSidebar(stationId);

        renderStationMetadata(currentStation);
        renderCurrentValues(currentStation);
        renderGroupedTable(currentStation);
        renderCharts(currentStation);
    } catch (error) {
        console.error(error);
        showMessage('Errore nel caricamento stazione', 'error');
    } finally {
        if (detailContainer) {
            detailContainer.classList.remove('loading');
        }
    }
}

async function loadStationSamples() {
    if (!currentStation) return;
    const deltaMinutes = currentPeriod * 60;

    try {
        const grouped = await getSamples(currentStation.slug, {
            delta_minutes: deltaMinutes,
            limit: 1000
        });
        currentStation.groupedSamples = grouped || { measure_types: [], samples: {} };
        currentStation.isOnline = isOnlineFromGroupedSamples(currentStation.groupedSamples, STATION_ONLINE_WINDOW_MINUTES);
    } catch (e) {
        console.error('Errore getSamples:', e);
        currentStation.groupedSamples = { measure_types: [], samples: {} };
        currentStation.isOnline = false;
        showMessage('Errore nel recupero dati stazione', 'error');
    }

    // Fallback: if station has no measure_types, infer them from groupedSamples.measure_types
    if (!currentStation.measure_types || currentStation.measure_types.length === 0) {
        const inferred = (currentStation.groupedSamples.measure_types || []).map((name, idx) => ({
            id: idx + 1,
            name
        }));
        currentStation.measure_types = inferred;
    }

    // Ensure groupedSamples has measure_types populated for chart/table rendering
    if (!currentStation.groupedSamples.measure_types || currentStation.groupedSamples.measure_types.length === 0) {
        currentStation.groupedSamples.measure_types = currentStation.measure_types.map(mt => mt.name);
    }

    currentStation.currentValues = computeCurrentValuesFromSamples(
        currentStation.groupedSamples,
        currentStation.measure_types
    );

    // Propagate online status and current values to sidebar list
    const idx = stationsData.findIndex(s => s.id === currentStation.id);
    if (idx !== -1) {
        stationsData[idx] = {
            ...stationsData[idx],
            isOnline: currentStation.isOnline,
            currentValues: currentStation.currentValues
        };
        renderStationsList(stationsData, 'station', new Set());
        highlightStationInSidebar(currentStation.id);
    }
}

function applyOnlineFromLastTimestamp() {
    stationsData = stationsData.map(s => ({
        ...s,
        isOnline: isOnlineFromLastTimestamp(s.last_measurement_at, STATION_ONLINE_WINDOW_MINUTES)
    }));
}

function startAutoRefresh() {
    if (refreshTimer) clearInterval(refreshTimer);
    refreshTimer = setInterval(async () => {
        try {
            const refreshed = await getStations();
            stationsData = refreshed;
            applyOnlineFromLastTimestamp();
            renderStationsList(stationsData, 'station', new Set());
            if (currentStation) {
                const updated = refreshed.find(s => s.id === currentStation.id);
                if (updated) {
                    currentStation = { ...currentStation, ...updated };
                    await loadStationSamples();
                    renderCurrentValues(currentStation);
                    renderGroupedTable(currentStation);
                    renderCharts(currentStation);
                    highlightStationInSidebar(currentStation.id);
                }
            }
        } catch (err) {
            console.error('Errore refresh automatico stazioni:', err);
        }
    }, 60000);
}

async function changePeriod(hours) {
    currentPeriod = hours;
    updatePeriodUI();
    await loadStationSamples();
    if (currentStation) {
        renderCurrentValues(currentStation);
        renderCharts(currentStation);
        renderGroupedTable(currentStation);
    }
}

function updatePeriodUI() {
    document.getElementById('chart-period-label').textContent = `Andamento ultime ${currentPeriod} ore`;
    document.querySelectorAll('.period-btn').forEach(btn => {
        btn.classList.toggle('active', parseInt(btn.dataset.period) === currentPeriod);
    });
}

function switchView(view) {
    const chartContainer = document.getElementById('chart-view-container');
    const tableContainer = document.getElementById('table-view-container');
    const chartBtn = document.getElementById('chart-view-btn');
    const tableBtn = document.getElementById('table-view-btn');

    if (!chartContainer || !tableContainer) return;

    if (view === 'chart') {
        chartContainer.style.display = 'block';
        tableContainer.style.display = 'none';
        chartBtn?.classList.add('active');
        tableBtn?.classList.remove('active');
    } else {
        chartContainer.style.display = 'none';
        tableContainer.style.display = 'block';
        chartBtn?.classList.remove('active');
        tableBtn?.classList.add('active');
        if (currentStation) {
            renderGroupedTable(currentStation);
        }
    }
}

function renderStationMetadata(station) {
    const container = document.getElementById('station-metadata');
    if (!container) return;

    const items = [];
    if (station.latitude && station.longitude) {
        items.push({ label: 'Coordinate', value: `${station.latitude.toFixed(6)}, ${station.longitude.toFixed(6)}` });
    }
    if (station.altitude !== null && station.altitude !== undefined) {
        items.push({ label: 'Altitudine', value: `${station.altitude} m` });
    }
    if (station.isOnline !== undefined) {
        items.push({ label: 'Stato', value: station.isOnline ? '🟢 Online' : '🔴 Offline' });
    }

    // Show last measurement time
    let lastMeasurementTime = station.last_measurement_at;
    if (!lastMeasurementTime && station.currentValues) {
        // Fallback: find most recent timestamp from currentValues
        const timestamps = Object.values(station.currentValues)
            .map(v => v.timestamp)
            .filter(Boolean);
        if (timestamps.length > 0) {
            lastMeasurementTime = timestamps.reduce((latest, current) =>
                new Date(current) > new Date(latest) ? current : latest
            );
        }
    }
    if (lastMeasurementTime) {
        const dt = new Date(lastMeasurementTime);
        if (!isNaN(dt.getTime())) {
            items.push({ label: 'Ultimo dato', value: dt.toLocaleString('it-IT') });
        }
    }

    if (station.description) {
        items.push({ label: 'Descrizione', value: station.description });
    }

    container.innerHTML = items.length
        ? items.map(i => `<div class="metadata-item"><div class="metadata-label">${i.label}</div><div class="metadata-value">${i.value}</div></div>`).join('')
        : '<div class="no-data">Nessuna informazione disponibile</div>';
}

function renderCurrentValues(station) {
    const container = document.getElementById('current-values-grid');
    if (!container) return;

    const values = Object.entries(station.currentValues || {}).map(([_, data]) => {
        const label = measureTypeName(data.measureType);
        const unit = inferUnitFromLabel(label);
        return { label, value: Number.isFinite(data.value) ? data.value.toFixed(1) : 'N.A.', unit };
    });

    container.innerHTML = values.length
        ? values.map(v => `
            <div class="value-card">
                <div class="value-label">${v.label}</div>
                <div>
                    <span class="value-number">${v.value}</span>
                    <span class="value-unit">${v.unit}</span>
                </div>
            </div>
        `).join('')
        : '<div class="no-data">Nessun dato recente</div>';
}

function renderCharts(station) {
    if (!station) return;

    const chartContainer = document.getElementById('d3-chart-container');
    if (!chartContainer) return;

    // If no samples, show placeholder
    const samples = station.groupedSamples?.samples || {};
    if (Object.keys(samples).length === 0) {
        chartContainer.innerHTML = '<div class="no-data">Nessun dato disponibile per il periodo selezionato</div>';
        return;
    }

    renderD3Charts(station);
}

function renderGroupedTable(station) {
    const tbody = document.getElementById('measurements-table-body');
    if (!tbody) return;

    if (!station.groupedSamples || !station.groupedSamples.samples) {
        tbody.innerHTML = '<tr><td colspan="4" class="no-data">Nessun dato disponibile</td></tr>';
        return;
    }

    const columns = [
        { label: 'Temperatura', match: ['temperatura', 'temp'] },
        { label: 'Umidità', match: ['umidita', 'humidity', 'umidità'] },
        { label: 'Vento', match: ['vento', 'wind'] }
    ];

    const grouped = station.groupedSamples;
    columns.forEach(col => {
        const idx = grouped.measure_types.findIndex(name =>
            col.match.some(term => name.toLowerCase().includes(term.toLowerCase()))
        );
        col.index = idx >= 0 ? idx : null;
    });

    const rows = Object.entries(grouped.samples || {})
        .map(([ts, values]) => {
            const date = new Date(ts);
            const cells = columns.map(col => {
                if (col.index === null) return '—';
                const raw = values[col.index];
                const num = Number(raw);
                return Number.isFinite(num) ? num.toFixed(2) : '—';
            });
            return { date, cells };
        })
        .sort((a, b) => b.date - a.date)
        .slice(0, 100);

    tbody.innerHTML = rows.length
        ? rows.map(row => `
            <tr>
                <td>${row.date.toLocaleString('it-IT')}</td>
                ${row.cells.map(v => `<td>${v}</td>`).join('')}
            </tr>
        `).join('')
        : '<tr><td colspan="4" class="no-data">Nessun dato disponibile</td></tr>';
}

/**
 * Refresh current station data
 */
export async function refreshData() {
    if (currentStation) {
        await loadStationDetail(currentStation.id);
        showMessage('Dati aggiornati', 'success');
    }
}

function computeCurrentValuesFromSamples(grouped, measureTypes) {
    const values = {};
    if (!grouped || !grouped.measure_types || !grouped.samples) return values;

    Object.entries(grouped.samples).forEach(([ts, arr]) => {
        grouped.measure_types.forEach((name, idx) => {
            const mt = measureTypes?.find(m => m.name === name);
            if (!mt) return;
            const key = measureTypeKey(mt);
            const val = Number(arr[idx]);
            if (!Number.isFinite(val)) return;
            if (!values[key] || new Date(ts) > new Date(values[key].timestamp)) {
                values[key] = { value: val, timestamp: ts, measureType: mt };
            }
        });
    });
    return values;
}

// Export for global access (onclick handlers in HTML)
window.stationPage = {
    refreshData
};
