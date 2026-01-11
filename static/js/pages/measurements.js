/**
 * Measurements page - Manage and view station measurements
 */

import { getToken, isAuthenticated, loadCurrentUser, canEditStation } from '../auth.js';
import { getStations, getStation, getMeasureTypes, getSamples, batchDeleteMeasurements, uploadExternalFile } from '../api.js';
import { showMessage } from '../core/utils.js';

// Page state
let currentPage = 0;
const pageSize = 100;
let groupedData = {};  // Grouped data: {timestamp: [values]}
let measureTypeSlugs = [];  // Ordered list of measure type slugs
let timestamps = [];   // Array of sorted timestamps
let selectedTimestamps = new Set();  // Selected timestamps
let currentUser = null;
let userStations = [];
let measureTypes = [];
let currentStation = null;

/**
 * Initialize the page
 */
export async function init() {
    try {
        // Try to load user (optional - page works without authentication)
        if (isAuthenticated()) {
            try {
                currentUser = await loadCurrentUser();
            } catch (error) {
                console.warn('Could not load user:', error);
                currentUser = null;
            }
        }

        // Load stations
        await loadStations();

        // Load measure types
        await loadMeasureTypes();

        // Setup event listeners
        setupEventListeners();

        // Preload date filters with default values
        preloadDateFilters();

        // Show initial message
        showInitialTableMessage();

        // Hide edit actions if not authenticated or no permissions
        updateEditActionsVisibility();
    } catch (error) {
        showMessage('Errore: ' + error.message, 'error');
    }
}

/**
 * Setup event listeners for the page
 */
function setupEventListeners() {
    // Tab switching
    const tabButtons = document.querySelectorAll('.measurement-tab');
    tabButtons.forEach(button => {
        button.addEventListener('click', () => {
            const tabName = button.dataset.tab;

            // Update active tab button
            tabButtons.forEach(btn => btn.classList.remove('active'));
            button.classList.add('active');

            // Update active tab content
            document.querySelectorAll('.tab-content').forEach(content => {
                content.classList.remove('active');
            });
            document.getElementById(`tab-${tabName}`).classList.add('active');

            // Reset pagination and reload
            currentPage = 0;
            loadMeasurements();
        });
    });

    // Real-time tab: Station select change
    document.getElementById('stationSelect').addEventListener('change', async () => {
        currentPage = 0;
        await loadMeasurements();
    });

    // Real-time tab: Measure type change
    document.getElementById('measureTypeSelect').addEventListener('change', () => {
        currentPage = 0;
        loadMeasurements();
    });

    // Consolidated tab: Station select change
    document.getElementById('stationSelectConsolidated').addEventListener('change', async () => {
        currentPage = 0;
        await loadMeasurements();
    });

    // Consolidated tab: Interval type change
    document.getElementById('intervalTypeSelect').addEventListener('change', () => {
        currentPage = 0;
        loadMeasurements();
    });

    // Consolidated tab: Measure type change
    document.getElementById('measureTypeSelectConsolidated').addEventListener('change', () => {
        currentPage = 0;
        loadMeasurements();
    });

    // Drag and drop for file upload
    const dropZone = document.getElementById('dropZone');

    dropZone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropZone.classList.add('drag-over');
    });

    dropZone.addEventListener('dragleave', () => {
        dropZone.classList.remove('drag-over');
    });

    dropZone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropZone.classList.remove('drag-over');

        const files = e.dataTransfer.files;
        if (files.length > 0) {
            handleUploadFile(files[0]);
        }
    });
}

/**
 * Load available stations for the user
 */
async function loadStations() {
    const stations = await getStations();
    userStations = stations;

    const stationsHtml = stations.map(s =>
        `<option value="${s.id}">${s.name}</option>`
    ).join('');

    // Populate both selects
    const selectRealtime = document.getElementById('stationSelect');
    const selectConsolidated = document.getElementById('stationSelectConsolidated');

    selectRealtime.innerHTML = stationsHtml;
    selectConsolidated.innerHTML = stationsHtml;

    if (stations.length > 0) {
        selectRealtime.value = stations[0].id;
        selectConsolidated.value = stations[0].id;
        await loadCurrentStation();
    }
}

/**
 * Load current selected station details
 */
async function loadCurrentStation() {
    // Get station ID from active tab
    const activeTab = document.querySelector('.tab-content.active');
    const isRealtime = activeTab && activeTab.id === 'tab-realtime';

    const stationId = isRealtime
        ? document.getElementById('stationSelect').value
        : document.getElementById('stationSelectConsolidated').value;

    if (!stationId) return;

    currentStation = await getStation(stationId);

    // Update edit actions visibility based on new station
    updateEditActionsVisibility();
}

/**
 * Load all measure types
 */
