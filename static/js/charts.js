/**
 * Charts con D3.js per visualizzazione dati temporali
 */

let currentChartStation = null;
let currentChartType = 'temperatura';
let currentModalView = 'chart';  // 'chart' o 'table'

function measureTypeName(mt) {
    if (!mt) return '';
    return mt.name || `Tipo ${mt.id ?? ''}`;
}

function measureTypeKey(mt) {
    return (mt?.name || '').toString().toLowerCase();
}

/**
 * Renderizza i grafici D3 per una stazione
 */
function renderD3Charts(station) {
    currentChartStation = station;

    // Renderizza grafico di default (temperatura)
    drawD3Chart('temperatura');
}

/**
 * Switch tra grafici
 */
function switchChart(chartType) {
    currentChartType = chartType;

    // Aggiorna tab attivo
    document.querySelectorAll('.chart-tab').forEach(tab => {
        tab.classList.remove('active');
    });
    event.target.classList.add('active');

    // Ridisegna grafico
    drawD3Chart(chartType);
}

/**
 * Disegna grafico D3
 */
function drawD3Chart(chartType) {
    const container = document.getElementById('d3-chart-container');

    // Pulisci container
    container.innerHTML = '';

    if (!currentChartStation || !currentChartStation.groupedSamples) {
        container.innerHTML = '<div style="text-align: center; padding: 2rem; color: #666;">Nessun dato disponibile</div>';
        return;
    }

    // Trova measure_type corrispondente
    const measureType = findMeasureTypeForChart(chartType);

    if (!measureType) {
        container.innerHTML = `<div style="text-align: center; padding: 2rem; color: #666;">Nessun sensore ${chartType} disponibile</div>`;
        return;
    }

    // Estrai serie dal groupedSamples
    const grouped = currentChartStation.groupedSamples;
    const mtIndex = grouped.measure_types.findIndex(name =>
        name.toLowerCase() === measureType.name.toLowerCase()
    );

    if (mtIndex === -1) {
        container.innerHTML = `<div style="text-align: center; padding: 2rem; color: #666;">Nessun sensore ${chartType} disponibile</div>`;
        return;
    }

    const data = Object.entries(grouped.samples || {})
        .map(([ts, values]) => {
            const val = values[mtIndex];
            return { timestamp: new Date(ts), value: Number(val) };
        })
        .filter(d => Number.isFinite(d.value))
        .sort((a, b) => a.timestamp - b.timestamp);

    if (data.length === 0) {
        container.innerHTML = '<div style="text-align: center; padding: 2rem; color: #666;">Nessuna misurazione disponibile</div>';
        return;
    }

    // Disegna con D3
    createD3LineChart(container, data, chartType, measureType);
}

/**
 * Trova il measure type corrispondente al tipo di grafico
 */
function findMeasureTypeForChart(chartType) {
    if (!currentChartStation || !currentChartStation.measure_types) {
        return null;
    }

    const matches = {
        temperatura: ['temperatura', 'temp', 'temperature'],
        umidita: ['umidita', 'humidity', 'umidità', 'humid'],
        pressione: ['pressione', 'pressure', 'press']
    };

    const matchTerms = matches[chartType] || [];

    return currentChartStation.measure_types.find(mt => {
        const key = measureTypeKey(mt);
        return key && matchTerms.some(term => key.includes(term.toLowerCase()));
    });
}

/**
 * Crea line chart D3
 */
