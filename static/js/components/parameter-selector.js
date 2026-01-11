/**
 * Parameter Selector Component
 * Renders a set of buttons for selecting weather parameters (Temperatura, Umidità, etc.)
 * Reusable across multiple pages (index.html, charts.html, station.html)
 */

import { PARAM_CONFIG, getParamKeys } from '../core/config.js';

let currentParameter = 'temperatura';
let containerElement = null;

/**
 * Render parameter selector buttons
 * @param {string} containerId - ID of the container element
 * @param {string} initialParameter - Initially selected parameter (default: 'temperatura')
 * @param {Function} onChangeCallback - Callback function when parameter changes
 */
export function renderParameterSelector(containerId, initialParameter = 'temperatura', onChangeCallback = null) {
    containerElement = document.getElementById(containerId);
    if (!containerElement) {
        console.error(`Parameter selector container #${containerId} not found`);
        return;
    }

    currentParameter = initialParameter;

    // Build HTML for all parameters
    const paramKeys = getParamKeys();
    const buttonsHTML = paramKeys.map(paramKey => {
        const config = PARAM_CONFIG[paramKey];
        const isActive = paramKey === currentParameter;
        const activeClass = isActive ? 'active' : '';

        // Extract label without unit (e.g., "Temperatura (°C)" -> "Temperatura")
        const displayLabel = config.label.split('(')[0].trim();

        return `
            <button class="param-btn ${activeClass}"
                    data-param="${paramKey}"
                    aria-label="${config.label}">
                ${displayLabel}
            </button>
        `;
    }).join('');

    // Render container with buttons
    containerElement.innerHTML = `
        <div class="params-selector">
            ${buttonsHTML}
        </div>
    `;

    // Attach event listeners to all buttons
    const buttons = containerElement.querySelectorAll('.param-btn');
    buttons.forEach(button => {
        button.addEventListener('click', () => {
            const param = button.dataset.param;
            setActiveParameter(param);

            // Call callback if provided
            if (onChangeCallback && typeof onChangeCallback === 'function') {
                onChangeCallback(param);
            }

            // Emit custom event
            window.dispatchEvent(new CustomEvent('parameter-change', {
                detail: { parameter: param }
            }));
        });
    });
}

/**
 * Set active parameter and update UI
 * @param {string} parameter - Parameter key to set as active
 */
export function setActiveParameter(parameter) {
    if (!PARAM_CONFIG[parameter]) {
        console.error(`Invalid parameter: ${parameter}`);
        return;
    }

    currentParameter = parameter;

    // Update button states
    if (containerElement) {
        const buttons = containerElement.querySelectorAll('.param-btn');
        buttons.forEach(button => {
            const isActive = button.dataset.param === parameter;
            button.classList.toggle('active', isActive);
        });
    }
}

/**
 * Get currently selected parameter
 * @returns {string} Current parameter key
 */
export function getCurrentParameter() {
    return currentParameter;
}
