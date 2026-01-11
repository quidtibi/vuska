/**
 * D3 Charts Component
 * Pure D3.js visualization for time-series data
 */

import { measureTypeName, measureTypeKey, inferUnitFromLabel } from '../core/utils.js';
import { PARAM_CONFIG } from '../core/config.js';

/**
 * Render D3 charts for a station
 * @param {Object} station - Station object with groupedSamples
 */
export function renderD3Charts(station) {
    // Render default chart (temperatura)
    drawD3Chart(station, 'temperatura');
}

/**
 * Switch between chart types
 * @param {Object} station - Station object
 * @param {string} chartType - Chart type (temperatura, umidita, pressione)
 */
export function switchChart(station, chartType) {
    // Update active tab
    document.querySelectorAll('.chart-tab').forEach(tab => {
        tab.classList.remove('active');
        if (tab.dataset.chartType === chartType) {
            tab.classList.add('active');
        }
    });

    // Redraw chart
    drawD3Chart(station, chartType);
}

/**
 * Draw D3 chart for a specific type
 * @param {Object} station - Station object
 * @param {string} chartType - Chart type
 */
function drawD3Chart(station, chartType) {
    const container = document.getElementById('d3-chart-container');
    if (!container) return;

    // Clear container
    container.innerHTML = '';

    if (!station || !station.groupedSamples) {
        container.innerHTML = '<div style="text-align: center; padding: 2rem; color: #666;">Nessun dato disponibile</div>';
        return;
    }

    // Find corresponding measure_type
    const measureType = findMeasureTypeForChart(station, chartType);

    if (!measureType) {
        container.innerHTML = `<div style="text-align: center; padding: 2rem; color: #666;">Nessun sensore ${chartType} disponibile</div>`;
        return;
    }

    // Extract series from groupedSamples
    const grouped = station.groupedSamples;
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

    // Draw with D3
    createD3LineChart(container, data, chartType, measureType);
}

/**
 * Find the measure type corresponding to chart type
 * @param {Object} station - Station object
 * @param {string} chartType - Chart type
 * @returns {Object|null} Measure type object or null
 */
function findMeasureTypeForChart(station, chartType) {
    if (!station || !station.measure_types) {
        return null;
    }

    const matches = {
        temperatura: ['temperatura', 'temp', 'temperature'],
        umidita: ['umidita', 'humidity', 'umidità', 'humid'],
        pressione: ['pressione', 'pressure', 'press']
    };

    const matchTerms = matches[chartType] || [];

    return station.measure_types.find(mt => {
        const key = measureTypeKey(mt);
        return key && matchTerms.some(term => key.includes(term.toLowerCase()));
    });
}

/**
 * Create D3 line chart
 * @param {HTMLElement} container - Container element
 * @param {Array} data - Array of {timestamp, value} objects
 * @param {string} chartType - Chart type
 * @param {Object} measureType - Measure type object
 */
