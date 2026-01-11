/**
 * Dashboard - Logica principale dell'applicazione
 */

import { getStations, getStation, getMeasureTypes, getSamples, createMeasurement, deleteMeasurement } from './api.js';
import { isAuthenticated, canEditStation } from './auth.js';
import { measureTypeName, formatDateTimeLocal, showMessage } from './core/utils.js';

// Stato globale
let currentStation = null;
let allStations = [];
let allMeasureTypes = [];
let currentMeasurements = [];

/**
 * Inizializza la dashboard
 */
export async function initializeDashboard() {
    try {
        // Carica stazioni
        await loadStations();

        // Popola select degli anni (ultimi 5 anni + anno corrente)
        populateYearSelect();

        // Imposta data di default (ultimo mese)
        setDefaultDates();

    } catch (error) {
        console.error('Errore inizializzazione:', error);
        showMessage('Errore nel caricamento della dashboard', 'error');
    }
}

/**
 * Carica le stazioni
 */
async function loadStations() {
    try {
        allStations = await getStations();

        const select = document.getElementById('station-select');
        select.innerHTML = '<option value="">Seleziona una stazione...</option>';

        allStations.forEach(station => {
            const option = document.createElement('option');
            option.value = station.id;
            option.textContent = `${station.name}${station.enabled ? '' : ' (Disabilitata)'}`;
            select.appendChild(option);
        });

        // Carica anche i measure types
        allMeasureTypes = await getMeasureTypes();

    } catch (error) {
        console.error('Errore loadStations:', error);
        showMessage('Errore nel caricamento delle stazioni', 'error');
    }
}

/**
 * Gestisce il cambio di stazione
 */
async function handleStationChange() {
    const stationId = parseInt(document.getElementById('station-select').value);

    if (!stationId) {
        // Nessuna stazione selezionata
        document.getElementById('select-station-message').style.display = 'block';
        document.getElementById('station-detail').style.display = 'none';
        currentStation = null;
        return;
    }

    try {
        // Carica dettagli stazione
        currentStation = await getStation(stationId);

        // Nascondi messaggio, mostra dettagli
        document.getElementById('select-station-message').style.display = 'none';
        document.getElementById('station-detail').style.display = 'block';

        // Popola info stazione
        displayStationInfo(currentStation);

        // Popola select dei measure types per questa stazione
        populateMeasureTypeSelects(currentStation);

        // Mostra form aggiunta se l'utente ha permessi
        updateEditPermissions(stationId);

        // Carica misurazioni
        await loadMeasurements();

    } catch (error) {
        console.error('Errore handleStationChange:', error);
        showMessage('Errore nel caricamento della stazione', 'error');
    }
}

/**
 * Mostra le informazioni della stazione
 */
function displayStationInfo(station) {
    document.getElementById('station-name').textContent = station.name;

    const metadata = document.getElementById('station-metadata');
    metadata.innerHTML = '';

    // Status
    addMetadataItem(metadata, 'Stato',
        `<span class="status-badge status-${station.enabled ? 'active' : 'inactive'}">
            ${station.enabled ? 'Attiva' : 'Disabilitata'}
        </span>`
    );

    // GPS
    if (station.latitude !== null && station.longitude !== null) {
        addMetadataItem(metadata, 'Coordinate',
            `${station.latitude.toFixed(6)}, ${station.longitude.toFixed(6)}`
        );
    }

    // Altitudine
    if (station.altitude !== null && station.altitude !== undefined) {
        addMetadataItem(metadata, 'Altitudine', `${station.altitude} m`);
    }

    // Descrizione
    if (station.description) {
        addMetadataItem(metadata, 'Descrizione', station.description);
    }

    // Tipi misurazione
    if (station.measure_types && station.measure_types.length > 0) {
        const types = station.measure_types.map(measureTypeName).join(', ');
        addMetadataItem(metadata, 'Sensori', types);
    }
}

/**
 * Aggiunge un item ai metadata
 */
function addMetadataItem(container, label, value) {
    const item = document.createElement('div');
    item.className = 'metadata-item';
    item.innerHTML = `
        <div class="metadata-label">${label}</div>
        <div class="metadata-value">${value}</div>
    `;
    container.appendChild(item);
}

