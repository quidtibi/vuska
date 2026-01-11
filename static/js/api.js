/**
 * API Wrapper per chiamate al backend
 */

import { getToken } from './auth.js';

const API_BASE = '/apiV1';

/**
 * Ottiene tutte le stazioni
 */
export async function getStations() {
    try {
        const response = await fetch(`${API_BASE}/stations`);
        if (!response.ok) {
            throw new Error('Errore nel caricamento stazioni');
        }
        return await response.json();
    } catch (error) {
        console.error('Errore getStations:', error);
        throw error;
    }
}

/**
 * Ottiene dettagli di una stazione
 */
export async function getStation(stationId) {
    try {
        const response = await fetch(`${API_BASE}/stations/${stationId}`);
        if (!response.ok) {
            throw new Error('Errore nel caricamento stazione');
        }
        return await response.json();
    } catch (error) {
        console.error('Errore getStation:', error);
        throw error;
    }
}

/**
 * Ottiene tutti i measure types
 */
export async function getMeasureTypes() {
    try {
        // Non c'è endpoint diretto, li otteniamo da una stazione
        // o possiamo dedurli dalle measurements
        // Per ora usiamo endpoint stations e prendiamo i measure_types
        const stations = await getStations();
        if (stations.length === 0) return [];

        // Raccogli tutti i measure types unici
        const measureTypesMap = new Map();
        stations.forEach(station => {
            if (station.measure_types) {
                station.measure_types.forEach(mt => {
                    measureTypesMap.set(mt.id, mt);
                });
            }
        });

        return Array.from(measureTypesMap.values());
    } catch (error) {
        console.error('Errore getMeasureTypes:', error);
        return [];
    }
}

/**
 * Ottiene misurazioni di una o più stazioni
 */
export async function getMeasurements(params = {}) {
    try {
        const queryParams = new URLSearchParams();

        // Supporto multi-stazione via stations (array di slug)
        if (params.stations) {
            // Array di slug stazioni (es: ['stazione-roma', 'stazione-milano'])
            params.stations.forEach(slug => {
                queryParams.append('stations', slug);
            });
        }
        // Se entrambi NULL → endpoint caricherà tutte le stazioni

        // Parametri opzionali
        if (params.year) {
            queryParams.append('year', params.year);
        }
        if (params.measure_types) {
            // lista di nomi measure_type
            params.measure_types.forEach(mt => queryParams.append('measure_types', mt));
        }
        if (params.interval_type !== undefined) {
            queryParams.append('interval_type', params.interval_type);
        }
        if (params.start_date) {
            queryParams.append('start_date', params.start_date);
        }
        if (params.end_date) {
            queryParams.append('end_date', params.end_date);
        }
        if (params.delta_minutes) {
            queryParams.append('delta_minutes', params.delta_minutes);
        }
        if (params.skip !== undefined) {
            queryParams.append('skip', params.skip);
        }
        if (params.limit) {
            queryParams.append('limit', params.limit);
        }

        const response = await fetch(
            `${API_BASE}/measurements?${queryParams.toString()}`
        );

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore nel caricamento misurazioni');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore getMeasurements:', error);
        throw error;
    }
}

/**
 * Raggruppa measurements per stazione e timestamp
 * Input: Lista piatta di measurements da getMeasurements
 * Output: {station_id: {metadata, measurements: {timestamp: {measure_type_id: valore}}}}
 */
export function groupMeasurementsByStationAndTimestamp(measurements, allStations) {
    const grouped = {};

    measurements.forEach(m => {
        const stationId = m.station_id.toString();
        const timestamp = m.timestamp;
        const measureTypeId = m.measure_type_id.toString();
        const value = m.value;

        // Inizializza struttura per questa stazione
        if (!grouped[stationId]) {
            const station = allStations.find(s => s.id === m.station_id);
            grouped[stationId] = {
                metadata: {
                    id: m.station_id,
                    name: station?.name || `Stazione ${m.station_id}`,
                    latitude: station?.latitude,
                    longitude: station?.longitude,
                    slug: station?.slug
                },
                measurements: {}
            };
        }

        // Aggiungi measurement
        if (!grouped[stationId].measurements[timestamp]) {
            grouped[stationId].measurements[timestamp] = {};
        }
        grouped[stationId].measurements[timestamp][measureTypeId] = value;
    });

    return { data: grouped };
}

/**
 * Ottiene dati raggruppati (measurements o consolidated) tramite endpoint unificato
 */
export async function getSamples(stations, params = {}) {
    try {
        const queryParams = new URLSearchParams();

        // Normalizza stazioni in array di slug
        const stationSlugs = Array.isArray(stations) ? stations : (stations ? [stations] : []);
        stationSlugs.forEach(slug => queryParams.append('stations', slug));

        // Anno è obbligatorio
        const year = params.year || new Date().getFullYear();
        queryParams.append('year', year);

        // interval_type: null/undefined = raw, 0=15min, 1=1h, 2=12h, 3=1day, 4=1week, 5=1month
        if (params.interval_type !== undefined) {
            queryParams.append('interval_type', params.interval_type);
        }

        // Parametri opzionali
        if (params.measure_types) {
            queryParams.append('measure_types', params.measure_types);
        }
        if (params.start_date) {
            queryParams.append('start_date', params.start_date);
        }
        if (params.end_date) {
            queryParams.append('end_date', params.end_date);
        }
        if (params.delta_minutes) {
            queryParams.append('delta_minutes', params.delta_minutes);
        }
        if (params.skip !== undefined) {
            queryParams.append('skip', params.skip);
        }
        if (params.limit) {
            queryParams.append('limit', params.limit);
        }

        const response = await fetch(
            `${API_BASE}/samples?${queryParams.toString()}`
        );

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore nel caricamento dati');
        }

        const data = await response.json();

        // Se è stata richiesta una sola stazione, restituisci direttamente il GroupedSamples di quella stazione
        if (stationSlugs.length === 1) {
            return data[stationSlugs[0]] || { measure_types: [], samples: {} };
        }

        return data;
    } catch (error) {
        console.error('Errore getSamples:', error);
        throw error;
    }
}

