/**
 * Station List Component
 * Manages the sidebar station list rendering and selection
 */

import { getMap } from './map-view.js';

/**
 * Render the stations list in the sidebar
 * @param {Array} stationsData - Array of station objects
 * @param {string} currentView - Current view mode ('map' or 'chart')
 * @param {Set} selectedStationIds - Set of selected station IDs (for chart view)
 */
export function renderStationsList(stationsData, currentView, selectedStationIds) {
    const container = document.getElementById('stations-list');

    if (stationsData.length === 0) {
        container.innerHTML = '<div class="loading-stations">Nessuna stazione trovata</div>';
        return;
    }

    // Map or station detail view: normal list
    if (currentView === 'map' || currentView === 'station') {
        container.innerHTML = stationsData.map(station => `
            <div class="station-item" data-station-id="${station.id}" data-station-slug="${station.slug}">
                <div class="station-item-name">${station.name}</div>
                <div class="station-item-status">
                    ${station.isOnline ? '🟢 Attiva' : '🔴 Offline'}
                </div>
            </div>
        `).join('');

        // Add click handlers
        container.querySelectorAll('.station-item').forEach(item => {
            item.addEventListener('click', () => {
                const stationId = parseInt(item.dataset.stationId);

                if (currentView === 'station') {
                    // Station page: update hash to change displayed station
                    const stationSlug = item.dataset.stationSlug;
                    if (stationSlug) {
                        window.location.hash = `#stazione/${stationSlug}`;
                    }
                } else {
                    // Map page: trigger event for map focus
                    window.dispatchEvent(new CustomEvent('station-select', {
                        detail: { stationId }
                    }));
                }
            });
        });
    }
    // Chart view: list with checkboxes
    else {
        container.innerHTML = stationsData.map(station => {
            const checked = selectedStationIds.has(station.id) ? 'checked' : '';

            return `
                <div class="station-item-checkbox">
                    <input type="checkbox"
                           id="station-${station.id}"
                           data-station-id="${station.id}"
                           ${checked}>
                    <label for="station-${station.id}">
                        <a href="/station.html#stazione/${station.slug}" class="station-link">${station.name}</a>
                    </label>
                </div>
            `;
        }).join('');

        // Add change handlers for checkboxes
        container.querySelectorAll('input[type="checkbox"]').forEach(checkbox => {
            checkbox.addEventListener('change', () => {
                const stationId = parseInt(checkbox.dataset.stationId);
                window.dispatchEvent(new CustomEvent('station-toggle', {
                    detail: { stationId }
                }));
            });
        });

        // Prevent label from triggering checkbox when clicking on link
        container.querySelectorAll('.station-link').forEach(link => {
            link.addEventListener('click', (e) => {
                e.stopPropagation();
            });
        });
    }
}

// Expose for non-module consumers (legacy map.js)
if (typeof window !== 'undefined') {
    window.renderStationsListShared = renderStationsList;
}

/**
 * Select a station (highlight in sidebar and center on map if available)
 * Note: This function no longer opens modals - pages handle station selection via their own event listeners
 * @param {number} stationId - Station ID to select
 * @param {Array} stationsData - Array of station objects
 */
export function selectStation(stationId, stationsData) {
    const station = stationsData.find(s => s.id === stationId);
    if (!station) return;

    // Highlight in sidebar
    highlightStationInSidebar(stationId);

    // Center map if available
    const map = getMap();
    if (map && station.latitude && station.longitude) {
        map.setView([station.latitude, station.longitude], 12);
    }
}

/**
 * Highlight a station in the sidebar
 * @param {number} stationId - Station ID to highlight
 */
export function highlightStationInSidebar(stationId) {
    const stationItems = document.querySelectorAll('.station-item');
    stationItems.forEach(item => {
        item.classList.remove('active');
        if (parseInt(item.dataset.stationId) === stationId) {
            item.classList.add('active');
        }
    });
}

/**
 * Toggle station selection (for chart view)
 * @param {number} stationId - Station ID to toggle
 * @param {Set} selectedStationIds - Set of currently selected station IDs
 * @returns {Set} Updated set of selected station IDs
 */
export function toggleStationSelection(stationId, selectedStationIds) {
    const newSelection = new Set(selectedStationIds);

    if (newSelection.has(stationId)) {
        newSelection.delete(stationId);
    } else {
        newSelection.add(stationId);
    }

    return newSelection;
}

/**
 * Select all stations
 * @param {Array} stationsData - Array of station objects
 * @returns {Set} Set of all station IDs
 */
export function selectAllStations(stationsData) {
    return new Set(stationsData.map(s => s.id));
}

/**
 * Deselect all stations
 * @returns {Set} Empty set
 */
export function deselectAllStations() {
    return new Set();
}