/**
 * Popola i select dei measure types
 */
function populateMeasureTypeSelects(station) {
    const measureTypes = station.measure_types || [];

    // Select per filtro
    const filterSelect = document.getElementById('measure-type-select');
    filterSelect.innerHTML = '<option value="">Tutti i tipi</option>';

    // Select per form aggiunta
    const addSelect = document.getElementById('add-measure-type');
    addSelect.innerHTML = '';

    measureTypes.forEach(mt => {
        const option1 = document.createElement('option');
        option1.value = mt.id;
        option1.textContent = measureTypeName(mt);
        filterSelect.appendChild(option1);

        const option2 = document.createElement('option');
        option2.value = mt.id;
        option2.textContent = measureTypeName(mt);
        addSelect.appendChild(option2);
    });
}

/**
 * Popola il select degli anni
 */
function populateYearSelect() {
    const select = document.getElementById('year-select');
    const currentYear = new Date().getFullYear();

    select.innerHTML = '';

    // Ultimi 5 anni
    for (let i = 0; i < 5; i++) {
        const year = currentYear - i;
        const option = document.createElement('option');
        option.value = year;
        option.textContent = year;
        if (i === 0) option.selected = true;
        select.appendChild(option);
    }
}

/**
 * Imposta le date di default (ultimo mese)
 */
function setDefaultDates() {
    const now = new Date();
    const oneMonthAgo = new Date(now);
    oneMonthAgo.setMonth(now.getMonth() - 1);

    // Formato datetime-local
    document.getElementById('end-date').value = formatDateTimeLocal(now);
    document.getElementById('start-date').value = formatDateTimeLocal(oneMonthAgo);
}

/**
 * Carica le misurazioni usando endpoint unificato
 */
async function loadMeasurements() {
    if (!currentStation) return;

    const stationSlug = currentStation.slug;
    const measureTypeId = document.getElementById('measure-type-select').value;
    const startDate = document.getElementById('start-date').value;
    const endDate = document.getElementById('end-date').value;

    // Leggi interval_type dal select se esiste
    const intervalTypeSelect = document.getElementById('interval-type-select');
    const intervalTypeValue = intervalTypeSelect ? intervalTypeSelect.value : '';

    try {
        // Mostra loading
        document.getElementById('measurements-loading').style.display = 'block';

        const params = {
            limit: 1000  // Limite alto per grafico
        };

        // Add interval_type if specified (empty string means raw/null)
        if (intervalTypeValue !== '') {
            params.interval_type = parseInt(intervalTypeValue);
        }

        // Se si filtra per measure_type_id
        if (measureTypeId) {
            const mt = currentStation.measure_types.find(mt => mt.id === parseInt(measureTypeId));
            if (mt) {
                params.measure_types = mt.name;  // Filter by measure type name
            }
        }

        // Require both start and end dates
        if (!startDate || !endDate) {
            showMessage('Seleziona sia data inizio che data fine', 'error');
            document.getElementById('measurements-loading').style.display = 'none';
            return;
        }

        params.start_date = new Date(startDate).toISOString();
        params.end_date = new Date(endDate).toISOString();

        const groupedData = await getSamples(stationSlug, params);

        currentMeasurements = convertGroupedSamplesToArray(groupedData, currentStation.measure_types);

        // Nascondi loading
        document.getElementById('measurements-loading').style.display = 'none';

        // Aggiorna grafico (D3.js)
        updateChart(currentMeasurements);

        // Aggiorna tabella
        updateMeasurementsTable(currentMeasurements);

    } catch (error) {
        console.error('Errore loadMeasurements:', error);
        document.getElementById('measurements-loading').style.display = 'none';
        showMessage('Errore nel caricamento misurazioni: ' + error.message, 'error');
    }
}

/**
 * Converte GroupedSamples in array flat di measurements
 */
function convertGroupedSamplesToArray(groupedSamples, stationMeasureTypes = []) {
    const measurements = [];
    const measureTypes = groupedSamples?.measure_types || [];
    const samples = groupedSamples?.samples || {};

    Object.entries(samples).forEach(([timestamp, values]) => {
        measureTypes.forEach((name, idx) => {
            const mt = stationMeasureTypes.find(m => m.name === name);
            const mtId = mt ? mt.id : idx;
            const val = Number(values[idx]);
            if (Number.isFinite(val)) {
                measurements.push({
                    timestamp,
                    measure_type_id: mtId,
                    value: val
                });
            }
        });
    });

    measurements.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
    return measurements;
}