function createD3LineChart(container, data, chartType, measureType) {
    // Dimensions
    const margin = { top: 20, right: 30, bottom: 40, left: 60 };
    // Ensure minimum width even if container hasn't fully rendered
    const containerWidth = container.clientWidth || container.offsetWidth || 800;
    const width = Math.max(containerWidth - margin.left - margin.right, 600);
    const height = 300 - margin.top - margin.bottom;
    const now = new Date();

    // Create SVG
    const svg = d3.select(container)
        .append('svg')
        .attr('width', width + margin.left + margin.right)
        .attr('height', height + margin.top + margin.bottom)
        .append('g')
        .attr('transform', `translate(${margin.left},${margin.top})`);

    // Scale X (time)
    const xDomainStart = d3.min(data, d => d.timestamp);
    const xDomainEnd = now > xDomainStart ? now : new Date(xDomainStart.getTime() + 1000);
    const xScale = d3.scaleTime()
        .domain([xDomainStart, xDomainEnd])
        .range([0, width]);

    // Scale Y (value)
    const yExtent = d3.extent(data, d => d.value);
    const yPadding = (yExtent[1] - yExtent[0]) * 0.1 || 1;  // 10% padding, fallback if flat

    const yScale = d3.scaleLinear()
        .domain([yExtent[0] - yPadding, yExtent[1] + yPadding])
        .range([height, 0]);

    // Line
    const line = d3.line()
        .x(d => xScale(d.timestamp))
        .y(d => yScale(d.value))
        .curve(d3.curveMonotoneX);  // Smooth curve

    // Draw line
    svg.append('path')
        .datum(data)
        .attr('fill', 'none')
        .attr('stroke', '#2c5f8d')
        .attr('stroke-width', 2)
        .attr('d', line);

    // Points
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

            // Show value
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

    // X Axis
    const xAxis = d3.axisBottom(xScale)
        .ticks(6)
        .tickFormat(d3.timeFormat('%H:%M'));

    svg.append('g')
        .attr('transform', `translate(0,${height})`)
        .call(xAxis)
        .selectAll('text')
        .style('font-size', '11px');

    // Y Axis
    const yAxis = d3.axisLeft(yScale)
        .ticks(5);

    svg.append('g')
        .call(yAxis)
        .selectAll('text')
        .style('font-size', '11px');

    // Y Label
    svg.append('text')
        .attr('transform', 'rotate(-90)')
        .attr('y', -margin.left + 15)
        .attr('x', -height / 2)
        .attr('text-anchor', 'middle')
        .style('font-size', '12px')
        .style('font-weight', '500')
        .text(`${measureTypeName(measureType)} (${getUnit(chartType)})`);

    // Grid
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
 * Get unit for chart type
 * @param {string} chartType - Chart type
 * @returns {string} Unit string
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
 * Render multi-station chart
 * @param {Object} multiStationData - Grouped data from multiple stations
 * @param {string} parameterType - Parameter type (temperatura, umidita, etc.)
 */
export function renderMultiStationChart(multiStationData, parameterType) {
    console.log('renderMultiStationChart called with parameterType:', parameterType, 'data:', multiStationData);

    const container = document.getElementById('multi-station-chart');

    if (!container) {
        console.error('Container not found!');
        return;
    }

    // Clear previous chart (but keep overlay controls)
    const overlay = document.getElementById('chart-controls-overlay');
    container.innerHTML = '';
    if (overlay) {
        container.appendChild(overlay);
    }

    if (!multiStationData || !multiStationData.data) {
        console.warn('No multi-station data available');
        const msg = document.createElement('div');
        msg.className = 'no-data-message';
        msg.textContent = 'Nessun dato disponibile';
        container.appendChild(msg);
        return;
    }

    console.log('Rendering chart for', Object.keys(multiStationData.data).length, 'stations');

    // Determine aggregation type (counter → bars, standard → lines)
    const paramConfig = PARAM_CONFIG;
    const aggregationType = paramConfig[parameterType]?.aggregationType || 'standard';
    const isCounter = aggregationType === 'counter';

    // Prepare dataset for D3: array of series
    const series = [];
    const stationColors = d3.scaleOrdinal(d3.schemeCategory10);

    Object.entries(multiStationData.data).forEach(([stationId, stationData], index) => {
        const metadata = stationData.metadata;
        const measurements = stationData.measurements;

        // Convert measurements to array of {timestamp, value}
        let points = Object.entries(measurements).map(([timestamp, measureTypes]) => {
            // Take first measure_type (we're filtering for one only)
            const value = Number(Object.values(measureTypes)[0]);
            return {
                timestamp: new Date(timestamp),
                value: value
            };
        })
        .filter(p => Number.isFinite(p.value))
        .sort((a, b) => a.timestamp - b.timestamp);

        // For counter (rain), calculate increments instead of cumulative values
        if (isCounter && points.length > 1) {
            const increments = [];
            console.log(`Station ${metadata.name}: processing ${points.length} rain samples`);
            for (let i = 1; i < points.length; i++) {
                const increment = points[i].value - points[i - 1].value;
                console.log(`  Sample ${i}: value=${points[i].value}, prev=${points[i - 1].value}, increment=${increment}`);
                // Include all non-negative increments (0 = no rain, >0 = rain)
                // Ignore only negative values (counter reset)
                if (increment >= 0) {
                    increments.push({
                        timestamp: points[i].timestamp,
                        value: increment,
                        cumulativeValue: points[i].value  // Keep cumulative value for tooltip
                    });
                }
            }
            console.log(`  Result: ${increments.length} data points (including ${increments.filter(x => x.value > 0).length} rain events)`);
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

    // Dimensions
    const margin = { top: 20, right: 80, bottom: 50, left: 60 };
    // Ensure minimum width even if container hasn't fully rendered
    const containerWidth = container.clientWidth || container.offsetWidth || 1000;
    const width = Math.max(containerWidth - margin.left - margin.right, 800);
    const height = 500 - margin.top - margin.bottom;

    // SVG
    const svg = d3.select(container)
        .append('svg')
        .attr('width', width + margin.left + margin.right)
        .attr('height', height + margin.top + margin.bottom)
        .append('g')
        .attr('transform', `translate(${margin.left},${margin.top})`);

    // Scales
    const allPoints = series.flatMap(s => s.points);
    const xExtent = d3.extent(allPoints, d => d.timestamp);
    const yExtent = d3.extent(allPoints, d => d.value);
    const now = new Date();
    const xDomainStart = xExtent[0] || now;
    const xDomainEnd = now > xDomainStart ? now : new Date(xDomainStart.getTime() + 1000);

    const xScale = d3.scaleTime()
        .domain([xDomainStart, xDomainEnd])
        .range([0, width]);

    // For counter, start from 0 (increments always >= 0)
    const yMin = isCounter ? 0 : yExtent[0] * 0.95;
    const yMax = isCounter ? yExtent[1] * 1.1 : yExtent[1] * 1.05;

    const yScale = d3.scaleLinear()
        .domain([yMin, yMax])
        .range([height, 0]);

    // Axes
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

    // Render bar chart (counter) or line chart (standard)
    if (isCounter) {
        renderBarChart(svg, series, xScale, yScale, height, parameterType);
    } else {
        renderLineChart(svg, series, xScale, yScale);
    }

    // Legend - populate the legend content div
    const legendContent = document.getElementById('legend-content');
    if (legendContent) {
        legendContent.innerHTML = series.map(s => `
            <div class="legend-item">
                <span class="legend-color" style="background-color: ${s.color}"></span>
                <span class="legend-label">${s.stationName}</span>
            </div>
        `).join('');
    }

    // Axis labels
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

    // Save parameterType for use in tooltips
    container.dataset.parameterType = parameterType;
}

/**
 * Render line chart for standard data
 * @param {Object} svg - D3 SVG selection
 * @param {Array} series - Array of series objects
 * @param {Function} xScale - X scale function
 * @param {Function} yScale - Y scale function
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

        // Points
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
 * Render bar chart for counter data (rain)
 * @param {Object} svg - D3 SVG selection
 * @param {Array} series - Array of series objects
 * @param {Function} xScale - X scale function
 * @param {Function} yScale - Y scale function
 * @param {number} height - Chart height
 * @param {string} parameterType - Parameter type for tooltip
 */
function renderBarChart(svg, series, xScale, yScale, height, parameterType) {
    // Calculate bar width based on number of points and stations
    const allTimestamps = [...new Set(series.flatMap(s => s.points.map(p => p.timestamp.getTime())))].sort();

    if (allTimestamps.length === 0) return;

    // Calculate available width for each bar group
    const xRange = xScale.range();
    const totalWidth = xRange[1] - xRange[0];

    // Space for each timestamp (group of side-by-side bars)
    const groupWidth = totalWidth / Math.max(allTimestamps.length, 1);

    // Width of each individual bar (divided among series, with margin)
    const barWidth = Math.max(8, (groupWidth / series.length) * 0.8);

    series.forEach((serie, serieIndex) => {
        // Offset to center the group and align bars side-by-side
        const groupOffset = -(series.length * barWidth) / 2;
        const offset = groupOffset + (serieIndex * barWidth);

        svg.selectAll(`.bar-${serie.stationId}`)
            .data(serie.points.filter(p => p.value > 0))  // Only render bars with actual rain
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
                showCounterTooltip(event, d, serie.stationName, parameterType);
            })
            .on('mouseout', function() {
                d3.select(this).attr('opacity', 0.7);
                hideChartTooltip();
            });
    });
}

/**
 * Show tooltip for counter data (with increment and cumulative value)
 * @param {Event} event - Mouse event
 * @param {Object} data - Data point
 * @param {string} stationName - Station name
 * @param {string} parameterType - Parameter type
 */
function showCounterTooltip(event, data, stationName, parameterType) {
    const paramConfig = PARAM_CONFIG;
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
 * Show tooltip on mouse over for multi-station chart
 * @param {Event} event - Mouse event
 * @param {Object} data - Data point
 * @param {string} stationName - Station name
 */
function showChartTooltip(event, data, stationName) {
    d3.select('body').append('div')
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
 * Hide chart tooltip
 */
function hideChartTooltip() {
    d3.selectAll('.chart-tooltip').remove();
}
