document.addEventListener('DOMContentLoaded', () => {

    // ==========================================
    // SHARED HELPERS, CSRF & SECURITY UTILITIES
    // ==========================================

    let csrfToken = document.querySelector('meta[name="csrf-token"]')?.getAttribute('content') || '';
    const _origFetch = window.fetch.bind(window);
    window.fetch = async (input, init = {}) => {
        const method = String(init.method || 'GET').toUpperCase();
        const urlStr = typeof input === 'string' ? input : (input?.url || '');
        const isSameOrigin = urlStr.startsWith('/') || urlStr.startsWith(window.location.origin);
        if (isSameOrigin && ['POST', 'PUT', 'PATCH', 'DELETE'].includes(method)) {
            if (!csrfToken) {
                try {
                    const cr = await _origFetch('/api/auth/csrf');
                    if (cr.ok) {
                        const cd = await cr.json();
                        if (cd.csrf_token) csrfToken = cd.csrf_token;
                    }
                } catch (_) {}
            }
            const headers = new Headers(init.headers || {});
            if (csrfToken && !headers.has('X-CSRF-Token')) {
                headers.set('X-CSRF-Token', csrfToken);
            }
            init = { ...init, headers };
        }
        return _origFetch(input, init);
    };

    function escapeHTML(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    function formatChatMarkdown(rawText) {
        const safe = escapeHTML(rawText || '');
        return safe
            .replace(/`([^`]+)`/g, '<code>$1</code>')
            .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
            .replace(/\*([^*]+)\*/g, '<em>$1</em>')
            .replace(/\n/g, '<br>');
    }

    function isSafeHttpUrl(url) {
        if (!url || typeof url !== 'string') return false;
        try {
            const parsed = new URL(url.trim());
            return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && Boolean(parsed.hostname);
        } catch (_) {
            return false;
        }
    }

    function debounce(func, wait = 250) {
        let timeout;
        return function(...args) {
            clearTimeout(timeout);
            timeout = setTimeout(() => func.apply(this, args), wait);
        };
    }

    function getCompanyInitials(name) {
        if (!name) return 'OP';
        const parts = name.trim().split(/\s+/);
        if (parts.length === 1) return parts[0].substring(0, 2).toUpperCase();
        return (parts[0][0] + parts[1][0]).toUpperCase();
    }

    function formatFreshness(postedAt) {
        if (!postedAt) return 'Posting date unavailable';
        const dt = new Date(postedAt);
        if (Number.isNaN(dt.getTime())) return 'Posting date unavailable';
        const diffMs = Date.now() - dt.getTime();
        const diffHrs = Math.floor(diffMs / (1000 * 60 * 60));
        if (diffHrs < 1) return 'Posted just now';
        if (diffHrs < 24) return `Posted ${diffHrs}h ago`;
        const diffDays = Math.floor(diffHrs / 24);
        if (diffDays === 1) return 'Posted 1 day ago';
        if (diffDays <= 30) return `Posted ${diffDays} days ago`;
        return `Posted ${postedAt.slice(0, 10)}`;
    }

    function renderVerificationBadge(opp) {
        const ls = String(opp?.lifecycle_status || '').toLowerCase();
        const vs = String(opp?.verification_status || '').toLowerCase();
        if (ls === 'failed_verification' || vs === 'failed_verification') {
            return '<span class="badge badge-danger-soft" title="Upstream source failed verification recently; confirm before applying">Re-verification failed</span>';
        }
        if (ls === 'unverified' || vs === 'stale' || vs === 'unverified') {
            return '<span class="badge badge-unverified" title="Listing has not been re-verified recently">Unverified</span>';
        }
        if (vs === 'verified') {
            return '<span class="badge badge-verified" title="Confirmed active from upstream source">Verified</span>';
        }
        return '';
    }

    function renderEligibilityBadge(rec) {
        const st = String(rec?.eligibility_status || '').toLowerCase();
        if (st === 'eligible') {
            return '<span class="badge badge-verified" title="Known eligibility requirements satisfied">Eligible</span>';
        }
        if (st === 'eligible_unverified') {
            const notes = (rec.eligibility_notes || []).join('; ');
            return `<span class="badge badge-unverified" title="${escapeHTML(notes || 'Some listing requirements were not specified')}">Verify reqs</span>`;
        }
        return '';
    }

    function computeProfileCompleteness() {
        if (!currentUser || !currentProfile) {
            return {
                pct: 0,
                signedIn: false,
                checks: [
                    { label: 'Sign in', done: false },
                    { label: 'Target roles', done: false },
                    { label: 'Skills', done: false },
                    { label: 'Grad year', done: false },
                    { label: 'Locations', done: false },
                    { label: 'Work mode', done: false },
                ],
                missingLabels: ['Sign in to save preferences & resume skills'],
            };
        }
        const checks = [
            { label: 'Full name', done: Boolean((currentUser.full_name || '').trim()) },
            { label: 'Graduation year', done: Boolean(currentProfile.graduation_year) },
            { label: 'Target roles', done: (currentProfile.preferred_roles || []).length > 0 },
            { label: 'Preferred domains', done: (currentProfile.preferred_domains || []).length > 0 },
            { label: 'Technical skills', done: (currentProfile.resume_skills || []).length > 0 },
            { label: 'Locations', done: (currentProfile.preferred_locations || []).length > 0 },
            { label: 'Employment type', done: (currentProfile.preferred_employment_types || []).length > 0 },
            { label: 'Work mode', done: (currentProfile.preferred_work_modes || []).length > 0 },
        ];
        const doneCount = checks.filter(c => c.done).length;
        const pct = Math.round((doneCount / checks.length) * 100);
        return {
            pct,
            signedIn: true,
            checks,
            missingLabels: checks.filter(c => !c.done).map(c => c.label),
        };
    }

    function updateProfileCompletenessUI() {
        const comp = computeProfileCompleteness();
        const ovPct = document.getElementById('ovCompletenessPct');
        const ovBar = document.getElementById('ovCompletenessBar');
        const ovSub = document.getElementById('ovCompletenessSub');
        const ovChecklist = document.getElementById('ovCompletenessChecklist');
        const ovBtn = document.getElementById('ovCompleteProfileBtn');
        if (ovPct) ovPct.textContent = `${comp.pct}%`;
        if (ovBar) ovBar.style.width = `${comp.pct}%`;
        if (ovSub) {
            ovSub.textContent = !comp.signedIn
                ? 'Sign in or analyze a resume to build your match profile'
                : (comp.missingLabels.length === 0
                    ? 'Profile complete — eligibility filters and skill matching active'
                    : `Add ${comp.missingLabels.slice(0, 3).join(', ')} for stronger recommendations`);
        }
        if (ovBtn) ovBtn.textContent = comp.signedIn ? 'Edit preferences' : 'Sign in';
        if (ovChecklist) {
            ovChecklist.innerHTML = comp.checks.map(c =>
                `<span class="check-pill ${c.done ? 'check-pill-done' : ''}">${c.done ? SVG_ICON.check + ' ' : ''}${escapeHTML(c.label)}</span>`
            ).join('');
        }

        const prPct = document.getElementById('profCompletenessPct');
        const prBar = document.getElementById('profCompletenessBar');
        const prHints = document.getElementById('profCompletenessHints');
        if (prPct) prPct.textContent = `${comp.pct}%`;
        if (prBar) prBar.style.width = `${comp.pct}%`;
        if (prHints) {
            prHints.textContent = comp.missingLabels.length === 0
                ? 'All preference categories completed for opportunity matching.'
                : `Missing: ${comp.missingLabels.join(', ')}`;
        }
    }

    const SVG_ICON = {
        check: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><polyline points="20 6 9 17 4 12"/></svg>',
        arrowRight: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="m12 5 7 7-7 7"/></svg>',
        trash: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>',
        external: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>',
        sync: '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 0 0-9-9 9.75 9.75 0 0 0-6.74 2.74L3 8"/><path d="M3 3v5h5"/><path d="M3 12a9 9 0 0 0 9 9 9.75 9.75 0 0 0 6.74-2.74L21 16"/><path d="M16 16h5v5"/></svg>'
    };

    // ==========================================
    // GLOBAL STATE
    // ==========================================

    let currentUser = null;
    let currentProfile = null;
    let currentAnalysisData = null;
    let availableRoles = [];
    let allSources = [];
    let savedOpportunityIds = new Set();

    function bindBackdropSafeClose(modalEl, onClose) {
        if (!modalEl) return;
        let downOnBackdrop = false;
        modalEl.addEventListener('mousedown', (e) => {
            downOnBackdrop = e.target === modalEl;
        });
        modalEl.addEventListener('click', (e) => {
            if (e.target === modalEl && downOnBackdrop) onClose();
            downOnBackdrop = false;
        });
    }

    const EXPLORE_STORAGE_KEY = 'cc_explore_filters_v1';
    const APPLICATION_STATUSES = [
        'Saved',
        'Preparing Application',
        'Applied',
        'Online Assessment',
        'Interview Scheduled',
        'Interview Completed',
        'Offer Received',
        'Rejected',
        'Withdrawn'
    ];

    const APP_STATUS_CLASS = {
        'Saved': 'status-badge',
        'Preparing Application': 'status-badge status-pill-under-review',
        'Applied': 'status-badge status-pill-applied',
        'Online Assessment': 'status-badge status-pill-under-review',
        'Interview Scheduled': 'status-badge status-interview',
        'Interview Completed': 'status-badge status-interview',
        'Offer Received': 'status-badge status-offer',
        'Rejected': 'status-badge status-rejected',
        'Withdrawn': 'status-badge'
    };

    const defaultExploreFilters = () => ({
        search: '',
        employment_type: [],
        work_mode: [],
        domain: [],
        location: [],
        stipend_bracket: [],
        experience: [],
        posted_after: 'any',
        deadline_before: '',
        source: [],
        sort: 'latest',
        page: 1,
        page_size: 12
    });

    function loadPersistedExploreFilters() {
        try {
            const raw = sessionStorage.getItem(EXPLORE_STORAGE_KEY);
            if (!raw) return defaultExploreFilters();
            return { ...defaultExploreFilters(), ...JSON.parse(raw) };
        } catch (_) {
            return defaultExploreFilters();
        }
    }

    function saveExploreFilters(state) {
        try {
            sessionStorage.setItem(EXPLORE_STORAGE_KEY, JSON.stringify(state));
        } catch (_) {
            // ignore storage errors
        }
    }

    let exploreFilters = loadPersistedExploreFilters();
    let appsFilters = {
        search: '',
        status: 'All',
        employment_type: 'All',
        work_mode: 'All',
        sort: 'updated',
        view: 'kanban'
    };
    let analyticsWindow = 'all';
    let pendingDeleteApp = null;

    // ==========================================
    // APP SHELL, THEME & NAVIGATION TABS
    // ==========================================

    const appSidebar = document.getElementById('appSidebar');
    const sidebarBackdrop = document.getElementById('sidebarBackdrop');
    const sidebarOpenBtn = document.getElementById('sidebarOpenBtn');
    const sidebarCloseBtn = document.getElementById('sidebarCloseBtn');
    const topbarContextTitle = document.getElementById('topbarContextTitle');
    const themeToggleBtn = document.getElementById('themeToggleBtn');
    const themeToggleLabel = document.getElementById('themeToggleLabel');

    function applyTheme(theme) {
        const normalized = theme === 'light' ? 'light' : 'dark';
        document.documentElement.dataset.theme = normalized;
        try { localStorage.setItem('cc_theme', normalized); } catch (_) {}
        if (themeToggleLabel) {
            themeToggleLabel.textContent = normalized === 'light' ? 'Dark mode' : 'Light mode';
        }
    }

    (function initTheme() {
        let saved = 'dark';
        try { saved = localStorage.getItem('cc_theme') || 'dark'; } catch (_) {}
        applyTheme(saved);
    })();

    themeToggleBtn?.addEventListener('click', () => {
        const current = document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
        applyTheme(current === 'light' ? 'dark' : 'light');
    });

    function setSidebarOpen(isOpen) {
        if (appSidebar) appSidebar.classList.toggle('open', isOpen);
        if (sidebarBackdrop) sidebarBackdrop.hidden = !isOpen;
    }

    sidebarOpenBtn?.addEventListener('click', () => setSidebarOpen(true));
    sidebarCloseBtn?.addEventListener('click', () => setSidebarOpen(false));
    sidebarBackdrop?.addEventListener('click', () => setSidebarOpen(false));

    const tabs = [
        document.getElementById('tab-dashboard'),
        document.getElementById('tab-analyzer'),
        document.getElementById('tab-explore'),
        document.getElementById('tab-applications'),
        document.getElementById('tab-analytics'),
        document.getElementById('tab-profile')
    ].filter(Boolean);

    const panels = {
        'tab-dashboard': document.getElementById('panel-dashboard'),
        'tab-analyzer': document.getElementById('panel-analyzer'),
        'tab-explore': document.getElementById('panel-explore'),
        'tab-applications': document.getElementById('panel-applications'),
        'tab-analytics': document.getElementById('panel-analytics'),
        'tab-profile': document.getElementById('panel-profile')
    };

    function switchTab(activeTab) {
        if (!activeTab) return;
        try { sessionStorage.setItem('cc_active_tab', activeTab.id); } catch (_) {}
        tabs.forEach(t => {
            const isActive = t === activeTab;
            t.classList.toggle('active', isActive);
            t.setAttribute('aria-selected', isActive ? 'true' : 'false');
            t.setAttribute('tabindex', isActive ? '0' : '-1');
            const panel = panels[t.id];
            if (panel) panel.hidden = !isActive;
        });

        if (topbarContextTitle) {
            topbarContextTitle.textContent = activeTab.textContent.trim();
        }
        setSidebarOpen(false);

        if (activeTab.id === 'tab-dashboard') loadDashboardOverview();
        else if (activeTab.id === 'tab-analyzer') loadHistory();
        else if (activeTab.id === 'tab-explore') initAndLoadExplore();
        else if (activeTab.id === 'tab-applications') loadApplicationsSection();
        else if (activeTab.id === 'tab-analytics') loadAnalyticsSection();
        else if (activeTab.id === 'tab-profile') renderProfileSection();
    }

    tabs.forEach((tab, idx) => {
        tab.addEventListener('click', () => switchTab(tab));
        tab.addEventListener('keydown', (e) => {
            if (e.key === 'ArrowRight' || e.key === 'ArrowDown') {
                e.preventDefault();
                const next = tabs[(idx + 1) % tabs.length];
                next.focus();
                switchTab(next);
            } else if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') {
                e.preventDefault();
                const prev = tabs[(idx - 1 + tabs.length) % tabs.length];
                prev.focus();
                switchTab(prev);
            }
        });
    });

    document.getElementById('dashGoAnalyzerBtn')?.addEventListener('click', () => switchTab(document.getElementById('tab-analyzer')));
    document.getElementById('dashGoExploreBtn')?.addEventListener('click', () => switchTab(document.getElementById('tab-explore')));
    document.getElementById('ovViewAllExploreBtn')?.addEventListener('click', () => switchTab(document.getElementById('tab-explore')));
    document.getElementById('ovViewAllAppsBtn')?.addEventListener('click', () => switchTab(document.getElementById('tab-applications')));
    document.getElementById('ovCompleteProfileBtn')?.addEventListener('click', () => {
        if (!currentUser) openAuthModal('login');
        else switchTab(document.getElementById('tab-profile'));
    });

    // ==========================================
    // AUTHENTICATION MODAL & SESSION MANAGEMENT
    // ==========================================

    const authModal = document.getElementById('authModal');
    const authForm = document.getElementById('authForm');
    const authTabLogin = document.getElementById('authTabLogin');
    const authTabRegister = document.getElementById('authTabRegister');
    const authNameGroup = document.getElementById('authNameGroup');
    const authFullName = document.getElementById('authFullName');
    const authModalTitle = document.getElementById('authModalTitle');
    const authSubmitBtn = document.getElementById('authSubmitBtn');
    const authModalErr = document.getElementById('authModalErr');
    let authMode = 'login';

    function openAuthModal(mode = 'login') {
        authMode = mode;
        const isReg = mode === 'register';
        authTabLogin.classList.toggle('active', !isReg);
        authTabRegister.classList.toggle('active', isReg);
        authNameGroup.hidden = !isReg;
        authFullName.required = isReg;
        authModalTitle.textContent = isReg ? 'Create account' : 'Sign in';
        authSubmitBtn.textContent = isReg ? 'Create account' : 'Sign in';
        authModalErr.hidden = true;
        authForm.reset();
        authModal.hidden = false;
        setTimeout(() => (isReg ? authFullName : document.getElementById('authEmail')).focus(), 40);
    }

    function closeAuthModal() {
        authModal.hidden = true;
    }

    authTabLogin?.addEventListener('click', () => openAuthModal('login'));
    authTabRegister?.addEventListener('click', () => openAuthModal('register'));
    document.getElementById('headerSignInBtn')?.addEventListener('click', () => openAuthModal('login'));
    document.getElementById('headerRegisterBtn')?.addEventListener('click', () => openAuthModal('register'));
    document.getElementById('appsGateLoginBtn')?.addEventListener('click', () => openAuthModal('login'));
    document.getElementById('appsGateRegisterBtn')?.addEventListener('click', () => openAuthModal('register'));
    document.getElementById('analyticsGateLoginBtn')?.addEventListener('click', () => openAuthModal('login'));
    document.getElementById('profileGateLoginBtn')?.addEventListener('click', () => openAuthModal('login'));
    document.getElementById('profileGateRegisterBtn')?.addEventListener('click', () => openAuthModal('register'));
    document.getElementById('authModalCloseBtn')?.addEventListener('click', closeAuthModal);
    document.getElementById('authCancelBtn')?.addEventListener('click', closeAuthModal);
    bindBackdropSafeClose(authModal, closeAuthModal);

    async function refreshSavedOpportunityIds() {
        savedOpportunityIds.clear();
        if (!currentUser) return;
        try {
            const res = await fetch('/api/applications');
            if (res.ok) {
                const data = await res.json();
                (data.applications || []).forEach(a => {
                    if (a.opportunity_id) savedOpportunityIds.add(Number(a.opportunity_id));
                });
            }
        } catch (_) {}
    }

    async function refreshAuthState() {
        try {
            const res = await fetch('/api/auth/me');
            const data = await res.json();
            if (data.csrf_token) csrfToken = data.csrf_token;
            if (res.ok && data.authenticated) {
                currentUser = data.user;
                currentProfile = data.profile;
                await refreshSavedOpportunityIds();
            } else {
                currentUser = null;
                currentProfile = null;
                savedOpportunityIds.clear();
            }
        } catch (_) {
            currentUser = null;
            currentProfile = null;
            savedOpportunityIds.clear();
        }
        updateAuthUI();
    }

    function updateAuthUI() {
        const guestHeader = document.getElementById('authHeaderControls');
        const userHeader = document.getElementById('authUserControls');
        const nameSpan = document.getElementById('headerUserName');
        const isAdmin = Boolean(currentUser && currentUser.role === 'admin');
        const syncModalBtn = document.getElementById('openSyncModalBtn');
        const syncBtn = document.getElementById('syncNowBtn');

        if (currentUser) {
            if (guestHeader) guestHeader.hidden = true;
            if (userHeader) userHeader.hidden = false;
            if (nameSpan) nameSpan.textContent = currentUser.full_name;
        } else {
            if (guestHeader) guestHeader.hidden = false;
            if (userHeader) userHeader.hidden = true;
        }
        if (syncModalBtn) syncModalBtn.hidden = !isAdmin;
        if (syncBtn) syncBtn.hidden = !isAdmin;
        syncAuthGates();
        updateProfileCompletenessUI();
    }

    function syncAuthGates() {
        const loggedIn = Boolean(currentUser);
        const setPair = (gateId, areaId) => {
            const g = document.getElementById(gateId);
            const a = document.getElementById(areaId);
            if (g) g.hidden = loggedIn;
            if (a) a.hidden = !loggedIn;
        };
        setPair('appsAuthGate', 'appsAuthenticatedArea');
        setPair('analyticsAuthGate', 'analyticsAuthenticatedArea');
        setPair('profileAuthGate', 'profileAuthenticatedArea');
    }

    authForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        authModalErr.hidden = true;
        const email = document.getElementById('authEmail').value.trim();
        const password = document.getElementById('authPassword').value;
        const fullName = authFullName.value.trim();
        const endpoint = authMode === 'register' ? '/api/auth/register' : '/api/auth/login';
        const payload = authMode === 'register' ? { email, full_name: fullName, password } : { email, password };

        authSubmitBtn.disabled = true;
        try {
            const res = await fetch(endpoint, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (res.ok && data.status === 'success') {
                if (data.csrf_token) csrfToken = data.csrf_token;
                currentUser = data.user;
                currentProfile = data.profile;
                await refreshSavedOpportunityIds();
                updateAuthUI();
                closeAuthModal();
                const active = tabs.find(t => t.classList.contains('active'));
                if (active) switchTab(active);
            } else {
                authModalErr.textContent = data.message || 'Authentication failed.';
                authModalErr.hidden = false;
            }
        } catch (_) {
            authModalErr.textContent = 'Network error during authentication.';
            authModalErr.hidden = false;
        } finally {
            authSubmitBtn.disabled = false;
        }
    });

    document.getElementById('headerLogoutBtn')?.addEventListener('click', async () => {
        const res = await fetch('/api/auth/logout', { method: 'POST' });
        try {
            const data = await res.json();
            if (data.csrf_token) csrfToken = data.csrf_token;
        } catch (_) {}
        currentUser = null;
        currentProfile = null;
        savedOpportunityIds.clear();
        updateAuthUI();
        const active = tabs.find(t => t.classList.contains('active'));
        if (active) switchTab(active);
    });

    // ==========================================
    // DASHBOARD OVERVIEW (TAB 0)
    // ==========================================

    async function loadDashboardOverview() {
        updateProfileCompletenessUI();
        try {
            const [histRes, srcRes, recRes] = await Promise.all([
                fetch('/api/history'),
                fetch('/api/opportunities/sources'),
                fetch('/api/opportunities/recommended')
            ]);
            if (histRes.ok) {
                const hd = await histRes.json();
                const scans = hd.scans || [];
                if (scans.length > 0) {
                    document.getElementById('ovAtsVal').textContent = `${scans[0].ats_score}%`;
                    document.getElementById('ovAtsSub').textContent = `${scans[0].target_role} · Readiness ${scans[0].readiness_score}%`;
                } else {
                    document.getElementById('ovAtsVal').textContent = '—';
                    document.getElementById('ovAtsSub').textContent = 'Run Resume Analyzer to benchmark';
                }
            }
            if (srcRes.ok) {
                const sd = await srcRes.json();
                document.getElementById('ovOppCountVal').textContent = sd.active_opportunities ?? 0;
                const integrated = (sd.sources || []).filter(s => s.last_sync_status === 'success').length;
                document.getElementById('ovSyncSub').textContent = integrated > 0
                    ? `${integrated} live sources active`
                    : 'Browse verified listings';
            }
            if (recRes.ok) {
                const rd = await recRes.json();
                renderCompactRecommendations('ovRecommendedPreview', rd.recommendations || [], rd.disclaimer);
            }
        } catch (_) {
            // graceful fallback
        }

        const ovAppVal = document.getElementById('ovAppCountVal');
        const ovAppSub = document.getElementById('ovAppSub');
        const ovUpVal = document.getElementById('ovUpcomingVal');
        const ovUpList = document.getElementById('ovUpcomingList');

        if (!currentUser) {
            ovAppVal.textContent = '0';
            ovAppSub.textContent = 'Sign in to manage applications';
            ovUpVal.textContent = '0';
            ovUpList.innerHTML = '<div class="history-empty">Sign in and add applications to track upcoming deadlines, assessments, and interviews.</div>';
            return;
        }

        try {
            const anRes = await fetch('/api/applications/analytics?window=all');
            if (anRes.ok) {
                const { analytics } = await anRes.json();
                ovAppVal.textContent = analytics.total;
                ovAppSub.textContent = `${analytics.total_applied} applied · ${analytics.offers} offers`;
                const upcoming = [
                    ...(analytics.upcoming_interviews || []).map(x => ({ ...x, kind: 'Interview' })),
                    ...(analytics.upcoming_assessments || []).map(x => ({ ...x, kind: 'Assessment' })),
                    ...(analytics.upcoming_follow_ups || []).map(x => ({ ...x, kind: 'Follow-up' }))
                ].sort((a, b) => a.date.localeCompare(b.date));
                ovUpVal.textContent = upcoming.length;
                if (upcoming.length === 0) {
                    ovUpList.innerHTML = '<div class="history-empty">No upcoming interviews, assessments, or follow-ups scheduled.</div>';
                } else {
                    ovUpList.innerHTML = upcoming.slice(0, 5).map(u => `
                        <div class="compact-list-item">
                            <div>
                                <div class="compact-list-title">${escapeHTML(u.position)} — ${escapeHTML(u.company)}</div>
                                <div class="compact-list-sub">${escapeHTML(u.kind)}</div>
                            </div>
                            <span class="compact-pill">${escapeHTML(u.date)}</span>
                        </div>
                    `).join('');
                }
            }
        } catch (_) {
            // ignore
        }
    }

    function renderCompactRecommendations(containerId, recs, disclaimer) {
        const el = document.getElementById(containerId);
        if (!el) return;
        if (!recs || recs.length === 0) {
            el.innerHTML = '<div class="history-empty">Sync opportunities and analyze your resume or set profile preferences to see personalized matches.</div>';
            return;
        }
        el.innerHTML = recs.slice(0, 4).map(r => `
            <div class="compact-list-item">
                <div>
                    <div class="compact-list-title">${escapeHTML(r.title)} · ${escapeHTML(r.company_name)}</div>
                    <div class="compact-list-sub">${escapeHTML((r.match_reasons || []).slice(0, 2).join(' · '))}</div>
                </div>
                <div style="display: inline-flex; align-items: center; gap: 6px; flex-shrink: 0;">
                    <span class="compact-pill">Est. ${escapeHTML(r.match_score)}%</span>
                    <button type="button" class="btn-secondary btn-sm ov-open-opp-btn" data-id="${escapeHTML(r.id)}">View</button>
                </div>
            </div>
        `).join('') + (disclaimer ? `<div class="role-hint">${escapeHTML(disclaimer)}</div>` : '');

        el.querySelectorAll('.ov-open-opp-btn').forEach(btn => {
            btn.addEventListener('click', () => openOpportunityDetail(Number(btn.dataset.id)));
        });
    }

    // ==========================================
    // RESUME & ATS ANALYZER (TAB 1 — PRESERVED)
    // ==========================================

    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('resumeFile');
    const dropzoneText = document.getElementById('dropzoneText');
    const clearFileBtn = document.getElementById('clearFileBtn');
    const analyzeForm = document.getElementById('analyzeForm');
    const submitBtn = document.getElementById('submitBtn');
    const dashboard = document.getElementById('dashboard');
    const targetRoleSelect = document.getElementById('targetRole');
    const roleHintText = document.getElementById('roleHintText');
    const analyzeErrorBanner = document.getElementById('analyzeErrorBanner');
    const analyzeErrorMessage = document.getElementById('analyzeErrorMessage');

    function showAnalyzeError(msg) {
        if (!analyzeErrorBanner || !analyzeErrorMessage) return;
        analyzeErrorMessage.textContent = msg;
        analyzeErrorBanner.hidden = false;
    }

    function hideAnalyzeError() {
        if (analyzeErrorBanner) analyzeErrorBanner.hidden = true;
    }

    async function loadRoles() {
        try {
            const res = await fetch('/api/roles');
            if (!res.ok) return;
            const data = await res.json();
            if (data.status === 'success' && Array.isArray(data.roles) && data.roles.length > 0) {
                availableRoles = data.roles;
                const previousVal = targetRoleSelect.value;
                targetRoleSelect.innerHTML = '';
                data.roles.forEach(role => {
                    const opt = document.createElement('option');
                    opt.value = role.role_name;
                    opt.textContent = role.role_name;
                    targetRoleSelect.appendChild(opt);
                });
                if (data.roles.some(r => r.role_name === previousVal)) {
                    targetRoleSelect.value = previousVal;
                }
                updateRoleHint();
            }
        } catch (_) {
            // fallback to SSR options
        }
    }

    function updateRoleHint() {
        if (!roleHintText) return;
        const selected = availableRoles.find(r => r.role_name === targetRoleSelect.value);
        roleHintText.textContent = selected ? selected.description : '';
    }

    targetRoleSelect?.addEventListener('change', updateRoleHint);

    function updateDropzoneUI(fileOrName) {
        hideAnalyzeError();
        if (fileOrName && typeof fileOrName === 'object') {
            const name = fileOrName.name || 'resume';
            const sizeBytes = Number(fileOrName.size || 0);
            const ext = name.includes('.') ? '.' + name.split('.').pop().toLowerCase() : '';
            if (!['.pdf', '.docx', '.txt'].includes(ext)) {
                resetDropzoneUI();
                showAnalyzeError('Unsupported file format. Please upload a PDF, DOCX, or TXT resume.');
                return;
            }
            if (sizeBytes > 10 * 1024 * 1024) {
                resetDropzoneUI();
                showAnalyzeError('Selected file exceeds the 10 MB limit.');
                return;
            }
            const sizeText = sizeBytes >= 1024 * 1024
                ? `${(sizeBytes / (1024 * 1024)).toFixed(2)} MB`
                : `${Math.max(1, Math.round(sizeBytes / 1024))} KB`;
            dropzoneText.innerHTML = `<span class="positive-text">${SVG_ICON.check}</span> Selected: <strong>${escapeHTML(name)}</strong> <span class="compact-pill">${escapeHTML(sizeText)}</span>`;
        } else {
            dropzoneText.innerHTML = `<span class="positive-text">${SVG_ICON.check}</span> Selected file: <strong>${escapeHTML(String(fileOrName || ''))}</strong>`;
        }
        if (clearFileBtn) clearFileBtn.hidden = false;
    }

    function resetDropzoneUI() {
        if (fileInput) fileInput.value = '';
        if (dropzoneText) dropzoneText.textContent = 'Drop a PDF, DOCX, or TXT file here, or click to select';
        if (clearFileBtn) clearFileBtn.hidden = true;
    }

    if (dropzone && fileInput) {
        dropzone.addEventListener('click', () => fileInput.click());
        dropzone.addEventListener('keydown', (e) => {
            if (e.key === 'Enter' || e.key === ' ') {
                e.preventDefault();
                fileInput.click();
            }
        });
        dropzone.addEventListener('dragover', (e) => { e.preventDefault(); dropzone.classList.add('dragover'); });
        dropzone.addEventListener('dragleave', () => dropzone.classList.remove('dragover'));
        dropzone.addEventListener('drop', (e) => {
            e.preventDefault();
            dropzone.classList.remove('dragover');
            if (e.dataTransfer.files.length > 0) {
                fileInput.files = e.dataTransfer.files;
                updateDropzoneUI(fileInput.files[0]);
            }
        });
        fileInput.addEventListener('change', () => {
            if (fileInput.files.length > 0) updateDropzoneUI(fileInput.files[0]);
            else resetDropzoneUI();
        });
    }

    clearFileBtn?.addEventListener('click', resetDropzoneUI);
    document.getElementById('exportPdfBtn')?.addEventListener('click', () => window.print());

    analyzeForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        hideAnalyzeError();

        const hasFile = fileInput && fileInput.files && fileInput.files.length > 0;
        const pastedText = (document.getElementById('resumeText')?.value || '').trim();
        if (!hasFile && !pastedText) {
            showAnalyzeError('Please upload a resume file (PDF, DOCX, or TXT) or paste your resume text.');
            return;
        }

        const formData = new FormData(analyzeForm);
        submitBtn.disabled = true;
        submitBtn.textContent = 'Analyzing resume...';

        try {
            const response = await fetch('/api/analyze', { method: 'POST', body: formData });
            const data = await response.json();
            if (response.ok && data.status === 'success') {
                currentAnalysisData = data;
                renderDashboard(data);
                dashboard.classList.remove('dashboard-hidden');
                dashboard.scrollIntoView({ behavior: 'auto', block: 'start' });
                loadHistory();
                if (currentUser) refreshAuthState();
            } else {
                showAnalyzeError(data.message || 'Failed to analyze resume.');
            }
        } catch (_) {
            showAnalyzeError('Failed to connect to backend server. Make sure Flask app is running.');
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Analyze resume';
        }
    });

    let pendingSwitchRole = '';
    document.getElementById('switchRoleBtn')?.addEventListener('click', () => {
        if (!pendingSwitchRole || !targetRoleSelect) return;
        targetRoleSelect.value = pendingSwitchRole;
        updateRoleHint();
        analyzeForm?.dispatchEvent(new Event('submit', { cancelable: true }));
    });

    const toggleMethodologyBtn = document.getElementById('toggleMethodologyBtn');
    const scoreMethodologyPanel = document.getElementById('scoreMethodologyPanel');
    toggleMethodologyBtn?.addEventListener('click', () => {
        if (!scoreMethodologyPanel) return;
        const willShow = scoreMethodologyPanel.hidden;
        scoreMethodologyPanel.hidden = !willShow;
        toggleMethodologyBtn.setAttribute('aria-expanded', willShow ? 'true' : 'false');
        toggleMethodologyBtn.textContent = willShow ? 'Hide formula & weights' : 'View formula & weights';
    });

    function renderDashboard(data) {
        const candidate = data.candidate || {};
        document.getElementById('resCandidateName').textContent = `${candidate.name || 'Candidate'} — Evaluation`;
        document.getElementById('resRoleTitle').textContent = `Target role: ${data.target_role} (${candidate.filename || 'resume'})`;
        const descEl = document.getElementById('resRoleDesc');
        if (descEl) descEl.textContent = data.role_description || '';

        const metaRow = document.getElementById('candidateMetaRow');
        if (metaRow) {
            const metaItems = [
                { prefix: 'Email', label: candidate.email || 'Not found', missing: !candidate.email || candidate.email === 'Not found' },
                { prefix: 'Phone', label: candidate.phone || 'Not found', missing: !candidate.phone || candidate.phone === 'Not found' },
                { prefix: 'LinkedIn', label: candidate.linkedin || 'Not found', missing: !candidate.linkedin || candidate.linkedin === 'Not found' },
                { prefix: 'GitHub', label: candidate.github || 'Not found', missing: !candidate.github || candidate.github === 'Not found' },
                { prefix: '', label: `${candidate.word_count || 0} words · ${candidate.bullet_count || 0} bullets`, missing: false }
            ];
            metaRow.innerHTML = metaItems.map(item => {
                const text = item.prefix ? `${item.prefix}: ${item.label}` : item.label;
                return `<span class="meta-pill">${escapeHTML(text)}</span>`;
            }).join('');
        }

        const ml = data.ml_prediction || {};
        const switchRoleBtn = document.getElementById('switchRoleBtn');
        const topProbsEl = document.getElementById('mlTopProbs');

        if (ml.predicted_role && ml.predicted_role !== 'Unknown') {
            document.getElementById('mlPredictedRoleText').textContent = `Predicted role: ${ml.predicted_role}`;
            document.getElementById('mlConfidenceText').textContent = `${ml.confidence ?? 0}%`;

            if (topProbsEl && ml.probabilities) {
                const sorted = Object.entries(ml.probabilities).sort((a, b) => b[1] - a[1]).slice(0, 3);
                topProbsEl.innerHTML = sorted
                    .map(([role, pct]) => `<span class="prob-chip">${escapeHTML(role)}: ${escapeHTML(pct)}%</span>`)
                    .join('');
            }

            if (switchRoleBtn) {
                const canSwitch = ml.predicted_role !== data.target_role &&
                    Array.from(targetRoleSelect.options).some(o => o.value === ml.predicted_role);
                pendingSwitchRole = canSwitch ? ml.predicted_role : '';
                switchRoleBtn.hidden = !canSwitch;
            }
        } else {
            document.getElementById('mlPredictedRoleText').textContent = `Target category: ${data.target_role}`;
            document.getElementById('mlConfidenceText').textContent = 'N/A';
            if (topProbsEl) topProbsEl.innerHTML = '';
            pendingSwitchRole = '';
            if (switchRoleBtn) switchRoleBtn.hidden = true;
        }

        const sc = data.scorecard || {};
        requestAnimationFrame(() => {
            setGaugeValue('atsGauge', 'atsScoreValue', data.job_compatibility_score ?? data.ats_score);
            setGaugeValue('readinessGauge', 'readinessScoreValue', data.resume_quality_score ?? data.readiness_score);
            setProgressBar('barTech', 'scoreTechVal', sc.technical_alignment ?? 0);
            setProgressBar('barRead', 'scoreReadVal', sc.ats_readability ?? 0);
            setProgressBar('barImpact', 'scoreImpactVal', sc.impact_metrics ?? 0);
            setProgressBar('barStruct', 'scoreStructVal', sc.structure_formatting ?? 0);
        });

        // Phase 4 Score Breakdown & Methodology Disclosure
        const sb = data.score_breakdown || {};
        const sm = data.score_methodology || {};
        const methDiscEl = document.getElementById('methodologyDisclaimer');
        if (methDiscEl && sm.disclaimer) methDiscEl.textContent = sm.disclaimer;

        const compEl = document.getElementById('methodologyComponents');
        if (compEl) {
            const comps = (sb && typeof sb.components === 'object' && sb.components) ? sb.components : sb;
            const formatDetailText = (key, raw) => {
                if (!raw) return '';
                if (typeof raw === 'string') return raw;
                if (typeof raw !== 'object') return String(raw);
                if (key === 'resume_structure') {
                    const checks = [raw.has_skills_section, raw.has_education_section, raw.has_projects_or_experience].filter(Boolean).length;
                    return `${raw.word_count ?? 0} words · ${checks}/3 core sections · ${raw.has_email ? 'contact present' : 'missing contact'}`;
                }
                if (key === 'project_and_experience_relevance') {
                    return `${raw.project_count ?? 0} projects · ${raw.internship_count ?? 0} internships · ${raw.work_experience_count ?? 0} roles · ${raw.metrics_count ?? 0} metrics`;
                }
                if (key === 'readability_and_formatting') {
                    const weakLen = (raw.weak_verb_phrases || []).length;
                    const repLen = (raw.repeated_content_flags || []).length;
                    return `${raw.bullet_count ?? 0} bullets · ${weakLen} weak phrase${weakLen === 1 ? '' : 's'} · ${repLen} repeat${repLen === 1 ? '' : 's'}`;
                }
                return '';
            };
            const labels = [
                { key: 'technical_skill_alignment', title: 'Technical skills' },
                { key: 'job_description_relevance', title: 'JD relevance' },
                { key: 'resume_structure', title: 'Structure' },
                { key: 'project_and_experience_relevance', title: 'Projects & exp.' },
                { key: 'readability_and_formatting', title: 'Readability' },
            ];
            const itemsHtml = labels
                .filter(l => comps && comps[l.key])
                .map(l => {
                    const c = comps[l.key];
                    const score = c.score ?? 0;
                    const weightPct = c.weight !== undefined ? `${Math.round(Number(c.weight) * 100)}% weight` : (c.max_points ? `Max ${c.max_points} pts` : 'Scored');
                    const ratio = Math.round(score);
                    const detailStr = formatDetailText(l.key, c.detail);
                    const detail = detailStr ? `<span class="method-comp-detail">${escapeHTML(detailStr)}</span>` : '';
                    return `
                        <div class="method-comp-item" title="${escapeHTML(detailStr)}">
                            <span class="method-comp-label">${escapeHTML(l.title)}</span>
                            <span class="method-comp-val tabular">${escapeHTML(ratio)}%</span>
                            <span class="method-comp-meta">${escapeHTML(weightPct)}</span>
                            ${detail}
                        </div>
                    `;
                }).join('');
            compEl.innerHTML = itemsHtml || '<span class="empty-inline">Detailed breakdown available for new scans.</span>';
        }

        const missingInfoEl = document.getElementById('methodologyMissingInfo');
        if (missingInfoEl) {
            const missingInfo = sb.important_missing_information || [];
            if (missingInfo.length > 0) {
                missingInfoEl.hidden = false;
                missingInfoEl.innerHTML = `<strong>Important missing items:</strong> ${missingInfo.map(escapeHTML).join(' · ')}`;
            } else {
                missingInfoEl.hidden = true;
            }
        }

        const formulasEl = document.getElementById('methodologyFormulas');
        if (formulasEl) {
            const jf = sm.job_compatibility_formula || 'Weighted sum of skill coverage (45%) + JD similarity (30%) + projects/exp (25%).';
            const qf = sm.resume_quality_formula || 'Weighted sum of structure (35%) + readability/impact (35%) + skill evidence (30%).';
            formulasEl.innerHTML = `
                <div class="formula-box"><strong>Job compatibility formula:</strong><br>${escapeHTML(jf)}</div>
                <div class="formula-box"><strong>Resume quality formula:</strong><br>${escapeHTML(qf)}</div>
            `;
        }

        // Phase 4 Extracted Candidate Intelligence Card
        const provEl = document.getElementById('intelProvenanceBadge');
        if (provEl) {
            const diag = candidate.extraction_diagnostics || {};
            const fmt = (diag.format || 'text').toUpperCase();
            const pgText = diag.page_count ? ` · ${diag.page_count} page${diag.page_count > 1 ? 's' : ''}` : '';
            const colText = diag.multi_column_detected ? ' · Multi-column ordered' : '';
            provEl.textContent = `${fmt}${pgText}${colText}`;
        }

        const eduEl = document.getElementById('intelEducationBody');
        if (eduEl) {
            const ed = candidate.education || {};
            if (ed.has_education || candidate.degree || candidate.college || candidate.graduation_year) {
                const parts = [];
                if (candidate.degree) parts.push(`<div><strong>Degree:</strong> ${escapeHTML(candidate.degree)}</div>`);
                if (candidate.college) parts.push(`<div><strong>Institution:</strong> ${escapeHTML(candidate.college)}</div>`);
                if (candidate.graduation_year) parts.push(`<div><strong>Graduation batch:</strong> ${escapeHTML(candidate.graduation_year)}</div>`);
                eduEl.innerHTML = parts.length ? parts.join('') : '<span>Education section detected.</span>';
            } else {
                eduEl.innerHTML = '<span class="empty-inline">No formal education block detected.</span>';
            }
        }

        const secEl = document.getElementById('intelSectionsBody');
        if (secEl) {
            const detected = candidate.sections_detected || [];
            const missingSecs = candidate.missing_sections || [];
            const detHtml = detected.map(s => `<span class="skill-chip skill-chip-matched">${escapeHTML(s)}</span>`).join('');
            const misHtml = missingSecs.map(s => `<span class="skill-chip skill-chip-gap">Missing: ${escapeHTML(s)}</span>`).join('');
            secEl.innerHTML = (detHtml + misHtml) || '<span class="empty-inline">Standard section headings not detected.</span>';
        }

        const expEl = document.getElementById('intelExperienceBody');
        if (expEl) {
            const projs = candidate.projects || [];
            const interns = candidate.internship_experience || [];
            const work = candidate.work_experience || [];
            const lines = [
                `<div><strong>Internships:</strong> ${interns.length}${interns[0]?.title ? ' — ' + escapeHTML(interns[0].title) : ''}</div>`,
                `<div><strong>Work experience entries:</strong> ${work.length}${work[0]?.title ? ' — ' + escapeHTML(work[0].title) : ''}</div>`,
                `<div><strong>Projects detected:</strong> ${projs.length}${projs[0]?.title ? ' — ' + escapeHTML(projs[0].title) : ''}</div>`,
            ];
            expEl.innerHTML = lines.join('');
        }

        const certEl = document.getElementById('intelCertsBody');
        if (certEl) {
            const certs = candidate.certifications || [];
            certEl.innerHTML = certs.length > 0
                ? certs.slice(0, 5).map(c => `<div>• ${escapeHTML(c)}</div>`).join('')
                : '<span class="empty-inline">No certifications detected.</span>';
        }

        const catEl = document.getElementById('intelCategorizedSkills');
        if (catEl) {
            const cats = candidate.skill_categories || {};
            const entries = Object.entries(cats).filter(([, arr]) => Array.isArray(arr) && arr.length > 0);
            if (entries.length === 0) {
                catEl.innerHTML = '<span class="empty-inline">No categorized skills extracted yet.</span>';
            } else {
                catEl.innerHTML = entries.map(([catName, skArr]) => `
                    <div class="intel-cat-card">
                        <div class="intel-cat-title">${escapeHTML(catName)}</div>
                        <div class="skills-container">${skArr.map(s => `<span class="skill-chip">${escapeHTML(s)}</span>`).join('')}</div>
                    </div>
                `).join('');
            }
        }

        const gap = data.skill_gap || {};
        renderSkillList('acquiredCoreSkills', gap.acquired_core || [], 'skill-chip skill-chip-matched', 'No target core skills matched yet.');
        renderSkillList('missingCoreSkills', gap.missing_core || [], 'skill-chip skill-chip-missing', 'All core skills matched.', 'var(--success)');
        renderSkillList('acquiredOptionalSkills', gap.acquired_optional || [], 'skill-chip skill-chip-matched', 'No optional skills detected.');
        renderSkillList('missingOptionalSkills', gap.missing_optional || [], 'skill-chip', 'All optional skills matched.');

        const jdCard = document.getElementById('customJdResultsCard');
        const jdAnalysis = data.custom_jd_analysis || {};
        if (jdCard) {
            if (jdAnalysis.has_custom_jd) {
                jdCard.hidden = false;
                renderSkillList('jdMatchedSkills', jdAnalysis.matched_skills || [], 'skill-chip skill-chip-matched', 'No exact JD keywords matched yet.');
                renderSkillList('jdMissingSkills', jdAnalysis.missing_skills || [], 'skill-chip skill-chip-missing', 'All extracted JD keywords matched.', 'var(--success)');
            } else {
                jdCard.hidden = true;
            }
        }

        const enhList = document.getElementById('enhancementsList');
        enhList.innerHTML = '';
        const enhancements = data.enhancements || [];
        if (enhancements.length === 0) {
            enhList.innerHTML = `<li class="positive-text">${SVG_ICON.check} <span>Resume format checks passed.</span></li>`;
        } else {
            enhancements.forEach(tip => {
                enhList.innerHTML += `
                    <li>
                        <span style="color: var(--accent); margin-top: 2px; flex-shrink: 0;">${SVG_ICON.arrowRight}</span>
                        <span>${escapeHTML(tip)}</span>
                    </li>`;
            });
        }

        const boostContainer = document.getElementById('boostKeywordsContainer');
        const copyHint = document.getElementById('copyKeywordHint');
        boostContainer.innerHTML = '';
        const boostKeywords = data.boost_keywords || [];
        if (boostKeywords.length === 0) {
            boostContainer.innerHTML = '<span class="empty-inline">All recommended role keywords are present.</span>';
        } else {
            boostKeywords.forEach(kw => {
                const btn = document.createElement('button');
                btn.type = 'button';
                btn.className = 'skill-chip skill-chip-clickable';
                btn.textContent = `+ ${kw}`;
                btn.addEventListener('click', async () => {
                    try {
                        await navigator.clipboard.writeText(kw);
                        if (copyHint) {
                            copyHint.textContent = `Copied "${kw}"`;
                            setTimeout(() => { copyHint.textContent = 'Click any keyword to copy'; }, 1800);
                        }
                    } catch (_) {}
                });
                boostContainer.appendChild(btn);
            });
        }

        const timeline = document.getElementById('roadmapTimeline');
        timeline.innerHTML = '';
        (data.learning_roadmap || []).forEach(step => {
            timeline.innerHTML += `
                <div class="timeline-item">
                    <div class="timeline-dot"></div>
                    <div class="timeline-week">${escapeHTML(step.week)}</div>
                    <div class="timeline-title">${escapeHTML(step.title)}</div>
                    <div class="timeline-desc">${escapeHTML(step.details)}</div>
                </div>`;
        });

        const projectsList = document.getElementById('recommendedProjectsList');
        projectsList.innerHTML = '';
        (data.recommended_projects || []).forEach(proj => {
            projectsList.innerHTML += `<li style="margin-bottom: 8px; font-weight: 500;">${escapeHTML(proj)}</li>`;
        });
    }

    function renderSkillList(containerId, items, badgeClass, emptyText, emptyColor = 'var(--text-3)') {
        const el = document.getElementById(containerId);
        if (!el) return;
        el.innerHTML = '';
        if (!items || items.length === 0) {
            el.innerHTML = `<span style="color: ${emptyColor}; font-size: 13px;">${escapeHTML(emptyText)}</span>`;
            return;
        }
        items.forEach(skill => {
            el.innerHTML += `<span class="${badgeClass}">${escapeHTML(skill)}</span>`;
        });
    }

    function setGaugeValue(gaugeId, textId, score) {
        const val = Math.min(Math.max(Number(score) || 0, 0), 100);
        const circle = document.getElementById(gaugeId);
        const textElem = document.getElementById(textId);
        const radius = circle.r.baseVal.value;
        const circumference = 2 * Math.PI * radius;
        circle.style.strokeDasharray = `${circumference} ${circumference}`;
        circle.style.strokeDashoffset = circumference - (val / 100) * circumference;
        textElem.textContent = `${val}%`;
    }

    function setProgressBar(barId, labelId, score) {
        const val = Math.min(Math.max(Number(score) || 0, 0), 100);
        document.getElementById(barId).style.width = `${val}%`;
        document.getElementById(labelId).textContent = `${val}%`;
    }

    // Scan History
    const historyListEl = document.getElementById('historyList');
    const historyTrendEl = document.getElementById('historyTrendContainer');

    async function loadHistory() {
        if (!historyListEl) return;
        try {
            const res = await fetch('/api/history');
            if (!res.ok) throw new Error('Failed');
            const data = await res.json();
            if (data.status === 'success') renderHistory(data.scans || []);
        } catch (_) {
            historyListEl.innerHTML = '<div class="history-empty">Could not load scan history.</div>';
        }
    }

    function renderHistoryTrend(scans) {
        if (!historyTrendEl) return;
        if (!scans || scans.length < 2) {
            historyTrendEl.hidden = true;
            historyTrendEl.innerHTML = '';
            return;
        }
        const points = scans.slice(0, 10).reverse();
        const width = 680, height = 140;
        const padLeft = 36, padRight = 16, padTop = 14, padBottom = 24;
        const plotW = width - padLeft - padRight;
        const plotH = height - padTop - padBottom;
        const mapX = (i) => points.length === 1 ? padLeft : padLeft + (i / (points.length - 1)) * plotW;
        const mapY = (s) => padTop + (1 - Math.min(Math.max(Number(s) || 0, 0), 100) / 100) * plotH;

        const atsPts = points.map((s, i) => `${mapX(i).toFixed(1)},${mapY(s.ats_score).toFixed(1)}`).join(' ');
        const rdyPts = points.map((s, i) => `${mapX(i).toFixed(1)},${mapY(s.readiness_score).toFixed(1)}`).join(' ');
        const atsDots = points.map((s, i) => `<circle cx="${mapX(i).toFixed(1)}" cy="${mapY(s.ats_score).toFixed(1)}" r="2.8" fill="var(--accent)"/>`).join('');
        const rdyDots = points.map((s, i) => `<circle cx="${mapX(i).toFixed(1)}" cy="${mapY(s.readiness_score).toFixed(1)}" r="2.4" fill="var(--info)"/>`).join('');

        const firstLabel = (points[0].timestamp || '').slice(0, 10) || 'Start';
        const lastLabel = (points[points.length - 1].timestamp || '').slice(0, 10) || 'Latest';

        historyTrendEl.hidden = false;
        historyTrendEl.innerHTML = `
            <div class="history-trend-header">
                <span class="history-trend-title">Score trend (last ${points.length} scans)</span>
                <div class="history-legend">
                    <span class="legend-item"><span class="legend-swatch"></span>ATS score</span>
                    <span class="legend-item"><span class="legend-swatch legend-swatch-alt"></span>Readiness score</span>
                </div>
            </div>
            <svg class="history-trend-svg" viewBox="0 0 ${width} ${height}" aria-label="Resume score progression chart">
                <line x1="${padLeft}" y1="${mapY(100)}" x2="${width - padRight}" y2="${mapY(100)}" stroke="var(--border)" stroke-dasharray="3 3" stroke-width="1"/>
                <line x1="${padLeft}" y1="${mapY(50)}" x2="${width - padRight}" y2="${mapY(50)}" stroke="var(--border)" stroke-dasharray="3 3" stroke-width="1"/>
                <line x1="${padLeft}" y1="${mapY(0)}" x2="${width - padRight}" y2="${mapY(0)}" stroke="var(--border-strong)" stroke-width="1"/>
                <text x="${padLeft - 8}" y="${mapY(100) + 3}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">100</text>
                <text x="${padLeft - 8}" y="${mapY(50) + 3}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">50</text>
                <text x="${padLeft - 8}" y="${mapY(0) + 3}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">0</text>
                <polyline fill="none" stroke="var(--accent)" stroke-width="2" points="${atsPts}"/>
                <polyline fill="none" stroke="var(--info)" stroke-width="1.75" stroke-dasharray="4 3" points="${rdyPts}"/>
                ${atsDots}
                ${rdyDots}
                <text x="${padLeft}" y="${height - 6}" text-anchor="start" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">${escapeHTML(firstLabel)}</text>
                <text x="${width - padRight}" y="${height - 6}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">${escapeHTML(lastLabel)}</text>
            </svg>
        `;
    }

    function renderHistory(scans) {
        renderHistoryTrend(scans);
        if (!scans || scans.length === 0) {
            historyListEl.innerHTML = '<div class="history-empty">No resume scans recorded yet.</div>';
            return;
        }
        historyListEl.innerHTML = '';
        scans.forEach(scan => {
            const item = document.createElement('div');
            item.className = 'history-item';
            const viewBtnHtml = scan.has_full_report
                ? `<button type="button" class="btn-secondary btn-sm history-view-btn" data-id="${escapeHTML(scan.id)}">Load report</button>`
                : '';
            item.innerHTML = `
                <div class="history-item-main">
                    <div class="history-item-title">${escapeHTML(scan.user_name)} — ${escapeHTML(scan.target_role)}</div>
                    <div class="history-item-meta">${escapeHTML(scan.timestamp)}${scan.filename ? ' · ' + escapeHTML(scan.filename) : ''}</div>
                </div>
                <div class="history-item-actions">
                    <span class="compact-pill">ATS ${escapeHTML(scan.ats_score)}%</span>
                    <span class="compact-pill" style="color: var(--info);">Readiness ${escapeHTML(scan.readiness_score)}%</span>
                    ${viewBtnHtml}
                    <button type="button" class="icon-btn history-delete-btn" data-id="${escapeHTML(scan.id)}" aria-label="Delete scan ${escapeHTML(scan.id)}">
                        ${SVG_ICON.trash}
                    </button>
                </div>
            `;
            item.querySelector('.history-view-btn')?.addEventListener('click', async () => {
                const res = await fetch(`/api/history/${scan.id}`);
                const data = await res.json();
                if (res.ok && data.status === 'success' && data.scan?.report) {
                    currentAnalysisData = data.scan.report;
                    renderDashboard(data.scan.report);
                    dashboard.classList.remove('dashboard-hidden');
                    dashboard.scrollIntoView({ behavior: 'smooth' });
                }
            });
            item.querySelector('.history-delete-btn')?.addEventListener('click', async () => {
                const res = await fetch(`/api/history/${scan.id}`, { method: 'DELETE' });
                if (res.ok) await loadHistory();
            });
            historyListEl.appendChild(item);
        });
    }

    document.getElementById('refreshHistoryBtn')?.addEventListener('click', loadHistory);

    // ==========================================
    // EXPLORE OPPORTUNITIES MODULE (TAB 2)
    // ==========================================

    let exploreInitialized = false;
    const exploreSearchInput = document.getElementById('exploreSearchInput');
    const exploreSortSelect = document.getElementById('exploreSortSelect');
    const filterSidebar = document.getElementById('exploreFilterSidebar');
    const exploreCardsGrid = document.getElementById('exploreCardsGrid');

    async function initAndLoadExplore() {
        if (!exploreInitialized) {
            exploreInitialized = true;
            await loadSourcesDirectory();
            syncExploreControlsFromState();
        }
        await Promise.all([loadExploreOpportunities(), loadRecommendations()]);
    }

    async function loadSourcesDirectory() {
        try {
            const res = await fetch('/api/opportunities/sources');
            const data = await res.json();
            if (res.ok && data.status === 'success') {
                allSources = data.sources || [];
                renderSourceFilterCheckboxes();
                renderExternalPortalsGrid();
            }
        } catch (_) {}
    }

    function renderSourceFilterCheckboxes() {
        const container = document.getElementById('filterSourceGroup');
        if (!container) return;
        const integrated = allSources.filter(s => s.integration_mode !== 'external_search_only');
        container.innerHTML = integrated.map(src => `
            <label class="filter-check">
                <input type="checkbox" value="${escapeHTML(src.id)}"> ${escapeHTML(src.name)}
            </label>
        `).join('');
    }

    function buildExternalSearchUrl(template, search, location) {
        const q = (search || 'software developer intern').trim();
        const qSlug = q.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '') || 'software';
        const loc = (location && location.length > 0 ? location[0] : 'India').trim();
        return template
            .replace(/\{query_slug\}/g, encodeURIComponent(qSlug))
            .replace(/\{query\}/g, encodeURIComponent(q))
            .replace(/\{location\}/g, encodeURIComponent(loc));
    }

    function renderExternalPortalsGrid() {
        const grid = document.getElementById('externalPortalsGrid');
        if (!grid) return;
        const externalSources = allSources.filter(s => s.integration_mode === 'external_search_only' || s.id === 'unstop');
        grid.innerHTML = externalSources.map(src => {
            const href = buildExternalSearchUrl(src.search_url_template || src.base_url, exploreFilters.search, exploreFilters.location);
            if (!isSafeHttpUrl(href)) return '';
            return `
                <a href="${escapeHTML(href)}" target="_blank" rel="noopener noreferrer" class="portal-link-card">
                    <div>
                        <div class="portal-name">${escapeHTML(src.name)}</div>
                        <div class="portal-note">${escapeHTML(src.badge_text || 'External search')}</div>
                    </div>
                    <span style="color: var(--text-3); flex-shrink: 0;">${SVG_ICON.external}</span>
                </a>
            `;
        }).join('');
    }

    function syncCheckboxes(containerId, selectedValues) {
        const el = document.getElementById(containerId);
        if (!el) return;
        const set = new Set(selectedValues || []);
        el.querySelectorAll('input[type="checkbox"]').forEach(cb => {
            cb.checked = set.has(cb.value);
        });
    }

    function readCheckboxes(containerId) {
        const el = document.getElementById(containerId);
        if (!el) return [];
        return Array.from(el.querySelectorAll('input[type="checkbox"]:checked')).map(cb => cb.value);
    }

    function syncQuickChips() {
        const empSet = new Set(exploreFilters.employment_type);
        document.querySelectorAll('#quickEmpChips .chip').forEach(ch => {
            const val = ch.dataset.emp;
            const active = val === 'All' ? empSet.size === 0 : empSet.has(val);
            ch.classList.toggle('active', active);
            ch.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
        const modeSet = new Set(exploreFilters.work_mode);
        document.querySelectorAll('#quickModeChips .chip').forEach(ch => {
            const val = ch.dataset.mode;
            const active = val === 'All' ? modeSet.size === 0 : modeSet.has(val);
            ch.classList.toggle('active', active);
            ch.setAttribute('aria-pressed', active ? 'true' : 'false');
        });
    }

    function syncExploreControlsFromState() {
        if (exploreSearchInput) exploreSearchInput.value = exploreFilters.search || '';
        if (exploreSortSelect) exploreSortSelect.value = exploreFilters.sort || 'latest';
        syncCheckboxes('filterEmpGroup', exploreFilters.employment_type);
        syncCheckboxes('filterModeGroup', exploreFilters.work_mode);
        syncCheckboxes('filterDomainGroup', exploreFilters.domain);
        syncCheckboxes('filterLocationGroup', exploreFilters.location);
        syncCheckboxes('filterStipendGroup', exploreFilters.stipend_bracket);
        syncCheckboxes('filterExpGroup', exploreFilters.experience);
        syncCheckboxes('filterSourceGroup', exploreFilters.source);
        const postedSel = document.getElementById('filterPostedSelect');
        if (postedSel) postedSel.value = exploreFilters.posted_after || 'any';
        const deadSel = document.getElementById('filterDeadlineSelect');
        if (deadSel) deadSel.value = exploreFilters.deadline_before || '';
        syncQuickChips();
        renderActiveFilterChips();
    }

    function pullSidebarToState() {
        exploreFilters.employment_type = readCheckboxes('filterEmpGroup');
        exploreFilters.work_mode = readCheckboxes('filterModeGroup');
        exploreFilters.domain = readCheckboxes('filterDomainGroup');
        const cityCustom = (document.getElementById('citySearchInput')?.value || '').trim();
        const locs = readCheckboxes('filterLocationGroup');
        if (cityCustom && !locs.some(l => l.toLowerCase() === cityCustom.toLowerCase())) {
            locs.push(cityCustom);
        }
        exploreFilters.location = locs;
        exploreFilters.stipend_bracket = readCheckboxes('filterStipendGroup');
        exploreFilters.experience = readCheckboxes('filterExpGroup');
        exploreFilters.source = readCheckboxes('filterSourceGroup');
        exploreFilters.posted_after = document.getElementById('filterPostedSelect')?.value || 'any';
        exploreFilters.deadline_before = document.getElementById('filterDeadlineSelect')?.value || '';
        exploreFilters.page = 1;
    }

    function renderActiveFilterChips() {
        const container = document.getElementById('activeFilterChips');
        const countBadge = document.getElementById('exploreActiveCountBadge');
        const mobCount = document.getElementById('mobileFilterCount');
        const clearBtn = document.getElementById('clearAllFiltersBtn');
        if (!container) return;

        const chips = [];
        const addArr = (arr, key, label) => {
            (arr || []).forEach(v => chips.push({ key, value: v, text: `${label}: ${v}` }));
        };
        if (exploreFilters.search) chips.push({ key: 'search', value: exploreFilters.search, text: `Search: "${exploreFilters.search}"` });
        addArr(exploreFilters.employment_type, 'employment_type', 'Type');
        addArr(exploreFilters.work_mode, 'work_mode', 'Mode');
        addArr(exploreFilters.domain, 'domain', 'Domain');
        addArr(exploreFilters.location, 'location', 'Location');
        addArr(exploreFilters.stipend_bracket, 'stipend_bracket', 'Stipend');
        addArr(exploreFilters.experience, 'experience', 'Exp');
        addArr(exploreFilters.source, 'source', 'Source');
        if (exploreFilters.posted_after && exploreFilters.posted_after !== 'any') {
            chips.push({ key: 'posted_after', value: exploreFilters.posted_after, text: `Posted: ${exploreFilters.posted_after}` });
        }
        if (exploreFilters.deadline_before) {
            chips.push({ key: 'deadline_before', value: exploreFilters.deadline_before, text: `Deadline: ${exploreFilters.deadline_before}` });
        }

        if (countBadge) {
            countBadge.hidden = chips.length === 0;
            countBadge.textContent = `${chips.length} active`;
        }
        if (mobCount) {
            mobCount.hidden = chips.length === 0;
            mobCount.textContent = String(chips.length);
        }
        if (clearBtn) clearBtn.hidden = chips.length === 0;

        container.innerHTML = chips.map(ch => `
            <button type="button" class="active-chip active-chip-btn" data-key="${escapeHTML(ch.key)}" data-val="${escapeHTML(ch.value)}">
                <span>${escapeHTML(ch.text)}</span>
                <span aria-hidden="true">&times;</span>
            </button>
        `).join('');

        container.querySelectorAll('.active-chip-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                const k = btn.dataset.key;
                const v = btn.dataset.val;
                if (Array.isArray(exploreFilters[k])) {
                    exploreFilters[k] = exploreFilters[k].filter(x => x !== v);
                    if (k === 'location' && document.getElementById('citySearchInput')?.value.trim() === v) {
                        document.getElementById('citySearchInput').value = '';
                    }
                } else if (k === 'posted_after') {
                    exploreFilters.posted_after = 'any';
                } else if (k === 'deadline_before') {
                    exploreFilters.deadline_before = '';
                } else if (k === 'search') {
                    exploreFilters.search = '';
                }
                exploreFilters.page = 1;
                syncExploreControlsFromState();
                loadExploreOpportunities();
            });
        });
    }

    function clearAllExploreFilters() {
        exploreFilters = defaultExploreFilters();
        const cityInput = document.getElementById('citySearchInput');
        if (cityInput) cityInput.value = '';
        syncExploreControlsFromState();
        loadExploreOpportunities();
    }

    async function loadExploreOpportunities() {
        saveExploreFilters(exploreFilters);
        renderActiveFilterChips();
        renderExternalPortalsGrid();

        const errBanner = document.getElementById('exploreErrorBanner');
        if (errBanner) errBanner.hidden = true;
        if (exploreCardsGrid) {
            exploreCardsGrid.innerHTML = '<div class="radar-skeleton"></div><div class="radar-skeleton"></div><div class="radar-skeleton"></div>';
        }

        const params = new URLSearchParams();
        if (exploreFilters.search) params.append('search', exploreFilters.search);
        exploreFilters.employment_type.forEach(v => params.append('employment_type', v));
        exploreFilters.work_mode.forEach(v => params.append('work_mode', v));
        exploreFilters.domain.forEach(v => params.append('domain', v));
        exploreFilters.location.forEach(v => params.append('location', v));
        exploreFilters.stipend_bracket.forEach(v => params.append('stipend_bracket', v));
        exploreFilters.experience.forEach(v => params.append('experience', v));
        exploreFilters.source.forEach(v => params.append('source', v));
        if (exploreFilters.posted_after && exploreFilters.posted_after !== 'any') params.append('posted_after', exploreFilters.posted_after);
        if (exploreFilters.deadline_before) params.append('deadline_before', exploreFilters.deadline_before);
        params.append('sort', exploreFilters.sort || 'latest');
        params.append('page', String(exploreFilters.page || 1));
        params.append('page_size', String(exploreFilters.page_size || 12));

        try {
            const res = await fetch(`/api/opportunities?${params.toString()}`);
            const data = await res.json();
            if (!res.ok || data.status !== 'success') throw new Error(data.message || 'Failed to load opportunities');
            renderExploreResults(data);
        } catch (err) {
            if (errBanner) {
                document.getElementById('exploreErrorMessage').textContent = err.message || 'Failed to load opportunities.';
                errBanner.hidden = false;
            }
            if (exploreCardsGrid) exploreCardsGrid.innerHTML = '';
        }
    }

    function renderExploreResults(data) {
        const list = data.opportunities || [];
        const total = data.total || 0;
        const page = data.page || 1;
        const totalPages = data.total_pages || 1;

        document.getElementById('exploreResultCount').textContent =
            total === 1 ? '1 opportunity found' : `${total} opportunities found`;

        const pagBar = document.getElementById('explorePagination');
        if (pagBar) {
            pagBar.hidden = total <= exploreFilters.page_size;
            document.getElementById('pageIndicator').textContent = `Page ${page} of ${totalPages}`;
            document.getElementById('prevPageBtn').disabled = page <= 1;
            document.getElementById('nextPageBtn').disabled = page >= totalPages;
        }

        exploreCardsGrid.innerHTML = '';
        if (list.length === 0) {
            exploreCardsGrid.innerHTML = `
                <div class="empty-state">
                    <p>No opportunities match these filters.</p>
                    <div style="display: flex; gap: 10px; justify-content: center; flex-wrap: wrap;">
                        <button type="button" class="btn-secondary" id="emptyClearExploreBtn">Clear filters</button>
                        <button type="button" class="btn-primary" id="emptySyncExploreBtn">Sync live sources</button>
                    </div>
                </div>
            `;
            document.getElementById('emptyClearExploreBtn')?.addEventListener('click', clearAllExploreFilters);
            document.getElementById('emptySyncExploreBtn')?.addEventListener('click', triggerFullSync);
            return;
        }

        const modeClass = (mode) => {
            if (mode === 'Remote') return 'badge-mode-remote';
            if (mode === 'Hybrid') return 'badge-mode-hybrid';
            if (mode === 'On-site') return 'badge-mode-onsite';
            return '';
        };

        list.forEach(opp => {
            const card = document.createElement('article');
            card.className = 'opp-card';

            const logoHtml = opp.company_logo && isSafeHttpUrl(opp.company_logo)
                ? `<img src="${escapeHTML(opp.company_logo)}" alt="" class="opp-logo">`
                : `<div class="opp-logo-fallback" aria-hidden="true">${escapeHTML(getCompanyInitials(opp.company_name))}</div>`;

            const sourceIcon = opp.source_logo && isSafeHttpUrl(opp.source_logo)
                ? `<img src="${escapeHTML(opp.source_logo)}" alt="" class="opp-source-logo">`
                : '';

            const geoHtml = opp.geo_eligibility && opp.work_mode === 'Remote'
                ? ` (${escapeHTML(opp.geo_eligibility)})`
                : '';

            const skillsHtml = (opp.required_skills || []).slice(0, 5).map(sk =>
                `<span class="skill-chip">${escapeHTML(sk)}</span>`
            ).join('');

            const applySafe = isSafeHttpUrl(opp.application_url);
            const origSafe = isSafeHttpUrl(opp.original_listing_url);
            const isSaved = savedOpportunityIds.has(Number(opp.id));

            card.innerHTML = `
                <div class="opp-card-top">
                    <div class="opp-identity">
                        ${logoHtml}
                        <div style="min-width: 0;">
                            <div class="opp-title" role="button" tabindex="0" title="${escapeHTML(opp.title)}">${escapeHTML(opp.title)}</div>
                            <div class="opp-company" title="${escapeHTML(opp.company_name)}">${escapeHTML(opp.company_name)}</div>
                        </div>
                    </div>
                    <div class="opp-badges">
                        <span class="badge badge-type">${escapeHTML(opp.employment_type)}</span>
                        <span class="badge ${modeClass(opp.work_mode)}">${escapeHTML(opp.work_mode)}</span>
                        <span class="badge">${escapeHTML(opp.domain)}</span>
                    </div>
                </div>

                <div class="opp-meta-row">
                    <span class="opp-meta-item">${escapeHTML(opp.location)}${geoHtml}</span>
                    <span class="opp-meta-item tabular">${escapeHTML(opp.compensation_text || 'Compensation not disclosed')}</span>
                    <span class="opp-meta-item tabular">${escapeHTML(formatFreshness(opp.posted_at))}</span>
                    ${opp.deadline ? `<span class="opp-meta-item tabular">Deadline: ${escapeHTML(opp.deadline)}</span>` : ''}
                    ${renderVerificationBadge(opp)}
                </div>

                ${skillsHtml ? `<div class="opp-skills-row">${skillsHtml}</div>` : ''}

                <div class="opp-card-footer">
                    <div>
                        ${origSafe ? `<a href="${escapeHTML(opp.original_listing_url)}" target="_blank" rel="noopener noreferrer" class="opp-source-link">${sourceIcon}<span>${escapeHTML(opp.source_name)}</span>${SVG_ICON.external}</a>` : `<span class="opp-source-link">${escapeHTML(opp.source_name)}</span>`}
                    </div>
                    <div class="opp-actions">
                        <button type="button" class="btn-ghost btn-sm opp-detail-btn" data-id="${escapeHTML(opp.id)}">Details</button>
                        <button type="button" class="btn-secondary btn-sm opp-save-btn" data-opp-save-id="${escapeHTML(opp.id)}" ${isSaved ? 'disabled' : ''}>${isSaved ? 'Saved' : 'Save'}</button>
                        ${applySafe ? `<a href="${escapeHTML(opp.application_url)}" target="_blank" rel="noopener noreferrer" class="btn-primary btn-sm">Apply ${SVG_ICON.external}</a>` : ''}
                    </div>
                </div>
            `;

            card.querySelectorAll('img.opp-logo, img.opp-source-logo').forEach(img => {
                img.addEventListener('error', () => { img.style.display = 'none'; });
            });
            card.querySelector('.opp-title')?.addEventListener('click', () => openOpportunityDetail(opp.id));
            card.querySelector('.opp-title')?.addEventListener('keydown', (e) => {
                if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openOpportunityDetail(opp.id); }
            });
            card.querySelector('.opp-detail-btn').addEventListener('click', () => openOpportunityDetail(opp.id));
            card.querySelector('.opp-save-btn').addEventListener('click', async (e) => {
                await saveOpportunityToApplications(opp, e.currentTarget);
            });
            exploreCardsGrid.appendChild(card);
        });
    }

    function syncSavedButtonsForOpp(oppId) {
        const isSaved = savedOpportunityIds.has(Number(oppId));
        document.querySelectorAll(`[data-opp-save-id="${oppId}"]`).forEach(btn => {
            btn.disabled = isSaved;
            btn.textContent = isSaved ? 'Saved' : 'Save';
        });
    }

    async function saveOpportunityToApplications(opp, btnEl) {
        if (!currentUser) {
            openAuthModal('login');
            return;
        }
        if (btnEl) { btnEl.disabled = true; btnEl.textContent = 'Saving...'; }
        try {
            const res = await fetch('/api/applications', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    opportunity_id: opp.id,
                    current_status: 'Saved',
                    status_note: 'Saved from Explore Opportunities'
                })
            });
            const data = await res.json();
            if (res.ok && data.status === 'success') {
                savedOpportunityIds.add(Number(opp.id));
                syncSavedButtonsForOpp(opp.id);
                if (btnEl) { btnEl.disabled = true; btnEl.textContent = 'Saved'; }
            } else {
                if (btnEl) { btnEl.disabled = false; btnEl.textContent = 'Save'; }
            }
        } catch (_) {
            if (btnEl) { btnEl.disabled = false; btnEl.textContent = 'Save'; }
        }
    }

    // Explore Filter Listeners
    exploreSearchInput?.addEventListener('input', debounce((e) => {
        exploreFilters.search = e.target.value.trim();
        exploreFilters.page = 1;
        loadExploreOpportunities();
    }, 250));

    exploreSortSelect?.addEventListener('change', (e) => {
        exploreFilters.sort = e.target.value;
        exploreFilters.page = 1;
        loadExploreOpportunities();
    });

    document.querySelectorAll('#quickEmpChips .chip').forEach(chip => {
        chip.addEventListener('click', () => {
            const val = chip.dataset.emp;
            if (val === 'All') {
                exploreFilters.employment_type = [];
            } else {
                const set = new Set(exploreFilters.employment_type);
                if (set.has(val)) set.delete(val); else set.add(val);
                exploreFilters.employment_type = Array.from(set);
            }
            exploreFilters.page = 1;
            syncExploreControlsFromState();
            loadExploreOpportunities();
        });
    });

    document.querySelectorAll('#quickModeChips .chip').forEach(chip => {
        chip.addEventListener('click', () => {
            const val = chip.dataset.mode;
            if (val === 'All') {
                exploreFilters.work_mode = [];
            } else {
                const set = new Set(exploreFilters.work_mode);
                if (set.has(val)) set.delete(val); else set.add(val);
                exploreFilters.work_mode = Array.from(set);
            }
            exploreFilters.page = 1;
            syncExploreControlsFromState();
            loadExploreOpportunities();
        });
    });

    document.getElementById('applyFiltersBtn')?.addEventListener('click', () => {
        pullSidebarToState();
        syncQuickChips();
        filterSidebar?.classList.remove('drawer-open');
        document.getElementById('mobileFilterToggleBtn')?.setAttribute('aria-expanded', 'false');
        loadExploreOpportunities();
    });

    document.getElementById('sidebarClearBtn')?.addEventListener('click', clearAllExploreFilters);
    document.getElementById('clearAllFiltersBtn')?.addEventListener('click', clearAllExploreFilters);
    document.getElementById('exploreRetryBtn')?.addEventListener('click', loadExploreOpportunities);

    document.getElementById('mobileFilterToggleBtn')?.addEventListener('click', (e) => {
        filterSidebar?.classList.add('drawer-open');
        e.currentTarget.setAttribute('aria-expanded', 'true');
    });
    document.getElementById('closeFilterDrawerBtn')?.addEventListener('click', () => {
        filterSidebar?.classList.remove('drawer-open');
        document.getElementById('mobileFilterToggleBtn')?.setAttribute('aria-expanded', 'false');
    });

    document.getElementById('prevPageBtn')?.addEventListener('click', () => {
        if (exploreFilters.page > 1) {
            exploreFilters.page -= 1;
            loadExploreOpportunities();
        }
    });
    document.getElementById('nextPageBtn')?.addEventListener('click', () => {
        exploreFilters.page += 1;
        loadExploreOpportunities();
    });

    // Recommendations inside Explore
    async function loadRecommendations() {
        const sec = document.getElementById('recommendedSection');
        const grid = document.getElementById('recommendedCardsGrid');
        const disc = document.getElementById('recommendedDisclaimer');
        if (!sec || !grid) return;

        try {
            const res = await fetch('/api/opportunities/recommended');
            const data = await res.json();
            if (!res.ok || data.status !== 'success') return;
            const recs = data.recommendations || [];
            if (recs.length === 0) {
                sec.hidden = true;
                return;
            }
            sec.hidden = false;
            if (disc) disc.textContent = data.disclaimer || '';
            grid.innerHTML = recs.slice(0, 4).map(r => {
                const matched = (r.matching_skills || []).slice(0, 3).map(s => `<span class="skill-chip skill-chip-matched">${escapeHTML(s)}</span>`).join('');
                const missingReq = (r.missing_required_skills || []).slice(0, 2).map(s => `<span class="skill-chip skill-chip-gap">Missing: ${escapeHTML(s)}</span>`).join('');
                return `
                <article class="recommended-card">
                    <div>
                        <div class="recommended-head">
                            <div>
                                <div class="recommended-title rec-open-title" data-id="${escapeHTML(r.id)}">${escapeHTML(r.title)}</div>
                                <div class="recommended-company">${escapeHTML(r.company_name)} · ${escapeHTML(r.employment_type)} · ${escapeHTML(r.work_mode)}</div>
                            </div>
                            <div class="recommended-badges-row">
                                ${renderEligibilityBadge(r)}
                                <span class="match-badge">Est. ${escapeHTML(r.match_score)}%</span>
                            </div>
                        </div>
                        ${(matched || missingReq) ? `<div class="recommended-skills-strip">${matched}${missingReq}</div>` : ''}
                        <ul class="recommended-reasons mt-12">
                            ${(r.match_reasons || []).slice(0, 3).map(reason => `<li>${escapeHTML(reason)}</li>`).join('')}
                        </ul>
                    </div>
                    <div class="recommended-actions">
                        <button type="button" class="btn-ghost btn-sm rec-view-btn" data-id="${escapeHTML(r.id)}">Details</button>
                        <button type="button" class="btn-secondary btn-sm rec-save-btn" data-id="${escapeHTML(r.id)}" data-opp-save-id="${escapeHTML(r.id)}" ${savedOpportunityIds.has(Number(r.id)) ? 'disabled' : ''}>${savedOpportunityIds.has(Number(r.id)) ? 'Saved' : 'Save'}</button>
                    </div>
                </article>`;
            }).join('');

            grid.querySelectorAll('.rec-view-btn, .rec-open-title').forEach(b => b.addEventListener('click', () => openOpportunityDetail(Number(b.dataset.id))));
            grid.querySelectorAll('.rec-save-btn').forEach(b => {
                const match = recs.find(x => String(x.id) === b.dataset.id);
                if (match) b.addEventListener('click', () => saveOpportunityToApplications(match, b));
            });
        } catch (_) {
            sec.hidden = true;
        }
    }

    document.getElementById('editPreferencesShortcutBtn')?.addEventListener('click', () => {
        switchTab(document.getElementById('tab-profile'));
    });

    // Opportunity Detail Modal (Stage 5)
    const oppDetailModal = document.getElementById('oppDetailModal');
    document.getElementById('oppDetailCloseBtn')?.addEventListener('click', () => { oppDetailModal.hidden = true; });
    bindBackdropSafeClose(oppDetailModal, () => { oppDetailModal.hidden = true; });

    async function openOpportunityDetail(oppId) {
        try {
            const res = await fetch(`/api/opportunities/${oppId}`);
            const data = await res.json();
            if (!res.ok || data.status !== 'success') return;
            const opp = data.opportunity;

            document.getElementById('oppDetailTitle').textContent = opp.title;
            document.getElementById('oppDetailCompany').textContent = `${opp.company_name} · ${opp.location}${opp.geo_eligibility ? ' (' + opp.geo_eligibility + ')' : ''}`;

            const alsoSeenHtml = (opp.also_seen_on || []).map(a =>
                isSafeHttpUrl(a.original_listing_url)
                    ? `<a href="${escapeHTML(a.original_listing_url)}" target="_blank" rel="noopener noreferrer" class="opp-source-link">${escapeHTML(a.source_name)}</a>`
                    : ''
            ).join('');

            const skillsBadges = (opp.required_skills || []).length > 0
                ? opp.required_skills.map(s => `<span class="skill-chip">${escapeHTML(s)}</span>`).join('')
                : '<span class="empty-inline">No specific skills parsed.</span>';

            document.getElementById('oppDetailBody').innerHTML = `
                <div class="opp-tags">
                    <span class="badge badge-type">${escapeHTML(opp.employment_type)}</span>
                    <span class="badge">${escapeHTML(opp.work_mode)}</span>
                    <span class="badge">${escapeHTML(opp.domain)}</span>
                    ${renderVerificationBadge(opp)}
                    <span class="skill-chip">Experience: ${escapeHTML(opp.experience_required)}</span>
                    <span class="skill-chip tabular">Compensation: ${escapeHTML(opp.compensation_text || 'Not disclosed')}</span>
                    ${(opp.graduation_years || []).length > 0 ? `<span class="skill-chip tabular">Batch: ${escapeHTML(opp.graduation_years.join(', '))}</span>` : ''}
                </div>

                <div class="opp-detail-meta-grid tabular">
                    <span>Posted: ${escapeHTML(opp.posted_at ? opp.posted_at.slice(0, 10) : 'Posting date unavailable')}</span>
                    <span>First discovered: ${escapeHTML((opp.first_seen_at || '').slice(0, 10))}</span>
                    <span>Last verified: ${escapeHTML(opp.last_verified_at ? opp.last_verified_at.slice(0, 10) : 'Unverified')}</span>
                    <span>Status: ${escapeHTML(opp.verification_status)}</span>
                    ${opp.deadline ? `<span>Deadline: ${escapeHTML(opp.deadline)}</span>` : ''}
                </div>

                <div class="detail-section">
                    <h4>Required skills</h4>
                    <div class="skills-container">${skillsBadges}</div>
                </div>

                ${opp.responsibilities ? `
                <div class="detail-section">
                    <h4>Responsibilities</h4>
                    <div class="opp-detail-description">${escapeHTML(opp.responsibilities)}</div>
                </div>` : ''}

                <div class="detail-section">
                    <h4>Description</h4>
                    <div class="opp-detail-description">${escapeHTML(opp.description || 'No full description provided by upstream feed.')}</div>
                </div>

                <div class="detail-section">
                    <h4>Source attribution &amp; provenance</h4>
                    <div class="provenance-links">
                        ${isSafeHttpUrl(opp.original_listing_url) ? `<a href="${escapeHTML(opp.original_listing_url)}" target="_blank" rel="noopener noreferrer" class="opp-source-link">Original listing (${escapeHTML(opp.source_name)}) ${SVG_ICON.external}</a>` : ''}
                        ${isSafeHttpUrl(opp.company_career_url) ? `<a href="${escapeHTML(opp.company_career_url)}" target="_blank" rel="noopener noreferrer" class="opp-source-link">Official company career page ${SVG_ICON.external}</a>` : ''}
                        ${alsoSeenHtml}
                    </div>
                    <p class="role-hint">Clicking Apply now opens the official application destination in a new tab and does not automatically mark an application as submitted.</p>
                </div>

                <div class="detail-actions-bar">
                    ${isSafeHttpUrl(opp.application_url) ? `<a href="${escapeHTML(opp.application_url)}" target="_blank" rel="noopener noreferrer" class="btn-primary btn-sm">Apply now ${SVG_ICON.external}</a>` : ''}
                    <button type="button" class="btn-secondary btn-sm" id="detailSaveOppBtn" data-opp-save-id="${escapeHTML(opp.id)}" ${savedOpportunityIds.has(Number(opp.id)) ? 'disabled' : ''}>${savedOpportunityIds.has(Number(opp.id)) ? 'Saved' : 'Save opportunity'}</button>
                    <button type="button" class="btn-secondary btn-sm" id="detailTrackAppBtn">Track application</button>
                    <button type="button" class="btn-ghost btn-sm" id="detailShareOppBtn">Copy link</button>
                    <button type="button" class="btn-danger btn-sm" id="detailReportToggleBtn">Report issue</button>
                </div>

                <div id="detailReportBox" class="detail-section" hidden>
                    <h4>Report listing issue</h4>
                    <div class="form-row">
                        <input type="text" id="detailReportReason" class="form-input flex-1" placeholder="e.g. Expired link, wrong work mode, duplicate...">
                        <button type="button" class="btn-danger btn-sm" id="detailReportSubmitBtn">Submit report</button>
                    </div>
                    <div id="detailReportFeedback" class="role-hint"></div>
                </div>
            `;

            document.getElementById('detailSaveOppBtn')?.addEventListener('click', (e) => saveOpportunityToApplications(opp, e.currentTarget));
            document.getElementById('detailTrackAppBtn')?.addEventListener('click', () => {
                if (!currentUser) { oppDetailModal.hidden = true; openAuthModal('login'); return; }
                oppDetailModal.hidden = true;
                openApplicationModal(null, opp);
            });
            document.getElementById('detailShareOppBtn')?.addEventListener('click', async (e) => {
                const btn = e.currentTarget;
                try {
                    await navigator.clipboard.writeText(opp.original_listing_url || window.location.href);
                    btn.textContent = 'Link copied';
                } catch (_) {}
            });
            document.getElementById('detailReportToggleBtn')?.addEventListener('click', () => {
                const box = document.getElementById('detailReportBox');
                box.hidden = !box.hidden;
            });
            document.getElementById('detailReportSubmitBtn')?.addEventListener('click', async () => {
                if (!currentUser) {
                    oppDetailModal.hidden = true;
                    openAuthModal('login');
                    return;
                }
                const reason = document.getElementById('detailReportReason').value.trim();
                const fb = document.getElementById('detailReportFeedback');
                if (!reason) { fb.textContent = 'Please enter a reason.'; return; }
                const rRes = await fetch(`/api/opportunities/${opp.id}/report`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ reason })
                });
                const rData = await rRes.json();
                fb.textContent = rData.message || 'Submitted.';
            });

            oppDetailModal.hidden = false;
        } catch (_) {}
    }

    // Sync Now & Sync Status Modal (Stage 4)
    const syncStatusModal = document.getElementById('syncStatusModal');
    const syncNowBtn = document.getElementById('syncNowBtn');
    const syncInfoBanner = document.getElementById('syncInfoBanner');
    const syncInfoMessage = document.getElementById('syncInfoMessage');

    document.getElementById('dismissSyncInfoBtn')?.addEventListener('click', () => { syncInfoBanner.hidden = true; });
    document.getElementById('syncModalCloseBtn')?.addEventListener('click', () => { syncStatusModal.hidden = true; });
    bindBackdropSafeClose(syncStatusModal, () => { syncStatusModal.hidden = true; });

    async function triggerFullSync() {
        if (syncNowBtn) {
            syncNowBtn.disabled = true;
            syncNowBtn.textContent = 'Syncing...';
        }
        try {
            const res = await fetch('/api/opportunities/sync', { method: 'POST' });
            const data = await res.json();
            if (syncInfoBanner && syncInfoMessage) {
                const sum = data.summary || {};
                syncInfoMessage.textContent = res.ok
                    ? `Sync completed: ${sum.succeeded || 0} succeeded, ${sum.failed || 0} failed, ${sum.not_configured || 0} unconfigured (${sum.total_new || 0} new, ${sum.total_updated || 0} updated).`
                    : (data.message || 'Sync error.');
                syncInfoBanner.hidden = false;
            }
            await Promise.all([loadExploreOpportunities(), loadRecommendations(), loadSourcesDirectory()]);
        } catch (_) {
            if (syncInfoBanner && syncInfoMessage) {
                syncInfoMessage.textContent = 'Network error while syncing sources.';
                syncInfoBanner.hidden = false;
            }
        } finally {
            if (syncNowBtn) {
                syncNowBtn.disabled = false;
                syncNowBtn.innerHTML = `${SVG_ICON.sync}<span>Sync sources</span>`;
            }
        }
    }

    syncNowBtn?.addEventListener('click', triggerFullSync);

    async function openSyncStatusModal() {
        syncStatusModal.hidden = false;
        const body = document.getElementById('syncStatusBody');
        body.innerHTML = '<p class="empty-inline">Loading sync status...</p>';
        try {
            const res = await fetch('/api/opportunities/sync/status');
            const data = await res.json();
            const sources = data.sources || [];
            const logs = data.recent_logs || [];
            body.innerHTML = `
                <p style="font-size: 13px; color: var(--text-2); margin-bottom: 12px;">
                    Active listings in database: <strong class="tabular">${escapeHTML(data.active_opportunities ?? 0)}</strong>
                </p>
                <div class="table-container surface-card">
                    <table class="apps-table">
                        <thead>
                            <tr>
                                <th>Source</th>
                                <th>Mode</th>
                                <th>Status</th>
                                <th>Last success</th>
                                <th>Fetched / New / Updated / Rej</th>
                                <th>Action</th>
                            </tr>
                        </thead>
                        <tbody>
                            ${sources.map(s => `
                                <tr>
                                    <td>
                                        <strong>${escapeHTML(s.name)}</strong>
                                        ${s.last_error ? `<div style="font-size: 11px; color: var(--danger);">${escapeHTML(s.last_error)}</div>` : ''}
                                        ${(s.requires_env_vars || []).length ? `<div style="font-size: 11px; color: var(--text-3);">Env: ${escapeHTML(s.requires_env_vars.join(', '))}</div>` : ''}
                                    </td>
                                    <td>${escapeHTML(s.badge_text || s.integration_mode)}</td>
                                    <td>${escapeHTML(s.last_sync_status)}</td>
                                    <td class="tabular">${escapeHTML(s.last_success_at ? s.last_success_at.slice(0, 16).replace('T', ' ') : '—')}</td>
                                    <td class="tabular">${escapeHTML(s.last_fetched_count)} / ${escapeHTML(s.last_new_count)} / ${escapeHTML(s.last_updated_count)} / ${escapeHTML(s.last_rejected_count)}</td>
                                    <td>
                                        ${s.integration_mode !== 'external_search_only'
                                            ? `<button type="button" class="btn-secondary btn-sm sync-one-btn" data-id="${escapeHTML(s.id)}">Sync</button>`
                                            : (isSafeHttpUrl(s.base_url) ? `<a href="${escapeHTML(s.base_url)}" target="_blank" rel="noopener noreferrer" class="btn-link">Open</a>` : '<span class="empty-inline">—</span>')}
                                    </td>
                                </tr>
                            `).join('')}
                        </tbody>
                    </table>
                </div>
                ${logs.length > 0 ? `
                <div class="detail-section mt-16">
                    <h4>Recent sync history</h4>
                    <div class="compact-list">
                        ${logs.slice(0, 8).map(l => `
                            <div class="compact-list-item">
                                <div>
                                    <div class="compact-list-title">${escapeHTML(l.source_name || l.source_id)} — ${escapeHTML(l.status)}</div>
                                    <div class="compact-list-sub tabular">${escapeHTML(l.error_message || `Fetched ${l.records_fetched}, New ${l.records_new}, Updated ${l.records_updated}, Rejected ${l.records_rejected}`)}</div>
                                </div>
                                <span class="compact-list-sub tabular">${escapeHTML(l.started_at)}</span>
                            </div>
                        `).join('')}
                    </div>
                </div>` : ''}
            `;

            body.querySelectorAll('.sync-one-btn').forEach(btn => {
                btn.addEventListener('click', async () => {
                    btn.disabled = true;
                    btn.textContent = '...';
                    await fetch(`/api/opportunities/sync/${btn.dataset.id}`, { method: 'POST' });
                    await openSyncStatusModal();
                    loadExploreOpportunities();
                });
            });
        } catch (_) {
            body.innerHTML = '<p style="color: var(--danger);">Failed to load sync status.</p>';
        }
    }

    document.getElementById('openSyncModalBtn')?.addEventListener('click', openSyncStatusModal);

    // ==========================================
    // MY APPLICATIONS MODULE (TAB 3)
    // ==========================================

    async function loadApplicationsSection() {
        syncAuthGates();
        if (!currentUser) return;

        const errBanner = document.getElementById('appsErrorBanner');
        if (errBanner) errBanner.hidden = true;

        const params = new URLSearchParams();
        if (appsFilters.status !== 'All') params.append('status', appsFilters.status);
        if (appsFilters.employment_type !== 'All') params.append('employment_type', appsFilters.employment_type);
        if (appsFilters.work_mode !== 'All') params.append('work_mode', appsFilters.work_mode);
        if (appsFilters.search) params.append('search', appsFilters.search);
        params.append('sort', appsFilters.sort);

        try {
            const [listRes, statsRes] = await Promise.all([
                fetch(`/api/applications?${params.toString()}`),
                fetch('/api/applications/analytics?window=all')
            ]);
            const listData = await listRes.json();
            if (!listRes.ok) throw new Error(listData.message || 'Failed to load applications');
            if (statsRes.ok) {
                const { analytics } = await statsRes.json();
                renderApplicationsKpis(analytics);
            }
            renderApplicationsViews(listData.applications || []);
        } catch (err) {
            if (errBanner) {
                document.getElementById('appsErrorMessage').textContent = err.message;
                errBanner.hidden = false;
            }
        }
    }

    function renderApplicationsKpis(an) {
        document.getElementById('appKpiTotal').textContent = an.total;
        document.getElementById('appKpiSaved').textContent = `${an.total_saved} Saved · ${an.preparing} Preparing`;
        document.getElementById('appKpiActive').textContent = an.pending;
        document.getElementById('appKpiApplied').textContent = `${an.by_status['Applied'] || 0} Applied · ${an.assessments} Assessments`;
        document.getElementById('appKpiInterviews').textContent = an.interviews;
        document.getElementById('appKpiOffers').textContent = an.offers;
        document.getElementById('appKpiClosed').textContent = `${an.rejections} Rejected · ${an.withdrawn} Withdrawn`;
    }

    function renderApplicationsViews(apps) {
        const kanbanEl = document.getElementById('appsKanbanView');
        const tableWrap = document.getElementById('appsTableView');
        const tbody = document.getElementById('appsTableBody');
        const isKanban = appsFilters.view === 'kanban';
        if (kanbanEl) kanbanEl.hidden = !isKanban;
        if (tableWrap) tableWrap.hidden = isKanban;

        if (isKanban && kanbanEl) {
            kanbanEl.innerHTML = '';
            APPLICATION_STATUSES.forEach(statusName => {
                const colApps = apps.filter(a => a.current_status === statusName);
                const col = document.createElement('div');
                col.className = 'kanban-column';
                col.dataset.status = statusName;
                col.innerHTML = `
                    <div class="kanban-col-header">
                        <span>${escapeHTML(statusName)}</span>
                        <span class="kanban-col-count">${colApps.length}</span>
                    </div>
                    <div class="kanban-col-cards"></div>
                `;

                col.addEventListener('dragover', (e) => { e.preventDefault(); col.classList.add('drag-over'); });
                col.addEventListener('dragleave', () => col.classList.remove('drag-over'));
                col.addEventListener('drop', async (e) => {
                    e.preventDefault();
                    col.classList.remove('drag-over');
                    const appId = Number(e.dataTransfer.getData('text/plain'));
                    if (appId) await quickUpdateApplicationStatus(appId, statusName);
                });

                const cardsHolder = col.querySelector('.kanban-col-cards');
                colApps.forEach(a => {
                    const card = document.createElement('div');
                    card.className = 'kanban-card';
                    card.draggable = true;
                    card.addEventListener('dragstart', (e) => e.dataTransfer.setData('text/plain', String(a.id)));

                    const statusOpts = APPLICATION_STATUSES.map(st =>
                        `<option value="${escapeHTML(st)}" ${st === a.current_status ? 'selected' : ''}>${escapeHTML(st)}</option>`
                    ).join('');

                    card.innerHTML = `
                        <div class="kanban-card-title">${escapeHTML(a.position)}</div>
                        <div class="kanban-card-company">${escapeHTML(a.company)} · ${escapeHTML(a.original_platform)}</div>
                        <div class="opp-tags">
                            <span class="badge">${escapeHTML(a.employment_type)}</span>
                            <span class="badge">${escapeHTML(a.work_mode)}</span>
                        </div>
                        ${a.deadline ? `<div class="kanban-card-meta tabular" style="color: var(--warning);">Deadline: ${escapeHTML(a.deadline)}</div>` : ''}
                        ${a.follow_up_date ? `<div class="kanban-card-meta tabular" style="color: var(--accent-ink);">Follow-up: ${escapeHTML(a.follow_up_date)}</div>` : ''}
                        <select class="kanban-status-select app-inline-status" aria-label="Change status for ${escapeHTML(a.position)}">${statusOpts}</select>
                        <div class="kanban-card-actions">
                            <button type="button" class="btn-secondary btn-sm app-edit-btn">Details</button>
                            <button type="button" class="icon-btn app-del-btn" aria-label="Delete application">${SVG_ICON.trash}</button>
                        </div>
                    `;
                    card.querySelector('.app-inline-status').addEventListener('change', (e) => quickUpdateApplicationStatus(a.id, e.target.value));
                    card.querySelector('.app-edit-btn').addEventListener('click', () => openApplicationModal(a.id));
                    card.querySelector('.app-del-btn').addEventListener('click', () => openDeleteConfirm(a));
                    cardsHolder.appendChild(card);
                });
                kanbanEl.appendChild(col);
            });
        } else if (tbody) {
            if (apps.length === 0) {
                tbody.innerHTML = '<tr><td colspan="10" style="text-align:center; color: var(--text-muted); padding: 28px;">No applications match your filters.</td></tr>';
                return;
            }
            tbody.innerHTML = apps.map(a => `
                <tr>
                    <td><strong>${escapeHTML(a.company)}</strong></td>
                    <td>${escapeHTML(a.position)}</td>
                    <td>${escapeHTML(a.original_platform)}</td>
                    <td>${escapeHTML(a.employment_type)}</td>
                    <td>${escapeHTML(a.work_mode)}</td>
                    <td><span class="${APP_STATUS_CLASS[a.current_status] || 'status-badge'}">${escapeHTML(a.current_status)}</span></td>
                    <td class="tabular">${escapeHTML(a.applied_date || '—')}</td>
                    <td class="tabular">${escapeHTML(a.deadline || '—')}</td>
                    <td class="tabular">${escapeHTML(a.follow_up_date || '—')}</td>
                    <td>
                        <div style="display: flex; align-items: center; gap: 6px;">
                            <button type="button" class="btn-secondary btn-sm tbl-edit-btn" data-id="${escapeHTML(a.id)}">Edit</button>
                            <button type="button" class="icon-btn tbl-del-btn" data-id="${escapeHTML(a.id)}" aria-label="Delete">${SVG_ICON.trash}</button>
                        </div>
                    </td>
                </tr>
            `).join('');
            tbody.querySelectorAll('.tbl-edit-btn').forEach(b => b.addEventListener('click', () => openApplicationModal(Number(b.dataset.id))));
            tbody.querySelectorAll('.tbl-del-btn').forEach(b => {
                const match = apps.find(x => String(x.id) === b.dataset.id);
                if (match) b.addEventListener('click', () => openDeleteConfirm(match));
            });
        }
    }

    async function quickUpdateApplicationStatus(appId, newStatus) {
        await fetch(`/api/applications/${appId}`, {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ current_status: newStatus })
        });
        await loadApplicationsSection();
    }

    // Application Toolbar Controls
    document.getElementById('viewKanbanBtn')?.addEventListener('click', () => {
        appsFilters.view = 'kanban';
        document.getElementById('viewKanbanBtn').classList.add('active');
        document.getElementById('viewKanbanBtn').setAttribute('aria-pressed', 'true');
        document.getElementById('viewTableBtn').classList.remove('active');
        document.getElementById('viewTableBtn').setAttribute('aria-pressed', 'false');
        loadApplicationsSection();
    });
    document.getElementById('viewTableBtn')?.addEventListener('click', () => {
        appsFilters.view = 'table';
        document.getElementById('viewTableBtn').classList.add('active');
        document.getElementById('viewTableBtn').setAttribute('aria-pressed', 'true');
        document.getElementById('viewKanbanBtn').classList.remove('active');
        document.getElementById('viewKanbanBtn').setAttribute('aria-pressed', 'false');
        loadApplicationsSection();
    });
    document.getElementById('appSearchInput')?.addEventListener('input', debounce((e) => {
        appsFilters.search = e.target.value.trim();
        loadApplicationsSection();
    }, 220));
    document.getElementById('appStatusFilter')?.addEventListener('change', (e) => { appsFilters.status = e.target.value; loadApplicationsSection(); });
    document.getElementById('appEmpFilter')?.addEventListener('change', (e) => { appsFilters.employment_type = e.target.value; loadApplicationsSection(); });
    document.getElementById('appModeFilter')?.addEventListener('change', (e) => { appsFilters.work_mode = e.target.value; loadApplicationsSection(); });
    document.getElementById('appSortSelect')?.addEventListener('change', (e) => { appsFilters.sort = e.target.value; loadApplicationsSection(); });

    document.getElementById('exportAppsCsvBtn')?.addEventListener('click', () => {
        if (!currentUser) { openAuthModal('login'); return; }
        const params = new URLSearchParams();
        if (appsFilters.status !== 'All') params.append('status', appsFilters.status);
        if (appsFilters.employment_type !== 'All') params.append('employment_type', appsFilters.employment_type);
        if (appsFilters.work_mode !== 'All') params.append('work_mode', appsFilters.work_mode);
        if (appsFilters.search) params.append('search', appsFilters.search);
        params.append('sort', appsFilters.sort);
        window.location.href = `/api/applications/export?${params.toString()}`;
    });

    // Add / Edit Application Modal
    const applicationModal = document.getElementById('applicationModal');
    const applicationForm = document.getElementById('applicationForm');
    document.getElementById('openAddAppModalBtn')?.addEventListener('click', () => {
        if (!currentUser) { openAuthModal('login'); return; }
        openApplicationModal(null);
    });
    document.getElementById('appModalCloseBtn')?.addEventListener('click', () => { applicationModal.hidden = true; });
    document.getElementById('appModalCancelBtn')?.addEventListener('click', () => { applicationModal.hidden = true; });
    bindBackdropSafeClose(applicationModal, () => { applicationModal.hidden = true; });

    async function openApplicationModal(appId = null, prefillOpp = null) {
        const errBanner = document.getElementById('appModalServerErr');
        const histSection = document.getElementById('appHistorySection');
        const histList = document.getElementById('appHistoryList');
        errBanner.hidden = true;
        applicationForm.reset();
        document.getElementById('appFormId').value = '';
        applicationForm.dataset.oppId = '';

        if (appId) {
            document.getElementById('appModalTitle').textContent = 'Edit Application';
            document.getElementById('appSubmitBtn').textContent = 'Update Application';
            const res = await fetch(`/api/applications/${appId}`);
            const data = await res.json();
            if (!res.ok) return;
            const a = data.application;
            document.getElementById('appFormId').value = a.id;
            document.getElementById('appPosition').value = a.position || '';
            document.getElementById('appCompany').value = a.company || '';
            document.getElementById('appStatus').value = a.current_status || 'Saved';
            document.getElementById('appPlatform').value = a.original_platform || 'Direct';
            document.getElementById('appEmpType').value = a.employment_type || 'Unknown';
            document.getElementById('appWorkMode').value = a.work_mode || 'Not specified';
            document.getElementById('appLocation').value = a.location || '';
            document.getElementById('appUrl').value = a.application_url || '';
            document.getElementById('appAppliedDate').value = a.applied_date || '';
            document.getElementById('appDeadline').value = a.deadline || '';
            document.getElementById('appAssessmentDate').value = a.assessment_date || '';
            document.getElementById('appInterviewDate').value = a.interview_date || '';
            document.getElementById('appFollowUpDate').value = a.follow_up_date || '';
            document.getElementById('appRecruiterName').value = a.recruiter_name || '';
            document.getElementById('appRecruiterEmail').value = a.recruiter_email || '';
            document.getElementById('appOfferDetails').value = a.offer_details || '';
            document.getElementById('appNotes').value = a.notes || '';

            const hist = a.status_history || [];
            histSection.hidden = hist.length === 0;
            histList.innerHTML = hist.map(h => `
                <div class="app-history-entry">
                    <div><strong>${escapeHTML(h.previous_status || 'New')}</strong> &rarr; <strong>${escapeHTML(h.new_status)}</strong></div>
                    <div class="tabular" style="color: var(--text-3); font-size: 11px;">${escapeHTML(h.changed_at)}${h.note ? ' · ' + escapeHTML(h.note) : ''}</div>
                </div>
            `).join('');
        } else {
            document.getElementById('appModalTitle').textContent = 'Add Application';
            document.getElementById('appSubmitBtn').textContent = 'Save Application';
            histSection.hidden = true;
            if (prefillOpp) {
                applicationForm.dataset.oppId = String(prefillOpp.id);
                document.getElementById('appPosition').value = prefillOpp.title || '';
                document.getElementById('appCompany').value = prefillOpp.company_name || '';
                document.getElementById('appPlatform').value = prefillOpp.source_name || 'Direct';
                document.getElementById('appEmpType').value = prefillOpp.employment_type || 'Unknown';
                document.getElementById('appWorkMode').value = prefillOpp.work_mode || 'Not specified';
                document.getElementById('appLocation').value = prefillOpp.location || '';
                document.getElementById('appUrl').value = prefillOpp.application_url || '';
                document.getElementById('appDeadline').value = prefillOpp.deadline || '';
            }
        }
        applicationModal.hidden = false;
    }

    applicationForm?.addEventListener('submit', async (e) => {
        e.preventDefault();
        const errBanner = document.getElementById('appModalServerErr');
        errBanner.hidden = true;
        const appId = document.getElementById('appFormId').value;
        const payload = {
            position: document.getElementById('appPosition').value.trim(),
            company: document.getElementById('appCompany').value.trim(),
            current_status: document.getElementById('appStatus').value,
            original_platform: document.getElementById('appPlatform').value.trim() || 'Direct',
            employment_type: document.getElementById('appEmpType').value,
            work_mode: document.getElementById('appWorkMode').value,
            location: document.getElementById('appLocation').value.trim(),
            application_url: document.getElementById('appUrl').value.trim() || null,
            status_note: document.getElementById('appStatusNote').value.trim() || null,
            applied_date: document.getElementById('appAppliedDate').value || null,
            deadline: document.getElementById('appDeadline').value || null,
            assessment_date: document.getElementById('appAssessmentDate').value || null,
            interview_date: document.getElementById('appInterviewDate').value || null,
            follow_up_date: document.getElementById('appFollowUpDate').value || null,
            recruiter_name: document.getElementById('appRecruiterName').value.trim() || null,
            recruiter_email: document.getElementById('appRecruiterEmail').value.trim() || null,
            offer_details: document.getElementById('appOfferDetails').value.trim() || null,
            notes: document.getElementById('appNotes').value.trim() || null
        };
        if (!appId && applicationForm.dataset.oppId) {
            payload.opportunity_id = Number(applicationForm.dataset.oppId);
        }

        const btn = document.getElementById('appSubmitBtn');
        btn.disabled = true;
        try {
            const url = appId ? `/api/applications/${appId}` : '/api/applications';
            const method = appId ? 'PATCH' : 'POST';
            const res = await fetch(url, {
                method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (res.ok && data.status === 'success') {
                if (!appId && payload.opportunity_id) {
                    savedOpportunityIds.add(Number(payload.opportunity_id));
                    syncSavedButtonsForOpp(payload.opportunity_id);
                }
                applicationModal.hidden = true;
                await loadApplicationsSection();
            } else {
                errBanner.textContent = data.message || 'Failed to save application.';
                errBanner.hidden = false;
            }
        } catch (_) {
            errBanner.textContent = 'Network error saving application.';
            errBanner.hidden = false;
        } finally {
            btn.disabled = false;
        }
    });

    // Delete Confirmation Modal
    const deleteConfirmModal = document.getElementById('deleteConfirmModal');
    function openDeleteConfirm(app) {
        pendingDeleteApp = app;
        document.getElementById('deleteModalDesc').textContent = `Are you sure you want to delete "${app.position}" at ${app.company}?`;
        deleteConfirmModal.hidden = false;
    }
    document.getElementById('deleteModalCloseBtn')?.addEventListener('click', () => { deleteConfirmModal.hidden = true; });
    document.getElementById('deleteCancelBtn')?.addEventListener('click', () => { deleteConfirmModal.hidden = true; });
    bindBackdropSafeClose(deleteConfirmModal, () => { deleteConfirmModal.hidden = true; });
    document.getElementById('deleteConfirmBtn')?.addEventListener('click', async () => {
        if (!pendingDeleteApp) return;
        const deletedOppId = pendingDeleteApp.opportunity_id;
        const res = await fetch(`/api/applications/${pendingDeleteApp.id}`, { method: 'DELETE' });
        deleteConfirmModal.hidden = true;
        pendingDeleteApp = null;
        if (res.ok) {
            if (deletedOppId) {
                savedOpportunityIds.delete(Number(deletedOppId));
                syncSavedButtonsForOpp(deletedOppId);
            }
            await loadApplicationsSection();
        }
    });

    // ==========================================
    // APPLICATION ANALYTICS MODULE (TAB 4)
    // ==========================================

    document.querySelectorAll('#analyticsWindowChips .chip').forEach(chip => {
        chip.addEventListener('click', () => {
            analyticsWindow = chip.dataset.window;
            document.querySelectorAll('#analyticsWindowChips .chip').forEach(c => {
                const active = c === chip;
                c.classList.toggle('active', active);
                c.setAttribute('aria-pressed', active ? 'true' : 'false');
            });
            loadAnalyticsSection();
        });
    });

    async function loadAnalyticsSection() {
        syncAuthGates();
        if (!currentUser) return;

        try {
            const res = await fetch(`/api/applications/analytics?window=${encodeURIComponent(analyticsWindow)}`);
            const data = await res.json();
            if (!res.ok || data.status !== 'success') return;
            const an = data.analytics;

            document.getElementById('anSavedVal').textContent = an.total_saved + an.preparing;
            document.getElementById('anPrepSub').textContent = `${an.total_saved} saved · ${an.preparing} preparing`;
            document.getElementById('anAppliedVal').textContent = an.total_applied;
            document.getElementById('anPendingSub').textContent = `${an.pending} active pending`;
            document.getElementById('anInterviewsVal').textContent = an.assessments + an.interviews;
            document.getElementById('anAssessSub').textContent = `${an.assessments} OAs · interview rate ${an.interview_rate !== null ? an.interview_rate + '%' : 'N/A'}`;
            document.getElementById('anOffersVal').textContent = an.offers;
            document.getElementById('anClosedSub').textContent = `${an.rejections} rejected · ${an.withdrawn} withdrawn`;

            document.getElementById('analyticsRateNotice').textContent = an.sufficient_data_for_rates
                ? `Offer conversion rate: ${an.offer_rate}% across ${an.total_applied} submitted applications.`
                : 'Conversion percentages are hidden until at least 3 applications have been submitted to avoid misleading rates.';

            renderAnalyticsBarList('analyticsFunnelBars', (an.funnel || []).map(f => [f.stage, f.count]), an.total || 1);
            renderAnalyticsBarList('analyticsByStatus', Object.entries(an.by_status || {}).filter(([, c]) => c > 0), an.total || 1);
            renderAnalyticsBarList('analyticsBySource', Object.entries(an.by_source || {}), an.total || 1, 'By Source');
            renderAnalyticsBarList('analyticsByEmpType', Object.entries(an.by_employment_type || {}), an.total || 1, 'By Employment Type');
            renderAnalyticsTimeline('analyticsTimelineChart', an.applications_over_time || []);

            renderUpcomingList('anUpcomingAssessments', an.upcoming_assessments || [], 'No upcoming assessments.');
            renderUpcomingList('anUpcomingInterviews', an.upcoming_interviews || [], 'No upcoming interviews.');
            renderUpcomingList('anUpcomingFollowUps', an.upcoming_follow_ups || [], 'No upcoming follow-ups.');
        } catch (_) {}
    }

    function renderAnalyticsBarList(containerId, pairs, denom, heading = '') {
        const el = document.getElementById(containerId);
        if (!el) return;
        const maxVal = Math.max(denom, 1);
        const headerHtml = heading ? `<div class="sub-heading">${escapeHTML(heading)}</div>` : '';
        if (!pairs || pairs.length === 0) {
            el.innerHTML = headerHtml + '<div class="empty-inline">No data in this period.</div>';
            return;
        }
        el.innerHTML = headerHtml + pairs.map(([label, count]) => {
            const pct = Math.min(Math.round((count / maxVal) * 100), 100);
            return `
                <div class="analytics-bar-row">
                    <div class="analytics-bar-meta"><span>${escapeHTML(label)}</span><span>${escapeHTML(count)}</span></div>
                    <div class="progress-track"><div class="progress-fill" style="width:${pct}%;"></div></div>
                </div>
            `;
        }).join('');
    }

    function renderAnalyticsTimeline(containerId, pts) {
        const el = document.getElementById(containerId);
        if (!el) return;
        if (!pts || pts.length === 0) {
            el.innerHTML = '<div class="empty-inline">No application activity recorded in this window.</div>';
            return;
        }
        const maxC = Math.max(...pts.map(p => p.count), 1);
        const w = 480, h = 140, padLeft = 28, padRight = 12, padTop = 14, padBottom = 22;
        const plotW = w - padLeft - padRight;
        const plotH = h - padTop - padBottom;
        const slot = plotW / pts.length;
        const barW = Math.min(Math.max(Math.floor(slot) - 6, 8), 28);
        const bars = pts.map((p, idx) => {
            const bh = Math.round((p.count / maxC) * plotH);
            const x = padLeft + idx * slot + (slot - barW) / 2;
            const y = padTop + plotH - bh;
            return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${barW}" height="${bh}" rx="3" fill="var(--accent)"><title>${escapeHTML(p.date)}: ${p.count}</title></rect>`;
        }).join('');
        el.innerHTML = `
            <svg class="timeline-chart-svg" viewBox="0 0 ${w} ${h}" aria-label="Applications over time chart">
                <line x1="${padLeft}" y1="${padTop}" x2="${w - padRight}" y2="${padTop}" stroke="var(--border)" stroke-dasharray="3 3"/>
                <line x1="${padLeft}" y1="${padTop + plotH}" x2="${w - padRight}" y2="${padTop + plotH}" stroke="var(--border-strong)"/>
                <text x="${padLeft - 6}" y="${padTop + 4}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">${maxC}</text>
                <text x="${padLeft - 6}" y="${padTop + plotH + 3}" text-anchor="end" fill="var(--text-3)" font-family="var(--font-mono)" font-size="10">0</text>
                ${bars}
            </svg>
            <div class="tabular" style="display:flex; justify-content:space-between; font-size:11px; color:var(--text-3); margin-top:6px;">
                <span>${escapeHTML(pts[0].date)}</span>
                <span>${escapeHTML(pts[pts.length - 1].date)}</span>
            </div>
        `;
    }

    function renderUpcomingList(containerId, items, emptyText) {
        const el = document.getElementById(containerId);
        if (!el) return;
        if (!items || items.length === 0) {
            el.innerHTML = `<div class="empty-inline">${escapeHTML(emptyText)}</div>`;
            return;
        }
        el.innerHTML = items.map(it => `
            <div class="compact-list-item">
                <div>
                    <div class="compact-list-title">${escapeHTML(it.position)}</div>
                    <div class="compact-list-sub">${escapeHTML(it.company)}</div>
                </div>
                <span class="compact-pill tabular">${escapeHTML(it.date)}</span>
            </div>
        `).join('');
    }

    // ==========================================
    // PROFILE & PREFERENCES MODULE (TAB 5)
    // ==========================================

    function renderProfileSection() {
        syncAuthGates();
        if (!currentUser || !currentProfile) return;
        document.getElementById('profFullName').value = currentUser.full_name || '';
        document.getElementById('profEmail').value = currentUser.email || '';
        document.getElementById('profGradYear').value = currentProfile.graduation_year || '';
        document.getElementById('profExpLevel').value = currentProfile.experience_level || 'Fresher';
        document.getElementById('profExpYears').value = currentProfile.experience_years ?? 0;
        document.getElementById('profRoles').value = (currentProfile.preferred_roles || []).join(', ');
        document.getElementById('profLocations').value = (currentProfile.preferred_locations || []).join(', ');
        document.getElementById('profSkills').value = (currentProfile.resume_skills || []).join(', ');
        syncCheckboxes('profEmpChecks', currentProfile.preferred_employment_types);
        syncCheckboxes('profModeChecks', currentProfile.preferred_work_modes);
        syncCheckboxes('profDomainChecks', currentProfile.preferred_domains);
    }

    document.getElementById('profileForm')?.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!currentUser) return;
        const banner = document.getElementById('profileStatusBanner');
        banner.hidden = true;
        const splitCsv = (val) => val.split(',').map(s => s.trim()).filter(Boolean);
        const payload = {
            full_name: document.getElementById('profFullName').value.trim(),
            graduation_year: document.getElementById('profGradYear').value ? Number(document.getElementById('profGradYear').value) : null,
            experience_level: document.getElementById('profExpLevel').value,
            experience_years: Number(document.getElementById('profExpYears').value || 0),
            preferred_roles: splitCsv(document.getElementById('profRoles').value),
            preferred_locations: splitCsv(document.getElementById('profLocations').value),
            resume_skills: splitCsv(document.getElementById('profSkills').value),
            preferred_employment_types: readCheckboxes('profEmpChecks'),
            preferred_work_modes: readCheckboxes('profModeChecks'),
            preferred_domains: readCheckboxes('profDomainChecks')
        };
        const res = await fetch('/api/profile', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (res.ok && data.status === 'success') {
            currentUser = data.user;
            currentProfile = data.profile;
            updateAuthUI();
            banner.textContent = 'Preferences saved. Recommendations in Explore Opportunities will use these settings.';
            banner.hidden = false;
        } else {
            banner.textContent = data.message || 'Could not update profile.';
            banner.hidden = false;
        }
    });

    // ==========================================
    // CHATBOT DRAWER & MESSAGING
    // ==========================================

    const chatToggle = document.getElementById('chatToggle');
    const chatBox = document.getElementById('chatBox');
    const chatClose = document.getElementById('chatClose');
    const chatSendBtn = document.getElementById('chatSendBtn');
    const chatInput = document.getElementById('chatInput');
    const chatMessages = document.getElementById('chatMessages');
    const chatQuickPrompts = document.getElementById('chatQuickPrompts');

    function setChatOpen(isOpen) {
        chatBox.hidden = !isOpen;
        chatBox.classList.toggle('open', isOpen);
        chatToggle.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
        if (isOpen) setTimeout(() => chatInput.focus(), 50);
    }

    chatToggle?.addEventListener('click', () => setChatOpen(!chatBox.classList.contains('open')));
    chatClose?.addEventListener('click', () => setChatOpen(false));

    async function sendChatMessage(overrideText, opportunityContext = null) {
        const isOverride = overrideText !== undefined;
        const text = (isOverride ? overrideText : chatInput.value).trim();
        if (!text) return;

        appendChatMessage('user', escapeHTML(text));
        if (!isOverride) chatInput.value = '';
        const loadingDiv = appendChatMessage('bot', 'Thinking...');

        try {
            const targetRole = currentAnalysisData
                ? currentAnalysisData.target_role
                : (targetRoleSelect ? targetRoleSelect.value : 'Data Engineer');
            const atsScore = currentAnalysisData ? currentAnalysisData.ats_score : null;
            const missingSkills = currentAnalysisData ? (currentAnalysisData.skill_gap?.missing_core || []) : [];

            const payload = { query: text, target_role: targetRole, ats_score: atsScore, missing_skills: missingSkills };
            if (opportunityContext) payload.opportunity = opportunityContext;

            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (res.ok && data.status === 'success') loadingDiv.innerHTML = formatChatMarkdown(data.reply);
            else loadingDiv.textContent = data.message || 'Sorry, could not fetch response.';
        } catch (_) {
            loadingDiv.textContent = 'Error connecting to chatbot API.';
        } finally {
            chatMessages.scrollTop = chatMessages.scrollHeight;
        }
    }

    function appendChatMessage(sender, safeHtmlContent) {
        const div = document.createElement('div');
        div.className = `msg msg-${sender}`;
        div.innerHTML = safeHtmlContent;
        chatMessages.appendChild(div);
        chatMessages.scrollTop = chatMessages.scrollHeight;
        return div;
    }

    chatSendBtn?.addEventListener('click', () => sendChatMessage());
    chatInput?.addEventListener('keydown', (e) => { if (e.key === 'Enter') sendChatMessage(); });
    chatQuickPrompts?.querySelectorAll('.chat-chip').forEach(btn => {
        btn.addEventListener('click', () => sendChatMessage(btn.dataset.prompt));
    });

    // Global Escape Handler
    document.addEventListener('keydown', (e) => {
        if (e.key !== 'Escape') return;
        if (!authModal.hidden) closeAuthModal();
        else if (!oppDetailModal.hidden) oppDetailModal.hidden = true;
        else if (!syncStatusModal.hidden) syncStatusModal.hidden = true;
        else if (!applicationModal.hidden) applicationModal.hidden = true;
        else if (!deleteConfirmModal.hidden) deleteConfirmModal.hidden = true;
        else if (filterSidebar?.classList.contains('drawer-open')) {
            filterSidebar.classList.remove('drawer-open');
            document.getElementById('mobileFilterToggleBtn')?.setAttribute('aria-expanded', 'false');
        }
        else if (appSidebar?.classList.contains('open')) setSidebarOpen(false);
        else if (chatBox.classList.contains('open')) setChatOpen(false);
    });

    // ==========================================
    // BOOTSTRAP APPLICATION
    // ==========================================

    (async () => {
        await refreshAuthState();
        await loadRoles();
        let savedTabId = null;
        try { savedTabId = sessionStorage.getItem('cc_active_tab'); } catch (_) {}
        const savedTab = savedTabId ? document.getElementById(savedTabId) : null;
        if (savedTab && savedTab.id !== 'tab-dashboard') {
            switchTab(savedTab);
        } else {
            await loadDashboardOverview();
        }
    })();

});