/**
 * Aggiorna il grafico usando D3.js
 */
function updateChart(measurements) {
    const container = document.getElementById('chart-container-d3');

    // Clear previous chart
    container.innerHTML = '';

    if (measurements.length === 0) {
        container.innerHTML = '<div class="no-data" style="padding: 2rem; text-align: center; color: #666;">Nessuna misurazione da visualizzare</div>';
        return;
    }

    // Raggruppa per measure_type_id
    const datasetsByMeasureType = {};

    measurements.forEach(m => {
        if (!datasetsByMeasureType[m.measure_type_id]) {
            datasetsByMeasureType[m.measure_type_id] = [];
        }
        datasetsByMeasureType[m.measure_type_id].push({
            timestamp: new Date(m.timestamp),
            value: m.value
        });
    });

    // Sort each dataset by timestamp
    Object.values(datasetsByMeasureType).forEach(dataset => {
        dataset.sort((a, b) => a.timestamp - b.timestamp);
    });

    // Prepare series data
    const series = Object.keys(datasetsByMeasureType).map(measureTypeId => {
        const measureType = currentStation.measure_types.find(mt => mt.id == measureTypeId);
        const label = measureType ? measureTypeName(measureType) : `Tipo ${measureTypeId}`;

        return {
            label: label,
            data: datasetsByMeasureType[measureTypeId],
            measureTypeId: measureTypeId
        };
    });

    // D3 Chart
    renderD3MultiLineChart(container, series);
}

/**
 * Render multi-line chart with D3.js
 */