function createD3LineChart(container, data, chartType, measureType) {
    // Dimensioni
    const margin = { top: 20, right: 30, bottom: 40, left: 60 };
    const width = container.clientWidth - margin.left - margin.right;
    const height = 300 - margin.top - margin.bottom;

    // Crea SVG
    const svg = d3.select(container)
        .append('svg')
        .attr('width', width + margin.left + margin.right)
        .attr('height', height + margin.top + margin.bottom)
        .append('g')
        .attr('transform', `translate(${margin.left},${margin.top})`);

    // Scale X (tempo)
    const xScale = d3.scaleTime()
        .domain(d3.extent(data, d => d.timestamp))
        .range([0, width]);

    // Scale Y (valore)
    const yExtent = d3.extent(data, d => d.value);
    const yPadding = (yExtent[1] - yExtent[0]) * 0.1;  // 10% padding

    const yScale = d3.scaleLinear()
        .domain([yExtent[0] - yPadding, yExtent[1] + yPadding])
        .range([height, 0]);

    // Linea
    const line = d3.line()
        .x(d => xScale(d.timestamp))
        .y(d => yScale(d.value))
        .curve(d3.curveMonotoneX);  // Smooth curve

    // Disegna linea
    svg.append('path')
        .datum(data)
        .attr('fill', 'none')
        .attr('stroke', '#2c5f8d')
        .attr('stroke-width', 2)
        .attr('d', line);

    // Punti
    svg.selectAll('.dot')
        .data(data)
        .enter()
        .append('circle')
        .attr('class', 'dot')
        .attr('cx', d => xScale(d.timestamp))
        .attr('cy', d => yScale(d.value))
        .attr('r', 3)
        .attr('fill', '#2c5f8d')
        .attr('stroke', 'white')
        .attr('stroke-width', 1.5)
        .style('cursor', 'pointer')
        .on('mouseover', function(event, d) {
            // Tooltip
            d3.select(this)
                .attr('r', 5)
                .attr('fill', '#ff6600');

            // Mostra valore
            const tooltip = svg.append('g')
                .attr('class', 'tooltip')
                .attr('transform', `translate(${xScale(d.timestamp)},${yScale(d.value) - 10})`);

            tooltip.append('rect')
                .attr('x', -40)
                .attr('y', -30)
                .attr('width', 80)
                .attr('height', 25)
                .attr('fill', 'white')
                .attr('stroke', '#ccc')
                .attr('rx', 3);

            tooltip.append('text')
                .attr('text-anchor', 'middle')
                .attr('y', -15)
                .style('font-size', '12px')
                .style('font-weight', 'bold')
                .text(`${d.value.toFixed(1)} ${getUnit(chartType)}`);

            tooltip.append('text')
                .attr('text-anchor', 'middle')
                .attr('y', -3)
                .style('font-size', '10px')
                .style('fill', '#666')
                .text(d.timestamp.toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' }));
        })
        .on('mouseout', function() {
            d3.select(this)
                .attr('r', 3)
                .attr('fill', '#2c5f8d');

            svg.selectAll('.tooltip').remove();
        });

    // Asse X
    const xAxis = d3.axisBottom(xScale)
        .ticks(6)
        .tickFormat(d3.timeFormat('%H:%M'));

    svg.append('g')
        .attr('transform', `translate(0,${height})`)
        .call(xAxis)
        .selectAll('text')
        .style('font-size', '11px');

    // Asse Y
    const yAxis = d3.axisLeft(yScale)
        .ticks(5);

    svg.append('g')
        .call(yAxis)
        .selectAll('text')
        .style('font-size', '11px');

    // Label Y
    svg.append('text')
        .attr('transform', 'rotate(-90)')
        .attr('y', -margin.left + 15)
        .attr('x', -height / 2)
        .attr('text-anchor', 'middle')
        .style('font-size', '12px')
        .style('font-weight', '500')
        .text(`${measureTypeName(measureType)} (${getUnit(chartType)})`);

    // Griglia
    svg.append('g')
        .attr('class', 'grid')
        .attr('opacity', 0.1)
        .call(d3.axisLeft(yScale)
            .ticks(5)
            .tickSize(-width)
            .tickFormat('')
        );
}

/**
 * Ottieni unità di misura per tipo
 */
function getUnit(chartType) {
    const units = {
        temperatura: '°C',
        umidita: '%',
        pressione: 'hPa'
    };
    return units[chartType] || '';
}

/**
 * Mostra form aggiunta misurazione
 */
function showAddMeasurementForm() {
    if (!currentChartStation) return;

    const modal = document.getElementById('add-measurement-modal');
    const select = document.getElementById('add-measure-type');

    // Popola select con measure types della stazione
    select.innerHTML = currentChartStation.measure_types.map(mt => `
        <option value="${mt.id}">
            ${measureTypeName(mt)}
        </option>
    `).join('');

    // Imposta timestamp a ora
    const now = new Date();
    const year = now.getFullYear();
    const month = String(now.getMonth() + 1).padStart(2, '0');
    const day = String(now.getDate()).padStart(2, '0');
    const hours = String(now.getHours()).padStart(2, '0');
    const minutes = String(now.getMinutes()).padStart(2, '0');

    document.getElementById('add-timestamp').value = `${year}-${month}-${day}T${hours}:${minutes}`;

    modal.style.display = 'flex';
}

/**
 * Chiude modal aggiunta misurazione
 */
function closeAddMeasurementModal() {
    document.getElementById('add-measurement-modal').style.display = 'none';
}

/**
 * Gestisce submit form aggiunta misurazione
 */
async function handleAddMeasurement(event) {
    event.preventDefault();

    if (!currentChartStation) return;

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

        await createMeasurement(currentChartStation.id, measurementData);

        showMessage('Misurazione aggiunta con successo!', 'success');

        // Chiudi modal
        closeAddMeasurementModal();

        // Ricarica dati
        await refreshData();

        // Riapri modal stazione con dati aggiornati
        const updatedStation = stationsData.find(s => s.id === currentChartStation.id);
        if (updatedStation) {
            openStationModal(updatedStation);
        }

    } catch (error) {
        console.error('Errore handleAddMeasurement:', error);
        showMessage('Errore: ' + error.message, 'error');
    }
}

