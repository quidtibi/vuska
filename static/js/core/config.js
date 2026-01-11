/**
 * Shared configuration for weather parameters and visualization
 */

/**
 * Configuration for weather parameters
 * Defines display settings, units, ranges, and color scales for each parameter type
 */
export const PARAM_CONFIG = {
    temperatura: {
        label: 'Temperatura (°C)',
        unit: '°C',
        min: -15,
        max: 40,
        colorStart: [0, 0, 139],      // dark blue
        colorEnd: [255, 0, 255],      // magenta
        measureTypeMatch: ['temperatura', 'temp'],
        aggregationType: 'standard'
    },
    umidita: {
        label: 'Umidità (%)',
        unit: '%',
        min: 0,
        max: 100,
        colorStart: [200, 200, 200],  // light gray
        colorEnd: [0, 100, 200],      // blue
        measureTypeMatch: ['umidita', 'humidity', 'umidità'],
        aggregationType: 'standard'
    },
    pressione: {
        label: 'Pressione (hPa)',
        unit: 'hPa',
        min: 950,
        max: 1050,
        colorStart: [100, 100, 255],  // light blue
        colorEnd: [255, 100, 100],    // light red
        measureTypeMatch: ['pressione', 'pressure'],
        aggregationType: 'standard'
    },
    pioggia: {
        label: 'Pioggia (mm)',
        unit: 'mm',
        min: 0,
        max: 60,
        colorStart: [128, 128, 128],  // gray
        colorEnd: [0, 0, 139],        // dark blue
        measureTypeMatch: ['pioggia', 'rain', 'precipitazione', 'rainfall'],
        aggregationType: 'counter'  // Cumulative values - bar chart with increments
    },
    vento: {
        label: 'Vento (km/h)',
        unit: 'km/h',
        min: 0,
        max: 60,
        colorStart: [128, 128, 128],  // gray
        colorEnd: [255, 0, 0],        // red
        measureTypeMatch: ['vento', 'wind', 'velocita_vento'],
        aggregationType: 'standard'
    }
};

// Minutes of inactivity after which a station is considered offline
export const STATION_ONLINE_WINDOW_MINUTES = 30;

/**
 * Get parameter configuration by parameter key
 * @param {string} paramKey - Parameter key (temperatura, umidita, etc.)
 * @returns {Object|null} Parameter configuration or null if not found
 */
export function getParamConfig(paramKey) {
    return PARAM_CONFIG[paramKey] || null;
}

/**
 * Get all parameter keys
 * @returns {string[]} Array of parameter keys
 */
export function getParamKeys() {
    return Object.keys(PARAM_CONFIG);
}