async function loadMeasureTypes() {
    measureTypes = await getMeasureTypes();

    const measureTypesHtml = '<option value="">Tutti</option>' +
        measureTypes.map(mt =>
            `<option value="${mt.id}">${mt.name}</option>`
        ).join('');

    // Populate both selects
    document.getElementById('measureTypeSelect').innerHTML = measureTypesHtml;
    document.getElementById('measureTypeSelectConsolidated').innerHTML = measureTypesHtml;
}

/**
 * Load measurements for current station and filters
 */
async function loadMeasurements() {
    // Determine active tab
    const activeTab = document.querySelector('.tab-content.active');
    const isRealtime = activeTab && activeTab.id === 'tab-realtime';

    // Get values based on active tab
    let stationId, measureTypeId, intervalTypeValue, startDate, endDate;

    if (isRealtime) {
        // Real-time tab
        stationId = document.getElementById('stationSelect').value;
        measureTypeId = document.getElementById('measureTypeSelect').value;

        const startDateInput = document.getElementById('startDateRealtime').value;
        const endDateInput = document.getElementById('endDateRealtime').value;

        // Require both dates for real-time
        if (!startDateInput || !endDateInput) {
            showMessage('Seleziona sia la data di inizio che la data di fine', 'error');
            const tbody = document.getElementById('tableBody');
            tbody.innerHTML = '<tr><td colspan="10" style="text-align: center; padding: 40px; color: var(--text-light);">Seleziona un intervallo di date (data inizio e data fine) e clicca "Carica"</td></tr>';
            return;
        }

        startDate = new Date(startDateInput).toISOString();
        endDate = new Date(endDateInput).toISOString();
        intervalTypeValue = null; // Always raw for real-time
    } else {
        // Consolidated tab
        stationId = document.getElementById('stationSelectConsolidated').value;
        measureTypeId = document.getElementById('measureTypeSelectConsolidated').value;
        intervalTypeValue = document.getElementById('intervalTypeSelect').value;

        const startDateInput = document.getElementById('startDate').value;
        const endDateInput = document.getElementById('endDate').value;

        // Require both dates for consolidated
        if (!startDateInput || !endDateInput) {
            showMessage('Per visualizzare dati consolidati, seleziona sia la data di inizio che la data di fine', 'error');
            // Show helpful message in table
            const tbody = document.getElementById('tableBody');
            tbody.innerHTML = '<tr><td colspan="10" style="text-align: center; padding: 40px; color: var(--text-light);">Seleziona un intervallo di date (data inizio e data fine) e clicca "Carica"</td></tr>';
            return;
        }

        startDate = new Date(startDateInput).toISOString();
        endDate = new Date(endDateInput).toISOString();
    }

    if (!stationId) return;

    await loadCurrentStation();  // Ensure we have the station's measure_types

    const params = {
        skip: currentPage * pageSize,
        limit: pageSize,
        start_date: startDate,
        end_date: endDate
    };

    // Add interval_type if specified (only for consolidated tab)
    if (intervalTypeValue !== null && intervalTypeValue !== '') {
        params.interval_type = parseInt(intervalTypeValue);
    }

    if (measureTypeId) {
        params.measure_type_id = measureTypeId;
    }

    try {
        // getSamples expects station slug, not ID
        const stationSlug = currentStation.slug;
        const result = await getSamples(stationSlug, params);

        // Save GroupedSamples format
        // result is { measure_types: ["temp", "hum", ...], samples: {timestamp: [20.5, 75.3, ...]} }
        measureTypeSlugs = result.measure_types || [];
        groupedData = result.samples || {};
        timestamps = Object.keys(groupedData).sort((a, b) => new Date(b) - new Date(a));

        renderTable();
        updatePaginationButtons();
    } catch (error) {
        showMessage('Errore: ' + error.message, 'error');
        console.error('Error details:', error);
    }
}

/**
 * Show initial table message
 */
function showInitialTableMessage() {
    const thead = document.getElementById('tableHead');
    const tbody = document.getElementById('tableBody');

    thead.innerHTML = '<tr><th>Timestamp</th></tr>';
    tbody.innerHTML = '<tr><td style="text-align: center; padding: 40px; color: var(--text-light);">Seleziona una stazione e clicca "Carica" per visualizzare i dati</td></tr>';
}

/**
 * Preload date filter fields with default values
 * Start date: beginning of current year
 * End date: current time
 */