/**
 * Mostra gestione misurazioni (tabella con possibilità di eliminare)
 */
function showManageMeasurements() {
    // TODO: Implementare modal con tabella misurazioni e possibilità di eliminare
    alert('Funzionalità in arrivo: tabella con possibilità di eliminare misurazioni non consolidate');
}

/**
 * Renderizza grafico D3 con serie multiple (una per stazione)
 * @param {Object} multiStationData - Dati raggruppati per stazione
 * @param {string} parameterType - Tipo di parametro (temperatura, pioggia, ecc.)
 */
function renderMultiStationChart(multiStationData, parameterType) {
    const container = document.getElementById('multi-station-chart');
    const legendPanel = document.getElementById('chart-legend-panel');

    // Clear precedente
    container.innerHTML = '';
    legendPanel.innerHTML = '';

    if (!multiStationData || !multiStationData.data) {
        container.innerHTML = '<div class="no-data-message">Nessun dato disponibile</div>';
        return;
    }

    // Determina tipo di aggregazione (counter → barre, standard → linee)
    // Usa window.PARAM_CONFIG per accedere alla configurazione globale da map.js
    const paramConfig = window.PARAM_CONFIG || PARAM_CONFIG || {};
    const aggregationType = paramConfig[parameterType]?.aggregationType || 'standard';
    const isCounter = aggregationType === 'counter';

    // Prepara dataset per D3: array di serie
    const series = [];
    const stationColors = d3.scaleOrdinal(d3.schemeCategory10);

    Object.entries(multiStationData.data).forEach(([stationId, stationData], index) => {
        const metadata = stationData.metadata;
        const measurements = stationData.measurements;

        // Converti measurements in array di {timestamp, value}
        let points = Object.entries(measurements).map(([timestamp, measureTypes]) => {
            // Prendi primo measure_type (stiamo filtrando per uno solo)
            const value = Object.values(measureTypes)[0];
            return {
                timestamp: new Date(timestamp),
                value: value
            };
        }).sort((a, b) => a.timestamp - b.timestamp);

        // Per counter (pioggia), calcola incrementi invece di valori cumulativi
        if (isCounter && points.length > 1) {
            const increments = [];
            for (let i = 1; i < points.length; i++) {
                const increment = points[i].value - points[i - 1].value;
                // Ignora valori negativi (reset del contatore)
                if (increment >= 0) {
                    increments.push({
                        timestamp: points[i].timestamp,
                        value: increment,
                        cumulativeValue: points[i].value  // Mantieni anche il valore cumulativo per tooltip
                    });
                }
            }
            points = increments;
        }

        if (points.length > 0) {
            series.push({
                stationId: stationId,
                stationName: metadata.name,
                color: stationColors(index),
                points: points
            });
        }
    });

    if (series.length === 0) {
        container.innerHTML = '<div class="no-data-message">Nessun dato nel periodo selezionato</div>';
        return;
    }

    // Dimensioni
    const margin = {top: 20, right: 80, bottom: 50, left: 60};
    const width = container.clientWidth - margin.left - margin.right;
    const height = 500 - margin.top - margin.bottom;

    // SVG
    const svg = d3.select(container)
        .append('svg')
        .attr('width', width + margin.left + margin.right)
        .attr('height', height + margin.top + margin.bottom)
        .append('g')
        .attr('transform', `translate(${margin.left},${margin.top})`);

    // Scale
    const allPoints = series.flatMap(s => s.points);
    const xExtent = d3.extent(allPoints, d => d.timestamp);
    const yExtent = d3.extent(allPoints, d => d.value);

    const xScale = d3.scaleTime()
        .domain(xExtent)
        .range([0, width]);

    // Per counter, parti da 0 (incrementi sempre >= 0)
    const yMin = isCounter ? 0 : yExtent[0] * 0.95;
    const yMax = isCounter ? yExtent[1] * 1.1 : yExtent[1] * 1.05;

    const yScale = d3.scaleLinear()
        .domain([yMin, yMax])
        .range([height, 0]);

    // Assi
    const xAxis = d3.axisBottom(xScale)
        .ticks(6)
        .tickFormat(d3.timeFormat('%H:%M'));

    const yAxis = d3.axisLeft(yScale)
        .ticks(8);

    svg.append('g')
        .attr('class', 'x-axis')
        .attr('transform', `translate(0,${height})`)
        .call(xAxis);

    svg.append('g')
        .attr('class', 'y-axis')
        .call(yAxis);

    // Renderizza grafico a barre (counter) o linee (standard)
    if (isCounter) {
        // Grafico a barre per counter (pioggia)
        renderBarChart(svg, series, xScale, yScale, height);
    } else {
        // Grafico a linee per standard (temperatura, umidità, ecc.)
        renderLineChart(svg, series, xScale, yScale);
    }

    // Leggenda
    legendPanel.innerHTML = '<h3>Stazioni</h3>' +
        series.map(s => `
            <div class="legend-item">
                <span class="legend-color" style="background-color: ${s.color}"></span>
                <span class="legend-label">${s.stationName}</span>
            </div>
        `).join('');

    // Label assi
    svg.append('text')
        .attr('class', 'axis-label')
        .attr('x', width / 2)
        .attr('y', height + 40)
        .attr('text-anchor', 'middle')
        .text('Ora');

    const yAxisLabel = isCounter
        ? 'Incremento ' + (paramConfig[parameterType]?.label || 'Valore')
        : paramConfig[parameterType]?.label || 'Valore';

    svg.append('text')
        .attr('class', 'axis-label')
        .attr('transform', 'rotate(-90)')
        .attr('x', -height / 2)
        .attr('y', -45)
        .attr('text-anchor', 'middle')
        .text(yAxisLabel);

    // Salva parameterType per uso nei tooltip
    container.dataset.parameterType = parameterType;
}