/**
 * Crea una nuova misurazione
 */
export async function createMeasurement(stationId, measurementData) {
    const token = getToken();
    if (!token) {
        throw new Error('Autenticazione richiesta');
    }

    try {
        // Formato richiesto dall'API: array di ReadingBatch
        const readingBatches = [
            {
                timestamp: measurementData.timestamp,
                measurements: [
                    {
                        measure_type_id: measurementData.measure_type_id,
                        value: measurementData.value
                    }
                ]
            }
        ];

        const response = await fetch(`${API_BASE}/measurements`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify(readingBatches)
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore nella creazione misurazione');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore createMeasurement:', error);
        throw error;
    }
}

/**
 * Elimina una misurazione usando la chiave composta (station_id, measure_type_id, timestamp)
 */
export async function deleteMeasurement(stationId, sampleTypeId, timestamp) {
    const token = getToken();
    if (!token) {
        throw new Error('Autenticazione richiesta');
    }

    try {
        const encodedTimestamp = encodeURIComponent(timestamp);

        const response = await fetch(
            `${API_BASE}/measurements?station_id=${stationId}&measure_type_id=${sampleTypeId}&timestamp=${encodedTimestamp}`,
            {
                method: 'DELETE',
                headers: {
                    'Authorization': `Bearer ${token}`
                }
            }
        );

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore nell\'eliminazione misurazione');
        }

        return true;
    } catch (error) {
        console.error('Errore deleteMeasurement:', error);
        throw error;
    }
}

/**
 * Ottiene statistiche di una stazione
 */
export async function getStationStatistics(stationId, params = {}) {
    try {
        const queryParams = new URLSearchParams();

        // Anno è obbligatorio
        if (!params.year) {
            throw new Error('Anno obbligatorio');
        }
        queryParams.append('year', params.year);

        // Parametri opzionali
        if (params.measure_type_id) {
            queryParams.append('measure_type_id', params.measure_type_id);
        }
        if (params.start_date) {
            queryParams.append('start_date', params.start_date);
        }
        if (params.end_date) {
            queryParams.append('end_date', params.end_date);
        }

        const response = await fetch(
            `${API_BASE}/stations/${stationId}/statistics?${queryParams.toString()}`
        );

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore nel caricamento statistiche');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore getStationStatistics:', error);
        throw error;
    }
}

/**
 * Batch delete measurements
 * @param {Array} measurementKeys - Array of {station_id, measure_type_id, timestamp}
 * @returns {Promise<Object>} Response with deleted count
 */
export async function batchDeleteMeasurements(measurementKeys) {
    const token = getToken();
    if (!token) {
        throw new Error('Autenticazione richiesta');
    }

    try {
        const response = await fetch(`${API_BASE}/measurements/batch-delete`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify(measurementKeys)
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore eliminazione batch');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore batchDeleteMeasurements:', error);
        throw error;
    }
}

/**
 * Upload and parse external file
 * @param {number} stationId - Station ID
 * @param {string} sourceType - Parser type (e.g., 'wddailylog')
 * @param {string} rawData - File content as text
 * @param {Object} parserOptions - Parser options (optional)
 * @returns {Promise<Array>} Imported measurements
 */
export async function uploadExternalFile(stationId, sourceType, rawData, parserOptions = {}) {
    const token = getToken();
    if (!token) {
        throw new Error('Autenticazione richiesta');
    }

    try {
        const response = await fetch(`${API_BASE}/stations/${stationId}/load-external`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json',
                'Authorization': `Bearer ${token}`
            },
            body: JSON.stringify({
                source_type: sourceType,
                raw_data: rawData,
                parser_options: parserOptions
            })
        });

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore upload file');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore uploadExternalFile:', error);
        throw error;
    }
}

/**
 * Get grouped data for station (used by measurements page)
 * @param {number} stationId - Station ID
 * @param {Object} params - Query parameters
 * @returns {Promise<Object>} Grouped data
 */
export async function getGroupedData(stationId, params = {}) {
    try {
        const queryParams = new URLSearchParams();

        // Year is required
        const year = params.year || new Date().getFullYear();
        queryParams.append('year', year);

        // Data mode (realtime or archived)
        const mode = params.mode || 'realtime';
        queryParams.append('mode', mode);

        // Optional filters
        if (params.measure_type_id) {
            queryParams.append('measure_type_id', params.measure_type_id);
        }
        if (params.start_date) {
            queryParams.append('start_date', params.start_date);
        }
        if (params.end_date) {
            queryParams.append('end_date', params.end_date);
        }
        if (params.skip !== undefined) {
            queryParams.append('skip', params.skip);
        }
        if (params.limit) {
            queryParams.append('limit', params.limit);
        }

        const response = await fetch(
            `${API_BASE}/stations/${stationId}/data/grouped?${queryParams.toString()}`
        );

        if (!response.ok) {
            const error = await response.json();
            throw new Error(error.detail || 'Errore caricamento dati');
        }

        return await response.json();
    } catch (error) {
        console.error('Errore getGroupedData:', error);
        throw error;
    }
}