function renderD3MultiLineChart(container, series) {
    const margin = { top: 30, right: 120, bottom: 60, left: 70 };
    const width = container.clientWidth - margin.left - margin.right;
    const height = 400 - margin.top - margin.bottom;

    const svg = d3.select(container)
        .append('svg')
        .attr('width', width + margin.left + margin.right)
        .attr('height', height + margin.top + margin.bottom)
        .append('g')
        .attr('transform', `translate(${margin.left},${margin.top})`);

    // Combine all data points for scale calculation
    const allData = series.flatMap(s => s.data);

    // X Scale (time)
    const xExtent = d3.extent(allData, d => d.timestamp);
    const xScale = d3.scaleTime()
        .domain(xExtent)
        .range([0, width]);

    // Y Scale (value)
    const yExtent = d3.extent(allData, d => d.value);
    const yPadding = (yExtent[1] - yExtent[0]) * 0.1;
    const yScale = d3.scaleLinear()
        .domain([yExtent[0] - yPadding, yExtent[1] + yPadding])
        .range([height, 0])
        .nice();

    // Color scale
    const colors = [
        'rgb(59, 130, 246)',   // blue
        'rgb(239, 68, 68)',    // red
        'rgb(34, 197, 94)',    // green
        'rgb(251, 146, 60)',   // orange
        'rgb(168, 85, 247)',   // purple
        'rgb(236, 72, 153)',   // pink
    ];

    const colorScale = d3.scaleOrdinal()
        .domain(series.map((s, i) => i))
        .range(colors);

    // Line generator
    const line = d3.line()
        .x(d => xScale(d.timestamp))
        .y(d => yScale(d.value))
        .curve(d3.curveMonotoneX);

    // Draw lines for each series
    series.forEach((s, idx) => {
        const color = colorScale(idx);

        // Line path
        svg.append('path')
            .datum(s.data)
            .attr('class', 'chart-line')
            .attr('fill', 'none')
            .attr('stroke', color)
            .attr('stroke-width', 2)
            .attr('d', line);

        // Points
        svg.selectAll(`.point-${idx}`)
            .data(s.data)
            .enter()
            .append('circle')
            .attr('class', `point-${idx}`)
            .attr('cx', d => xScale(d.timestamp))
            .attr('cy', d => yScale(d.value))
            .attr('r', 3)
            .attr('fill', color)
            .attr('stroke', 'white')
            .attr('stroke-width', 1.5)
            .style('cursor', 'pointer')
            .on('mouseenter', function(event, d) {
                d3.select(this)
                    .transition()
                    .duration(150)
                    .attr('r', 6);

                showD3Tooltip(event, {
                    label: s.label,
                    value: d.value.toFixed(2),
                    timestamp: d.timestamp.toLocaleString('it-IT')
                });
            })
            .on('mouseleave', function() {
                d3.select(this)
                    .transition()
                    .duration(150)
                    .attr('r', 3);

                hideD3Tooltip();
            });
    });

    // X Axis
    const xAxis = d3.axisBottom(xScale)
        .ticks(6)
        .tickFormat(d3.timeFormat('%d %b'));

    svg.append('g')
        .attr('class', 'x-axis')
        .attr('transform', `translate(0,${height})`)
        .call(xAxis)
        .selectAll('text')
        .style('text-anchor', 'end')
        .attr('dx', '-.8em')
        .attr('dy', '.15em')
        .attr('transform', 'rotate(-45)');

    // X Axis label
    svg.append('text')
        .attr('class', 'axis-label')
        .attr('x', width / 2)
        .attr('y', height + 50)
        .attr('text-anchor', 'middle')
        .attr('fill', '#666')
        .text('Data');

    // Y Axis
    const yAxis = d3.axisLeft(yScale)
        .ticks(6);

    svg.append('g')
        .attr('class', 'y-axis')
        .call(yAxis);

    // Y Axis label
    svg.append('text')
        .attr('class', 'axis-label')
        .attr('transform', 'rotate(-90)')
        .attr('x', -height / 2)
        .attr('y', -50)
        .attr('text-anchor', 'middle')
        .attr('fill', '#666')
        .text('Valore');

    // Title
    svg.append('text')
        .attr('class', 'chart-title')
        .attr('x', width / 2)
        .attr('y', -10)
        .attr('text-anchor', 'middle')
        .attr('font-size', '14px')
        .attr('font-weight', 'bold')
        .attr('fill', '#333')
        .text('Andamento Misurazioni');

    // Legend
    const legend = svg.append('g')
        .attr('class', 'legend')
        .attr('transform', `translate(${width + 10}, 0)`);

    series.forEach((s, idx) => {
        const legendRow = legend.append('g')
            .attr('transform', `translate(0, ${idx * 20})`);

        legendRow.append('rect')
            .attr('width', 12)
            .attr('height', 12)
            .attr('fill', colorScale(idx));

        legendRow.append('text')
            .attr('x', 18)
            .attr('y', 10)
            .attr('font-size', '11px')
            .attr('fill', '#333')
            .text(s.label);
    });
}

/**
 * Show D3 tooltip
 */
function showD3Tooltip(event, data) {
    let tooltip = d3.select('#d3-tooltip');

    if (tooltip.empty()) {
        tooltip = d3.select('body')
            .append('div')
            .attr('id', 'd3-tooltip')
            .style('position', 'absolute')
            .style('background', 'rgba(0, 0, 0, 0.8)')
            .style('color', 'white')
            .style('padding', '8px 12px')
            .style('border-radius', '4px')
            .style('font-size', '12px')
            .style('pointer-events', 'none')
            .style('z-index', '1000')
            .style('opacity', 0);
    }

    tooltip
        .html(`
            <strong>${data.label}</strong><br/>
            Valore: ${data.value}<br/>
            Data: ${data.timestamp}
        `)
        .style('left', (event.pageX + 10) + 'px')
        .style('top', (event.pageY - 10) + 'px')
        .transition()
        .duration(200)
        .style('opacity', 1);
}

/**
 * Hide D3 tooltip
 */
function hideD3Tooltip() {
    d3.select('#d3-tooltip')
        .transition()
        .duration(200)
        .style('opacity', 0);
}

/**
 * Aggiorna la tabella misurazioni
 */