/**
 * Renderizza grafico a linee per dati standard
 */
function renderLineChart(svg, series, xScale, yScale) {
    const line = d3.line()
        .x(d => xScale(d.timestamp))
        .y(d => yScale(d.value))
        .curve(d3.curveMonotoneX);  // Smooth line

    series.forEach(serie => {
        svg.append('path')
            .datum(serie.points)
            .attr('class', 'line-series')
            .attr('fill', 'none')
            .attr('stroke', serie.color)
            .attr('stroke-width', 2)
            .attr('d', line);

        // Punti
        svg.selectAll(`.dot-${serie.stationId}`)
            .data(serie.points)
            .enter()
            .append('circle')
            .attr('class', `dot dot-${serie.stationId}`)
            .attr('cx', d => xScale(d.timestamp))
            .attr('cy', d => yScale(d.value))
            .attr('r', 3)
            .attr('fill', serie.color)
            .on('mouseover', function(event, d) {
                showChartTooltip(event, d, serie.stationName);
            })
            .on('mouseout', hideChartTooltip);
    });
}

/**
 * Renderizza grafico a barre per dati counter (pioggia)
 */
function renderBarChart(svg, series, xScale, yScale, height) {
    // Calcola larghezza barre in base al numero di punti e stazioni
    const allTimestamps = [...new Set(series.flatMap(s => s.points.map(p => p.timestamp.getTime())))].sort();

    if (allTimestamps.length === 0) return;

    // Calcola larghezza disponibile per ogni gruppo di barre
    const xRange = xScale.range();
    const totalWidth = xRange[1] - xRange[0];

    // Spazio per ogni timestamp (gruppo di barre affiancate)
    const groupWidth = totalWidth / Math.max(allTimestamps.length, 1);

    // Larghezza di ogni singola barra (divisa tra le serie, con margine)
    const barWidth = Math.max(8, (groupWidth / series.length) * 0.8);

    series.forEach((serie, serieIndex) => {
        // Offset per centrare il gruppo e affiancare le barre
        const groupOffset = -(series.length * barWidth) / 2;
        const offset = groupOffset + (serieIndex * barWidth);

        svg.selectAll(`.bar-${serie.stationId}`)
            .data(serie.points)
            .enter()
            .append('rect')
            .attr('class', `bar bar-${serie.stationId}`)
            .attr('x', d => xScale(d.timestamp) + offset)
            .attr('y', d => yScale(d.value))
            .attr('width', barWidth)
            .attr('height', d => height - yScale(d.value))
            .attr('fill', serie.color)
            .attr('opacity', 0.7)
            .on('mouseover', function(event, d) {
                d3.select(this).attr('opacity', 1);
                showCounterTooltip(event, d, serie.stationName);
            })
            .on('mouseout', function() {
                d3.select(this).attr('opacity', 0.7);
                hideChartTooltip();
            });
    });
}