function preloadDateFilters() {
    const now = new Date();

    // Format for datetime-local input using UTC values: YYYY-MM-DDTHH:MM
    const formatDateTimeLocalUTC = (date) => {
        const year = date.getUTCFullYear();
        const month = String(date.getUTCMonth() + 1).padStart(2, '0');
        const day = String(date.getUTCDate()).padStart(2, '0');
        const hours = String(date.getUTCHours()).padStart(2, '0');
        const minutes = String(date.getUTCMinutes()).padStart(2, '0');
        return `${year}-${month}-${day}T${hours}:${minutes}`;
    };

    const formatDateTimeLocal = (date) => {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    const hours = String(date.getHours()).padStart(2, '0');
    const minutes = String(date.getMinutes()).padStart(2, '0');
    return `${year}-${month}-${day}T${hours}:${minutes}`;
    };

    const yearStartUTC = new Date(Date.UTC(now.getFullYear(), 0, 1, 0, 0, 0));
    const startDateFormatted = formatDateTimeLocal(yearStartUTC);
    const endDateFormatted = formatDateTimeLocal(now);

    // Set values for real-time tab
    const startDateRealtime = document.getElementById('startDateRealtime');
    const endDateRealtime = document.getElementById('endDateRealtime');
    if (startDateRealtime) startDateRealtime.value = startDateFormatted;
    if (endDateRealtime) endDateRealtime.value = endDateFormatted;

    // Set values for consolidated tab
    const startDate = document.getElementById('startDate');
    const endDate = document.getElementById('endDate');
    if (startDate) startDate.value = startDateFormatted;
    if (endDate) endDate.value = endDateFormatted;
}

/**
 * Render the measurements table
 */
function renderTable() {
    if (!currentStation) return;

    const thead = document.getElementById('tableHead');
    const tbody = document.getElementById('tableBody');

    // Check if user can edit
    const canEdit = currentStation && isAuthenticated() && canEditStation(currentStation.id);

    if (timestamps.length === 0) {
        const colspan = measureTypeSlugs.length + (canEdit ? 2 : 1);
        thead.innerHTML = `<tr><th colspan="${colspan}" style="text-align: center; padding: 40px;">Nessuna misurazione trovata</th></tr>`;
        tbody.innerHTML = '';
        return;
    }

    // Build header from measure_types slugs returned by API
    // Map slugs to readable names from global measureTypes
    const headerCells = measureTypeSlugs.map(slug => {
        const mt = measureTypes.find(m => m.slug === slug);
        const name = mt ? mt.name : slug;
        return `<th>${name}</th>`;
    }).join('');

    // Checkbox column only if can edit
    const checkboxHeader = canEdit
        ? '<th><input type="checkbox" id="selectAllCheckbox" onchange="window.measurementsPage.toggleSelectAll()"></th>'
        : '';

    thead.innerHTML = `
        <tr>
            ${checkboxHeader}
            <th>Timestamp</th>
            ${headerCells}
        </tr>
    `;

    // Build rows - values are in array format aligned to measureTypeSlugs order
    tbody.innerHTML = timestamps.map(ts => {
        const checked = selectedTimestamps.has(ts) ? 'checked' : '';
        const date = new Date(ts);
        const values = groupedData[ts] || [];

        const valueCells = values.map(value => {
            return `<td>${value !== null && value !== undefined ? value.toFixed(2) : '-'}</td>`;
        }).join('');

        // Checkbox cell only if can edit
        const checkboxCell = canEdit
            ? `<td><input type="checkbox" class="checkbox" ${checked} onchange="window.measurementsPage.toggleSelect('${ts}')"></td>`
            : '';

        return `
            <tr>
                ${checkboxCell}
                <td>${date.toLocaleString('it-IT')}</td>
                ${valueCells}
            </tr>
        `;
    }).join('');

    updateSelectedCount();
}

/**
 * Toggle selection of a single timestamp
 */
function toggleSelect(timestamp) {
    if (selectedTimestamps.has(timestamp)) {
        selectedTimestamps.delete(timestamp);
    } else {
        selectedTimestamps.add(timestamp);
    }
    updateSelectedCount();
}

/**
 * Toggle select all timestamps
 */
function toggleSelectAll() {
    const checkbox = document.getElementById('selectAllCheckbox');
    if (checkbox.checked) {
        timestamps.forEach(ts => selectedTimestamps.add(ts));
    } else {
        timestamps.forEach(ts => selectedTimestamps.delete(ts));
    }
    renderTable();
}

/**
 * Select all timestamps
 */
function selectAll() {
    timestamps.forEach(ts => selectedTimestamps.add(ts));
    renderTable();
}

/**
 * Deselect all timestamps
 */
function deselectAll() {
    selectedTimestamps.clear();
    renderTable();
}

/**
 * Update the selected count display
 */
function updateSelectedCount() {
    document.getElementById('deleteBtn').disabled = selectedTimestamps.size === 0;
}

/**
 * Delete selected measurements
 */
