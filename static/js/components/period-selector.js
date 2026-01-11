/**
 * Period Selector Component
 * Renders a set of buttons for selecting time periods (1h, 3h, 24h, etc.)
 * Reusable across multiple pages with configurable period options
 */

let currentPeriod = 3;
let containerElement = null;

/**
 * Render period selector buttons
 * @param {string} containerId - ID of the container element
 * @param {number} initialPeriod - Initially selected period in hours (default: 3)
 * @param {number[]} periods - Array of period options in hours (default: [1, 3, 24])
 * @param {Function} onChangeCallback - Callback function when period changes
 * @param {Object} options - Additional options { showLabel: boolean }
 */
export function renderPeriodSelector(
    containerId,
    initialPeriod = 3,
    periods = [1, 3, 24],
    onChangeCallback = null,
    options = {}
) {
    containerElement = document.getElementById(containerId);
    if (!containerElement) {
        console.error(`Period selector container #${containerId} not found`);
        return;
    }

    const { showLabel = true } = options;

    // Validate initialPeriod
    if (!periods.includes(initialPeriod)) {
        console.warn(`Initial period ${initialPeriod} not in periods array, using first period`);
        currentPeriod = periods[0];
    } else {
        currentPeriod = initialPeriod;
    }

    // Build HTML for period buttons
    const buttonsHTML = periods.map(period => {
        const isActive = period === currentPeriod;
        const activeClass = isActive ? 'active' : '';

        return `
            <button class="period-btn ${activeClass}"
                    data-period="${period}"
                    aria-label="Periodo ${period} ore">
                ${period}h
            </button>
        `;
    }).join('');

    // Render container with optional label
    const labelHTML = showLabel ? '<label>Periodo:</label>' : '';
    containerElement.innerHTML = `
        <div class="period-selector">
            ${labelHTML}
            ${buttonsHTML}
        </div>
    `;

    // Attach event listeners to all buttons
    const buttons = containerElement.querySelectorAll('.period-btn');
    buttons.forEach(button => {
        button.addEventListener('click', () => {
            const period = parseInt(button.dataset.period, 10);
            setActivePeriod(period);

            // Call callback if provided
            if (onChangeCallback && typeof onChangeCallback === 'function') {
                onChangeCallback(period);
            }

            // Emit custom event
            window.dispatchEvent(new CustomEvent('period-change', {
                detail: { period }
            }));
        });
    });
}

/**
 * Set active period and update UI
 * @param {number} period - Period in hours to set as active
 */
export function setActivePeriod(period) {
    currentPeriod = period;

    // Update button states
    if (containerElement) {
        const buttons = containerElement.querySelectorAll('.period-btn');
        buttons.forEach(button => {
            const buttonPeriod = parseInt(button.dataset.period, 10);
            const isActive = buttonPeriod === period;
            button.classList.toggle('active', isActive);
        });
    }
}

/**
 * Get currently selected period
 * @returns {number} Current period in hours
 */
export function getCurrentPeriod() {
    return currentPeriod;
}
