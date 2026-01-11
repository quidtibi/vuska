/**
 * Gestione autenticazione JWT
 */

// Chiavi localStorage
const TOKEN_KEY = 'access_token';
const USER_INFO_KEY = 'user_info';

/**
 * Esegue login
 */
export async function handleLogin() {
    const usernameInput = document.getElementById('username');
    const passwordInput = document.getElementById('password');

    if (!usernameInput || !passwordInput) {
        console.error('Campi login non trovati nel DOM');
        alert('Impossibile eseguire il login: campi non trovati');
        return;
    }

    const username = usernameInput.value.trim();
    const password = passwordInput.value;

    if (!username || !password) {
        alert('Inserisci username e password');
        return;
    }

    try {
        const response = await fetch('/apiV1/auth/login', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ username, password })
        });

        if (response.ok) {
            const data = await response.json();

            // Salva token
            localStorage.setItem(TOKEN_KEY, data.access_token);

            // Carica info utente
            await loadCurrentUser();

            // Pulisci form
            usernameInput.value = '';
            passwordInput.value = '';

            // Aggiorna UI
            updateAuthUI();

            // Ricarica dati se c'è una stazione selezionata
            const stationSelect = document.getElementById('station-select');
            if (stationSelect && stationSelect.value) {
                loadMeasurements();
            }

            showMessage('Login effettuato con successo!', 'success');
        } else {
            const error = await response.json();
            alert('Login fallito: ' + (error.detail || 'Credenziali non valide'));
        }
    } catch (error) {
        console.error('Errore login:', error);
        alert('Errore durante il login. Riprova.');
    }
}

/**
 * Esegue logout
 */
export function handleLogout() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_INFO_KEY);
    updateAuthUI();

    // Nasconde sezioni che richiedono autenticazione (solo se esistono)
    const addMeasurementSection = document.getElementById('add-measurement-section');
    if (addMeasurementSection) {
        addMeasurementSection.style.display = 'none';
    }

    const actionsHeader = document.getElementById('actions-header');
    if (actionsHeader) {
        actionsHeader.style.display = 'none';
    }

    // Ricarica dati (senza delete button) - solo se esiste loadMeasurements
    const stationSelect = document.getElementById('station-select');
    if (stationSelect && stationSelect.value && typeof loadMeasurements !== 'undefined') {
        loadMeasurements();
    }

    showMessage('Logout effettuato', 'success');
}

/**
 * Recupera token salvato
 */
export function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

/**
 * Verifica se l'utente è autenticato
 */
export function isAuthenticated() {
    return !!getToken();
}

/**
 * Carica info utente corrente
 */
export async function loadCurrentUser() {
    const token = getToken();
    if (!token) {
        localStorage.removeItem(USER_INFO_KEY);
        return null;
    }

    // Controlla cache
    const cached = localStorage.getItem(USER_INFO_KEY);
    if (cached) {
        try {
            return JSON.parse(cached);
        } catch (e) {
            // Cache corrotta, ricarica
        }
    }

    // Fetch dal server
    try {
        const response = await fetch('/apiV1/auth/me', {
            headers: {
                'Authorization': `Bearer ${token}`
            }
        });

        if (response.ok) {
            const user = await response.json();
            localStorage.setItem(USER_INFO_KEY, JSON.stringify(user));
            return user;
        } else {
            // Token invalido/scaduto
            handleLogout();
            return null;
        }
    } catch (error) {
        console.error('Errore nel recupero info utente:', error);
        return null;
    }
}

/**
 * Ottiene info utente (da cache)
 */
export function getCurrentUser() {
    const cached = localStorage.getItem(USER_INFO_KEY);
    if (!cached) return null;

    try {
        return JSON.parse(cached);
    } catch (e) {
        return null;
    }
}

/**
 * Verifica se l'utente può modificare una stazione
 */
export function canEditStation(stationId) {
    const user = getCurrentUser();
    if (!user) return false;

    // ROOT può tutto (case-insensitive)
    if (user.role && user.role.toUpperCase() === 'ROOT') return true;

    // EDITOR solo le sue stazioni (case-insensitive)
    if (user.role && user.role.toUpperCase() === 'EDITOR') {
        // Converti stationId a numero per confronto sicuro
        const stationIdNum = typeof stationId === 'string' ? parseInt(stationId) : stationId;
        return user.stations && user.stations.some(s => s.id === stationIdNum);
    }

    return false;
}

/**
 * Aggiorna l'UI in base allo stato di autenticazione
 */
export function updateAuthUI() {
    const loginForm = document.getElementById('login-form');
    const userInfo = document.getElementById('user-info');
    const adminLink = document.getElementById('admin-link');  // opzionale
    const statusBadge = document.getElementById('auth-status');

    const user = getCurrentUser();

    if (user) {
        // Utente autenticato
        if (loginForm) loginForm.style.display = 'none';
        if (userInfo) userInfo.style.display = 'flex';

        const usernameDisplay = document.getElementById('username-display');
        const roleDisplay = document.getElementById('role-display');

        if (usernameDisplay) usernameDisplay.textContent = user.username;
        if (roleDisplay) roleDisplay.textContent = user.role;

        // Mostra link admin per tutti gli utenti autenticati
        if (adminLink) adminLink.style.display = 'inline-block';

        if (statusBadge) {
            statusBadge.textContent = `Loggato come ${user.username} (${user.role})`;
            statusBadge.classList.add('logged-in');
            statusBadge.classList.remove('logged-out');
        }
    } else {
        // Utente non autenticato
        if (loginForm) loginForm.style.display = 'flex';
        if (userInfo) userInfo.style.display = 'none';
        if (adminLink) adminLink.style.display = 'none';

        if (statusBadge) {
            statusBadge.textContent = 'Non autenticato';
            statusBadge.classList.add('logged-out');
            statusBadge.classList.remove('logged-in');
        }
    }
}

/**
 * Mostra un messaggio temporaneo
 */
function showMessage(message, type = 'info') {
    // Rimuovi eventuali messaggi precedenti
    const existing = document.querySelector('.temp-message');
    if (existing) {
        existing.remove();
    }

    // Crea nuovo messaggio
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

    // Rimuovi dopo 3 secondi
    setTimeout(() => {
        messageDiv.style.animation = 'slideOut 0.3s ease-out';
        setTimeout(() => messageDiv.remove(), 300);
    }, 3000);
}

// Aggiungi animazioni CSS per i messaggi
const style = document.createElement('style');
style.textContent = `
    @keyframes slideIn {
        from {
            transform: translateX(400px);
            opacity: 0;
        }
        to {
            transform: translateX(0);
            opacity: 1;
        }
    }

    @keyframes slideOut {
        from {
            transform: translateX(0);
            opacity: 1;
        }
        to {
            transform: translateX(400px);
            opacity: 0;
        }
    }
`;
document.head.appendChild(style);

// Inizializza auth UI al caricamento pagina
document.addEventListener('DOMContentLoaded', async () => {
    if (isAuthenticated()) {
        await loadCurrentUser();
    }
    updateAuthUI();
});

// Supporto per ENTER su form login
document.addEventListener('DOMContentLoaded', () => {
    const passwordInput = document.getElementById('password');
    if (passwordInput) {
        passwordInput.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') {
                handleLogin();
            }
        });
    }
});
