/**
 * Common layout rendering for header, sidebar shell, and bottom bar
 * Keeps structure consistent across pages.
 */

import { updateAuthUI, loadCurrentUser, isAuthenticated } from '../auth.js';

const NAV_LINKS = [
    { href: '/', label: 'Mappa', key: 'map' },
    { href: '/charts.html', label: 'Grafici', key: 'charts' },
    { href: '/station.html', label: 'Dettaglio Stazione', key: 'station' },
    { href: '/measurements.html', label: 'Dati', key: 'data' },
    { href: '/docs', label: 'API', key: 'api' },
    { href: '/admin', label: 'Admin', key: 'admin' }
];

const SUBPAGE_LINKS = [
    { href: '/', label: 'Mappa', key: 'map' },
    { href: '/charts.html', label: 'Grafici', key: 'charts' },
    { href: '/station.html', label: 'Dettaglio Stazione', key: 'station' },
    { href: '/measurements.html', label: 'Dati', key: 'data' }
];

/**
 * Render shared header into the container with id "header-root"
 * @param {string} activeKey - Optional key to mark as active (auto-detected if not provided)
 */
export function renderHeader(activeKey) {
    const root = document.getElementById('header-root');
    if (!root) return;

    const effectiveActive = activeKey || detectActiveSubpage();

    root.innerHTML = `
        <header class="main-header">
            <div class="container">
                <div class="header-content">
                    <h1 class="logo">Vuska</h1>
                    <nav class="main-nav">
                        ${NAV_LINKS.map(link => `
                            <a href="${link.href}" class="${link.key === effectiveActive ? 'active' : ''}">
                                ${link.label}
                            </a>
                        `).join('')}
                    </nav>
                    <div id="auth-section">
                        <div id="auth-status" class="auth-status">Non autenticato</div>
                        <div id="login-form">
                            <input type="text" id="username" placeholder="Username" autocomplete="username">
                            <input type="password" id="password" placeholder="Password" autocomplete="current-password">
                            <button onclick="window.auth.handleLogin()" class="btn-login">Login</button>
                        </div>
                        <div id="user-info" style="display: none;">
                            <span class="user-name" id="username-display"></span>
                            <button onclick="window.auth.handleLogout()" class="btn-logout">Logout</button>
                        </div>
                    </div>
                </div>
            </div>
        </header>
    `;
}

/**
 * Render subpage navigation menu ("Mappa", "Grafico", "Dettaglio Stazione")
 */
export function renderSubPageNav(activeKey) {
    const root = document.getElementById('subnav-root');
    if (!root) return;

    const effectiveActive = activeKey || detectActiveSubpage();

    root.innerHTML = `
        <nav class="subpage-nav">
            ${SUBPAGE_LINKS.map(link => `
                <a href="${link.href}" class="${link.key === effectiveActive ? 'active' : ''}">
                    ${link.label}
                </a>
            `).join('')}
        </nav>
    `;
}

function detectActiveSubpage() {
    const path = window.location.pathname;

    if (path.includes('charts.html')) return 'charts';
    if (path.includes('station.html')) return 'station';
    if (path.includes('measurements.html')) return 'data';
    if (path === '/' || path.includes('index.html')) return 'map';

    // Fallback for external pages (API, Admin)
    if (path.includes('docs')) return 'api';
    if (path.includes('admin')) return 'admin';

    return 'map';
}

/**
 * Render shared sidebar shell into element with id "sidebar-root"
 * Leaves hooks for station list and selection controls used by pages.
 */
export function renderSidebarShell({ withSelectionControls = true } = {}) {
    const root = document.getElementById('sidebar-root');
    if (!root) return;

    root.classList.add('stations-sidebar');
    root.innerHTML = `
        <div class="sidebar-header">
            <h2>Stazioni</h2>
            <button id="refresh-btn" title="Aggiorna dati">
                <svg width="16" height="16" viewBox="0 0 16 16" fill="currentColor">
                    <path d="M11.534 7h3.932a.25.25 0 0 1 .192.41l-1.966 2.36a.25.25 0 0 1-.384 0l-1.966-2.36a.25.25 0 0 1 .192-.41zm-11 2h3.932a.25.25 0 0 0 .192-.41L2.692 6.23a.25.25 0 0 0-.384 0L.342 8.59A.25.25 0 0 0 .534 9z"/>
                    <path fill-rule="evenodd" d="M8 3c-1.552 0-2.94.707-3.857 1.818a.5.5 0 1 1-.771-.636A6.002 6.002 0 0 1 13.917 7H12.9A5.002 5.002 0 0 0 8 3zM3.1 9a5.002 5.002 0 0 0 8.757 2.182.5.5 0 1 1 .771.636A6.002 6.002 0 0 1 2.083 9H3.1z"/>
                </svg>
            </button>
        </div>
        ${withSelectionControls ? `
            <div id="station-selection-controls" style="display: none;">
                <button class="select-all-btn">Seleziona Tutte</button>
                <button class="deselect-all-btn">Deseleziona Tutte</button>
            </div>
        ` : ''}
        <div id="stations-list" class="stations-list">
            <div class="loading-stations">Caricamento stazioni...</div>
        </div>
    `;
}

/**
 * Render shared bottom bar into element with id "bottom-bar-root"
 */
export function renderBottomBar() {
    const root = document.getElementById('bottom-bar-root');
    if (!root) return;

    root.innerHTML = `
        <footer class="bottom-bar">
            <div class="container bottom-bar-content">
                <span>Vuska - Rete Meteorologica</span>
                <span class="bottom-links">
                    <a href="/docs">API</a>
                    <a href="/admin">Admin</a>
                </span>
            </div>
        </footer>
    `;
}

/**
 * Convenience to render all bars.
 * @param {Object} options - Options object
 * @param {string} options.activeSubpage - Key of active subpage (auto-detected if not provided)
 * @param {Object} options.sidebar - Sidebar options (e.g., { withSelectionControls: true })
 */
export async function renderCommonBars(options = {}) {
    renderHeader(options.activeSubpage);
    renderSubPageNav(options.activeSubpage);
    renderSidebarShell(options.sidebar || {});
    renderBottomBar();

    // Restore auth state after rendering header
    if (isAuthenticated()) {
        await loadCurrentUser();
    }
    updateAuthUI();
}