async function deleteSelected() {
    if (selectedTimestamps.size === 0) return;
    if (!currentStation) return;

    // Calculate total measurements to delete (count non-null values)
    let totalMeasurements = 0;
    selectedTimestamps.forEach(ts => {
        const values = groupedData[ts] || [];
        totalMeasurements += values.filter(v => v !== null && v !== undefined).length;
    });

    if (!confirm(`Eliminare ${totalMeasurements} misurazioni su ${selectedTimestamps.size} timestamp selezionati?`)) {
        return;
    }

    try {
        const stationId = document.getElementById('stationSelect').value;

        // Create array of MeasurementKey for batch delete
        // Map array indices to measure_type_id using measureTypeSlugs and measureTypes
        const measurementKeys = [];
        selectedTimestamps.forEach(ts => {
            const values = groupedData[ts] || [];
            values.forEach((value, index) => {
                if (value !== null && value !== undefined) {
                    // Find measure_type_id from slug at this index
                    const slug = measureTypeSlugs[index];
                    const mt = measureTypes.find(m => m.slug === slug);
                    if (mt) {
                        measurementKeys.push({
                            station_id: parseInt(stationId),
                            measure_type_id: mt.id,
                            timestamp: ts
                        });
                    }
                }
            });
        });

        const result = await batchDeleteMeasurements(measurementKeys);
        showMessage(`${result.deleted} misurazioni eliminate con successo`, 'success');

        selectedTimestamps.clear();
        await loadMeasurements();
    } catch (error) {
        showMessage('Errore: ' + error.message, 'error');
    }
}

/**
 * Go to next page
 */
function nextPage() {
    if (timestamps.length === pageSize) {
        currentPage++;
        loadMeasurements();
    }
}

/**
 * Go to previous page
 */
function previousPage() {
    if (currentPage > 0) {
        currentPage--;
        loadMeasurements();
    }
}

/**
 * Update pagination button states
 */
function updatePaginationButtons() {
    document.getElementById('prevBtn').disabled = currentPage === 0;
    document.getElementById('nextBtn').disabled = timestamps.length < pageSize;
    document.getElementById('pageInfo').textContent = `Pagina ${currentPage + 1}`;
}

/**
 * Update visibility of edit actions based on user permissions
 */
function updateEditActionsVisibility() {
    const editActionsDiv = document.getElementById('edit-actions');
    const uploadForm = document.getElementById('uploadForm');
    const selectAllCheckbox = document.getElementById('selectAllCheckbox');

    // Check if user can edit the current station
    const canEdit = currentStation && isAuthenticated() && canEditStation(currentStation.id);

    // Show/hide edit actions
    if (editActionsDiv) {
        editActionsDiv.style.display = canEdit ? 'flex' : 'none';
    }

    // Hide upload form if no permissions
    if (uploadForm && !canEdit) {
        uploadForm.style.display = 'none';
    }

    // Hide checkbox column header if no edit permissions
    if (selectAllCheckbox) {
        const checkboxHeader = selectAllCheckbox.parentElement;
        if (checkboxHeader) {
            checkboxHeader.style.display = canEdit ? 'table-cell' : 'none';
        }
    }
}

/**
 * Toggle upload form visibility
 */
function showUploadForm() {
    const form = document.getElementById('uploadForm');
    form.style.display = form.style.display === 'none' ? 'block' : 'none';
}

/**
 * Handle file selection from input
 */
function handleFileSelect(event) {
    const file = event.target.files[0];
    if (file) {
        handleUploadFile(file);
    }
}

/**
 * Upload and parse file
 */
async function handleUploadFile(file) {
    const stationId = document.getElementById('stationSelect').value;
    const parserType = document.getElementById('parserType').value;

    if (!stationId) {
        showMessage('Seleziona una stazione', 'error');
        return;
    }

    try {
        const text = await file.text();

        const result = await uploadExternalFile(stationId, parserType, text, {});
        showMessage(`${result.length} misurazioni importate con successo`, 'success');

        document.getElementById('fileInput').value = '';
        showUploadForm(); // Hide form
        await loadMeasurements();
    } catch (error) {
        showMessage('Errore: ' + error.message, 'error');
    }
}

// Export for external use (buttons/handlers)
export {
    loadMeasurements,
    selectAll,
    deselectAll,
    deleteSelected,
    showUploadForm,
    handleFileSelect,
    nextPage,
    previousPage,
    toggleSelect,
    toggleSelectAll
};

// Legacy global for inline handlers in static HTML
if (typeof window !== 'undefined') {
    window.measurementsPage = {
        loadMeasurements,
        selectAll,
        deselectAll,
        deleteSelected,
        showUploadForm,
        handleFileSelect,
        nextPage,
        previousPage,
        toggleSelect,
        toggleSelectAll
    };
}