/**
 * Mostra tooltip per dati counter (con incremento e valore cumulativo)
 */
function showCounterTooltip(event, data, stationName) {
    // Ottieni parametro dal container
    const container = document.getElementById('multi-station-chart');
    const parameterType = container.dataset.parameterType;
    const paramConfig = window.PARAM_CONFIG || {};
    const unit = paramConfig[parameterType]?.unit || '';

    const cumulativeText = data.cumulativeValue !== undefined
        ? `<br>Cumulativo: ${data.cumulativeValue.toFixed(2)} ${unit}`
        : '';

    d3.select('body').append('div')
        .attr('class', 'chart-tooltip')
        .style('position', 'absolute')
        .style('left', (event.pageX + 10) + 'px')
        .style('top', (event.pageY - 10) + 'px')
        .html(`
            <strong>${stationName}</strong><br>
            ${data.timestamp.toLocaleString('it-IT')}<br>
            Incremento: ${data.value.toFixed(2)} ${unit}${cumulativeText}
        `);
}

/**
 * Mostra tooltip al passaggio del mouse sul grafico multi-stazione
 */
function showChartTooltip(event, data, stationName) {
    const tooltip = d3.select('body').append('div')
        .attr('class', 'chart-tooltip')
        .style('position', 'absolute')
        .style('left', (event.pageX + 10) + 'px')
        .style('top', (event.pageY - 10) + 'px')
        .html(`
            <strong>${stationName}</strong><br>
            ${data.timestamp.toLocaleString('it-IT')}<br>
            Valore: ${data.value.toFixed(2)}
        `);
}

/**
 * Nascondi tooltip del grafico
 */
function hideChartTooltip() {
    d3.selectAll('.chart-tooltip').remove();
}

/**
 * Passa tra vista grafico e vista tabella nel modal stazione
 */
function switchModalView(view) {
    currentModalView = view;

    const chartContainer = document.getElementById('chart-view-container');
    const tableContainer = document.getElementById('table-view-container');
    const chartViewBtn = document.getElementById('chart-view-btn');
    const tableViewBtn = document.getElementById('table-view-btn');

    if (view === 'chart') {
        // Mostra grafico, nascondi tabella
        chartContainer.style.display = 'block';
        tableContainer.style.display = 'none';
        chartViewBtn.classList.add('active');
        tableViewBtn.classList.remove('active');

        // Ridisegna grafico (in caso il container fosse stato nascosto)
        if (currentChartStation) {
            drawD3Chart(currentChartType);
        }
    } else {
        // Mostra tabella, nascondi grafico
        chartContainer.style.display = 'none';
        tableContainer.style.display = 'block';
        chartViewBtn.classList.remove('active');
        tableViewBtn.classList.add('active');

        // Renderizza tabella raggruppata
        if (currentChartStation) {
            renderGroupedTable();
        }
    }
}