function updateMeasurementsTable(measurements) {
    const tbody = document.getElementById('measurements-tbody');
    const actionsHeader = document.getElementById('actions-header');

    const canEdit = isAuthenticated() && canEditStation(currentStation.id);

    // Mostra colonna azioni se può modificare
    actionsHeader.style.display = canEdit ? 'table-cell' : 'none';

    if (measurements.length === 0) {
        tbody.innerHTML = `
            <tr>
                <td colspan="${canEdit ? 4 : 3}" class="no-data">
                    Nessuna misurazione trovata per i filtri selezionati
                </td>
            </tr>
        `;
        return;
    }

    // Ordina per timestamp decrescente (più recenti prima)
    const sorted = [...measurements].sort((a, b) =>
        new Date(b.timestamp) - new Date(a.timestamp)
    );

    // Mostra solo le prime 50
    const displayed = sorted.slice(0, 50);

    tbody.innerHTML = displayed.map(m => {
        const measureType = currentStation.measure_types.find(mt => mt.id === m.measure_type_id);
        const tipo = measureType ? measureTypeName(measureType) : `Tipo ${m.measure_type_id}`;
        const date = new Date(m.timestamp);

        return `
            <tr>
                <td>${date.toLocaleString('it-IT')}</td>
                <td>${tipo}</td>
                <td>${m.value.toFixed(2)}</td>
                ${canEdit ? `
                    <td>
                        <button
                            class="btn-danger"
                            onclick="window.dashboard.handleDeleteMeasurement(${currentStation.id}, ${m.measure_type_id}, '${m.timestamp}')"
                            title="Elimina misurazione">
                            Elimina
                        </button>
                    </td>
                ` : ''}
            </tr>
        `;
    }).join('');

    if (sorted.length > 50) {
        const row = document.createElement('tr');
        row.innerHTML = `
            <td colspan="${canEdit ? 4 : 3}" class="no-data">
                Mostrate ${displayed.length} di ${sorted.length} misurazioni
            </td>
        `;
        tbody.appendChild(row);
    }
}

/**
 * Aggiorna i permessi di modifica UI
 */
function updateEditPermissions(stationId) {
    const canEdit = isAuthenticated() && canEditStation(stationId);
    const addSection = document.getElementById('add-measurement-section');

    if (canEdit) {
        addSection.style.display = 'block';

        // Imposta timestamp di default a ora
        const now = new Date();
        document.getElementById('add-timestamp').value = formatDateTimeLocal(now);
    } else {
        addSection.style.display = 'none';
    }
}

/**
 * Gestisce l'aggiunta di una misurazione
 */
async function handleAddMeasurement(event) {
    event.preventDefault();

    if (!currentStation) return;

    const measureTypeId = parseInt(document.getElementById('add-measure-type').value);
    const value = parseFloat(document.getElementById('add-value').value);
    const timestamp = document.getElementById('add-timestamp').value;

    if (!measureTypeId || isNaN(value) || !timestamp) {
        alert('Compila tutti i campi');
        return;
    }

    try {
        const measurementData = {
            measure_type_id: measureTypeId,
            value: value,
            timestamp: new Date(timestamp).toISOString()
        };

        await createMeasurement(currentStation.id, measurementData);

        showMessage('Misurazione aggiunta con successo!', 'success');

        // Reset form
        document.getElementById('add-measurement-form').reset();
        document.getElementById('add-timestamp').value = formatDateTimeLocal(new Date());

        // Ricarica misurazioni
        await loadMeasurements();

    } catch (error) {
        console.error('Errore handleAddMeasurement:', error);
        showMessage('Errore: ' + error.message, 'error');
    }
}

/**
 * Gestisce l'eliminazione di una misurazione
 */
async function handleDeleteMeasurement(stationId, measureTypeId, timestamp) {
    if (!confirm('Sei sicuro di voler eliminare questa misurazione?')) {
        return;
    }

    try {
        await deleteMeasurement(stationId, measureTypeId, timestamp);

        showMessage('Misurazione eliminata', 'success');

        // Ricarica misurazioni
        await loadMeasurements();

    } catch (error) {
        console.error('Errore handleDeleteMeasurement:', error);
        showMessage('Errore: ' + error.message, 'error');
    }
}

// Export functions for global access (onclick handlers)
window.dashboard = {
    handleStationChange,
    loadMeasurements,
    handleAddMeasurement,
    handleDeleteMeasurement
};
