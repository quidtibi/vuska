/**
 * Shared utility functions used across the application
 */

/**
 * Get the display name for a measure type
 * @param {Object} mt - Measure type object
 * @returns {string} Display name
 */
export function measureTypeName(mt) {
    if (!mt) return '';
    return mt.name || `Tipo ${mt.id ?? ''}`;
}

/**
 * Get the lowercase key for a measure type
 * @param {Object} mt - Measure type object
 * @returns {string} Lowercase key
 */
export function measureTypeKey(mt) {
    return (mt?.name || '').toString().toLowerCase();
}

/**
 * Infer the unit from a label string
 * @param {string} label - Label to analyze
 * @returns {string} Inferred unit
 */
export function inferUnitFromLabel(label) {
    const lower = (label || '').toLowerCase();
    if (lower.includes('temp')) return '°C';
    if (lower.includes('umid')) return '%';
    if (lower.includes('press')) return 'hPa';
    if (lower.includes('pioggia') || lower.includes('rain')) return 'mm';
    if (lower.includes('vento') || lower.includes('wind')) return 'km/h';
    return '';
}

/**
 * Format a date for datetime-local input
 * @param {Date} date - Date to format
 * @returns {string} Formatted date string (YYYY-MM-DDTHH:mm)
 */
export function formatDateTimeLocal(date) {
    const year = date.getFullYear();
    const month = String(date.getMonth() + 1).padStart(2, '0');
    const day = String(date.getDate()).padStart(2, '0');
    const hours = String(date.getHours()).padStart(2, '0');
    const minutes = String(date.getMinutes()).padStart(2, '0');

    return `${year}-${month}-${day}T${hours}:${minutes}`;
}

/**
 * Show a temporary notification message
 * @param {string} message - Message to display
 * @param {string} type - Message type (info, success, error)
 */
export function showMessage(message, type = 'info') {
    // Remove any existing messages
    const existing = document.querySelector('.temp-message');
    if (existing) {
        existing.remove();
    }

    // Create new message element
    const messageDiv = document.createElement('div');
    messageDiv.className = `${type}-message temp-message`;
    messageDiv.textContent = message;
    messageDiv.style.position = 'fixed';
    messageDiv.style.top = '80px';
    messageDiv.style.right = '20px';
    messageDiv.style.zIndex = '1000';
    messageDiv.style.minWidth = '300px';
    messageDiv.style.animation = 'slideIn 0.3s ease-out';

    document.body.appendChild(messageDiv);

    // Remove after 3 seconds with fade out animation
    setTimeout(() => {
        messageDiv.style.animation = 'slideOut 0.3s ease-out';
        setTimeout(() => messageDiv.remove(), 300);
    }, 3000);
}

/**
 * Validate a station ID
 * @param {number|string} id - Station ID to validate
 * @returns {boolean} True if valid
 */
export function validateStationId(id) {
    const numId = parseInt(id);
    return !isNaN(numId) && numId > 0;
}

/**
 * Check if grouped measurements response (per station) has at least one datapoint.
 * @param {Object} groupedStationData - map measure_type_name -> array of {timestamp: value}
 * @returns {boolean}
 */
export function isOnlineFromGroupedMeasurements(groupedStationData, windowMinutes) {
    if (!groupedStationData) return false;
    const now = Date.now();
    const thresholdMs = windowMinutes * 60 * 1000;

    return Object.values(groupedStationData).some(entries => {
        if (!Array.isArray(entries)) return false;
        return entries.some(entry => {
            const ts = Object.keys(entry || {})[0];
            if (!ts) return false;
            const t = new Date(ts).getTime();
            return Number.isFinite(t) && now - t <= thresholdMs;
        });
    });
}

/**
 * Check if grouped samples response has at least one datapoint within the window.
 * @param {Object} groupedSamples - GroupedSamples with .samples map
 * @param {number} windowMinutes - Minutes threshold
 * @returns {boolean}
 */
export function isOnlineFromGroupedSamples(groupedSamples, windowMinutes) {
    const samples = groupedSamples?.samples;
    if (!samples) return false;
    const now = Date.now();
    const thresholdMs = windowMinutes * 60 * 1000;

    return Object.keys(samples).some(ts => {
        const t = new Date(ts).getTime();
        return Number.isFinite(t) && now - t <= thresholdMs;
    });
}

/**
 * Determine online status from the last measurement timestamp.
 * @param {string|Date|null} lastTs
 * @param {number} windowMinutes
 * @returns {boolean}
 */
export function isOnlineFromLastTimestamp(lastTs, windowMinutes) {
    if (!lastTs) return false;
    const t = new Date(lastTs).getTime();
    if (!Number.isFinite(t)) return false;
    const now = Date.now();
    const thresholdMs = windowMinutes * 60 * 1000;
    return now - t <= thresholdMs;
}
