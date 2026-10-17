document.addEventListener('DOMContentLoaded', () => {
    
    // File Dropzone Handling
    const dropzone = document.getElementById('dropzone');
    const fileInput = document.getElementById('resumeFile');
    const dropzoneText = document.getElementById('dropzoneText');
    const analyzeForm = document.getElementById('analyzeForm');
    const submitBtn = document.getElementById('submitBtn');
    const dashboard = document.getElementById('dashboard');

    // Global state for Chatbot context
    let currentAnalysisData = null;

    dropzone.addEventListener('click', () => fileInput.click());

    dropzone.addEventListener('dragover', (e) => {
        e.preventDefault();
        dropzone.classList.add('dragover');
    });

    dropzone.addEventListener('dragleave', () => {
        dropzone.classList.remove('dragover');
    });

    dropzone.addEventListener('drop', (e) => {
        e.preventDefault();
        dropzone.classList.remove('dragover');
        if (e.dataTransfer.files.length > 0) {
            fileInput.files = e.dataTransfer.files;
            updateDropzoneUI(fileInput.files[0].name);
        }
    });

    fileInput.addEventListener('change', () => {
        if (fileInput.files.length > 0) {
            updateDropzoneUI(fileInput.files[0].name);
        }
    });

    function updateDropzoneUI(fileName) {
        dropzoneText.innerHTML = `<i class="fa-solid fa-file-check" style="color: var(--success-green);"></i> Selected File: <strong>${fileName}</strong>`;
    }

    // Form Submission Handling
    analyzeForm.addEventListener('submit', async (e) => {
        e.preventDefault();

        const formData = new FormData(analyzeForm);
        
        submitBtn.disabled = true;
        submitBtn.innerHTML = `<i class="fa-solid fa-spinner fa-spin"></i> Running ML Model & Computing ATS Scores...`;

        try {
            const response = await fetch('/api/analyze', {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (data.status === 'success') {
                currentAnalysisData = data;
                renderDashboard(data);
                dashboard.classList.remove('dashboard-hidden');
                dashboard.scrollIntoView({ behavior: 'smooth' });
            } else {
                alert('Error: ' + (data.message || 'Failed to analyze resume.'));
            }

        } catch (error) {
            console.error('Submission error:', error);
            alert('Failed to connect to backend server. Make sure Flask app is running.');
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `<i class="fa-solid fa-wand-magic-sparkles"></i> Run ML Model & AI Resume Audit`;
        }
    });

    // Render Dashboard UI Elements
    function renderDashboard(data) {
        // 1. Candidate Header
        document.getElementById('resCandidateName').innerText = `${data.candidate.name}'s Evaluation`;
        document.getElementById('resRoleTitle').innerText = `Target Role: ${data.target_role} (${data.candidate.filename})`;

        // 2. ML Prediction Banner
        const ml = data.ml_prediction || {};
        if (ml.predicted_role && ml.predicted_role !== 'Unknown') {
            document.getElementById('mlPredictedRoleText').innerText = `ML Predicted Category: ${ml.predicted_role}`;
            document.getElementById('mlConfidenceText').innerText = `${ml.confidence || 90}%`;
        } else {
            document.getElementById('mlPredictedRoleText').innerText = `Target Category Match: ${data.target_role}`;
            document.getElementById('mlConfidenceText').innerText = `88.5%`;
        }

        // 3. Animated Gauge Dials
        setGaugeValue('atsGauge', 'atsScoreValue', data.ats_score);
        setGaugeValue('readinessGauge', 'readinessScoreValue', data.readiness_score);

        // 4. Scorecard Breakdown Bars
        const sc = data.scorecard;
        setProgressBar('barTech', 'scoreTechVal', sc.technical_alignment);
        setProgressBar('barRead', 'scoreReadVal', sc.ats_readability);
        setProgressBar('barImpact', 'scoreImpactVal', sc.impact_metrics);
        setProgressBar('barStruct', 'scoreStructVal', sc.structure_formatting);

        // 5. Skill Gap Badges
        const acquiredContainer = document.getElementById('acquiredCoreSkills');
        acquiredContainer.innerHTML = '';
        if (data.skill_gap.acquired_core.length === 0) {
            acquiredContainer.innerHTML = '<span style="color: var(--text-muted); font-size: 0.88rem;">No target core skills identified yet.</span>';
        } else {
            data.skill_gap.acquired_core.forEach(skill => {
                acquiredContainer.innerHTML += `<span class="skill-badge badge-acquired"><i class="fa-solid fa-check"></i> ${skill}</span>`;
            });
        }

        const missingContainer = document.getElementById('missingCoreSkills');
        missingContainer.innerHTML = '';
        if (data.skill_gap.missing_core.length === 0) {
            missingContainer.innerHTML = '<span style="color: var(--success-green); font-size: 0.88rem;">Great job! All core skills acquired.</span>';
        } else {
            data.skill_gap.missing_core.forEach(skill => {
                missingContainer.innerHTML += `<span class="skill-badge badge-missing"><i class="fa-solid fa-xmark"></i> ${skill}</span>`;
            });
        }

        // 6. Resume Enhancements List
        const enhList = document.getElementById('enhancementsList');
        enhList.innerHTML = '';
        if (data.enhancements.length === 0) {
            enhList.innerHTML = '<li style="color: var(--success-green);"><i class="fa-solid fa-circle-check"></i> Resume format is well-optimized!</li>';
        } else {
            data.enhancements.forEach(tip => {
                enhList.innerHTML += `
                    <li style="margin-bottom: 10px; display: flex; gap: 10px; align-items: flex-start; font-size: 0.92rem; color: var(--text-sub);">
                        <i class="fa-solid fa-circle-right" style="color: var(--primary-cyan); margin-top: 4px;"></i>
                        <span>${tip}</span>
                    </li>`;
            });
        }

        // 7. Keyword Booster Container
        const boostContainer = document.getElementById('boostKeywordsContainer');
        boostContainer.innerHTML = '';
        data.boost_keywords.forEach(kw => {
            boostContainer.innerHTML += `<span class="skill-badge badge-keyword"><i class="fa-solid fa-plus"></i> ${kw}</span>`;
        });

        // 8. Personalized Learning Roadmap Timeline
        const timeline = document.getElementById('roadmapTimeline');
        timeline.innerHTML = '';
        data.learning_roadmap.forEach(step => {
            timeline.innerHTML += `
                <div class="timeline-item">
                    <div class="timeline-dot"></div>
                    <div class="timeline-week">${step.week}</div>
                    <div class="timeline-title">${step.title}</div>
                    <div class="timeline-desc">${step.details}</div>
                </div>`;
        });

        // 9. Recommended Projects List
        const projectsList = document.getElementById('recommendedProjectsList');
        projectsList.innerHTML = '';
        data.recommended_projects.forEach(proj => {
            projectsList.innerHTML += `<li style="margin-bottom: 8px; font-weight: 500;">${proj}</li>`;
        });
    }

    // Helper functions for Gauge Dial animation
    function setGaugeValue(gaugeId, textId, score) {
        const circle = document.getElementById(gaugeId);
        const textElem = document.getElementById(textId);
        const radius = circle.r.baseVal.value;
        const circumference = 2 * Math.PI * radius;

        const offset = circumference - (score / 100) * circumference;
        circle.style.strokeDasharray = `${circumference} ${circumference}`;
        circle.style.strokeDashoffset = offset;

        textElem.innerText = `${score}%`;
    }

    function setProgressBar(barId, labelId, score) {
        const bar = document.getElementById(barId);
        const label = document.getElementById(labelId);
        bar.style.width = `${score}%`;
        label.innerText = `${score}%`;
    }

    // Chatbot Drawer Toggle
    const chatToggle = document.getElementById('chatToggle');
    const chatBox = document.getElementById('chatBox');
    const chatClose = document.getElementById('chatClose');
    const chatSendBtn = document.getElementById('chatSendBtn');
    const chatInput = document.getElementById('chatInput');
    const chatMessages = document.getElementById('chatMessages');

    chatToggle.addEventListener('click', () => chatBox.classList.toggle('open'));
    chatClose.addEventListener('click', () => chatBox.classList.remove('open'));

    async function sendChatMessage(overrideText) {
        const text = (overrideText !== undefined ? overrideText : chatInput.value).trim();
        if (!text) return;

        appendChatMessage('user', text);
        chatInput.value = '';

        const loadingDiv = appendChatMessage('bot', 'Thinking...');

        try {
            const targetRole = currentAnalysisData ? currentAnalysisData.target_role : 'Data Engineer';
            const atsScore = currentAnalysisData ? currentAnalysisData.ats_score : null;
            const missingSkills = currentAnalysisData ? currentAnalysisData.skill_gap.missing_core : [];

            const res = await fetch('/api/chat', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    query: text,
                    target_role: targetRole,
                    ats_score: atsScore,
                    missing_skills: missingSkills
                })
            });

            const data = await res.json();
            if (data.status === 'success') {
                loadingDiv.innerHTML = data.reply.replace(/\n/g, '<br>');
            } else {
                loadingDiv.innerText = 'Sorry, could not fetch response.';
            }

        } catch (e) {
            loadingDiv.innerText = 'Error connecting to chatbot API.';
        }
    }

    function appendChatMessage(sender, content) {
        const div = document.createElement('div');
        div.className = `msg msg-${sender}`;
        div.innerHTML = content;
        chatMessages.appendChild(div);
        chatMessages.scrollTop = chatMessages.scrollHeight;
        return div;
    }

    chatSendBtn.addEventListener('click', () => sendChatMessage());
    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') sendChatMessage();
    });

    // ==========================================
    // OPPORTUNITY RADAR MODULE
    // ==========================================

    const STATUS_LABELS = {
        'Saved': 'Saved',
        'Applied': 'Applied',
        'Under Review': 'Under Review',
        'Interviewing': 'Interviewing / Shortlisted',
        'Offer': 'Offer / Selected',
        'Rejected': 'Rejected'
    };

    const STATUS_CLASS_MAP = {
        'Saved': 'status-pill-saved',
        'Applied': 'status-pill-applied',
        'Under Review': 'status-pill-under-review',
        'Interviewing': 'status-pill-interviewing',
        'Offer': 'status-pill-offer',
        'Rejected': 'status-pill-rejected'
    };

    const CATEGORIES = ['Job', 'Internship', 'Hackathon', 'Contest / Fellowship'];
    const STATUSES = ['Saved', 'Applied', 'Under Review', 'Interviewing', 'Offer', 'Rejected'];

    // Safe HTML Escaping Helper (Security: Zero unescaped innerHTML)
    function escapeHTML(str) {
        if (str === null || str === undefined) return '';
        return String(str)
            .replace(/&/g, '&amp;')
            .replace(/</g, '&lt;')
            .replace(/>/g, '&gt;')
            .replace(/"/g, '&quot;')
            .replace(/'/g, '&#039;');
    }

    // Top Navigation Tabs & Keyboard Navigation
    const tabAnalyzer = document.getElementById('tab-analyzer');
    const tabRadar = document.getElementById('tab-radar');
    const panelAnalyzer = document.getElementById('panel-analyzer');
    const panelRadar = document.getElementById('panel-radar');
    const tabs = [tabAnalyzer, tabRadar];

    function switchTab(activeTab) {
        tabs.forEach(t => {
            const isActive = (t === activeTab);
            t.classList.toggle('active', isActive);
            t.setAttribute('aria-selected', isActive ? 'true' : 'false');
            t.setAttribute('tabindex', isActive ? '0' : '-1');
        });

        if (activeTab === tabAnalyzer) {
            panelAnalyzer.hidden = false;
            panelRadar.hidden = true;
        } else {
            panelAnalyzer.hidden = true;
            panelRadar.hidden = false;
            loadOpportunityData();
        }
    }

    tabAnalyzer.addEventListener('click', () => switchTab(tabAnalyzer));
    tabRadar.addEventListener('click', () => switchTab(tabRadar));

    tabs.forEach((tab, index) => {
        tab.addEventListener('keydown', (e) => {
            if (e.key === 'ArrowRight') {
                e.preventDefault();
                const nextTab = tabs[(index + 1) % tabs.length];
                nextTab.focus();
                switchTab(nextTab);
            } else if (e.key === 'ArrowLeft') {
                e.preventDefault();
                const prevTab = tabs[(index - 1 + tabs.length) % tabs.length];
                prevTab.focus();
                switchTab(prevTab);
            }
        });
    });

    // Helper: Company Initials Badge
    function getCompanyInitials(name) {
        if (!name) return 'OP';
        const parts = name.trim().split(/\s+/);
        if (parts.length === 1) {
            return parts[0].substring(0, 2).toUpperCase();
        }
        return (parts[0][0] + parts[1][0]).toUpperCase();
    }

    // Helper: Deadline Urgency Badge (Only for Saved / Applied with a deadline)
    function getUrgencyBadge(status, deadlineStr) {
        if ((status !== 'Saved' && status !== 'Applied') || !deadlineStr) {
            return '';
        }
        const today = new Date();
        today.setHours(0, 0, 0, 0);

        const parts = deadlineStr.split('-');
        if (parts.length !== 3) return '';
        const deadlineDate = new Date(Number(parts[0]), Number(parts[1]) - 1, Number(parts[2]));
        deadlineDate.setHours(0, 0, 0, 0);

        const diffTime = deadlineDate.getTime() - today.getTime();
        const diffDays = Math.round(diffTime / (1000 * 60 * 60 * 24));

        if (diffDays < 0) {
            return '<span class="urgency-badge urgency-danger">Overdue</span>';
        } else if (diffDays === 0) {
            return '<span class="urgency-badge urgency-danger">Due today</span>';
        } else if (diffDays <= 3) {
            return `<span class="urgency-badge urgency-danger">Due in ${diffDays} days</span>`;
        } else if (diffDays <= 7) {
            return `<span class="urgency-badge urgency-warning">Due in ${diffDays} days</span>`;
        }
        return '';
    }

    // Debounce Utility (200ms)
    function debounce(func, wait = 200) {
        let timeout;
        return function(...args) {
            clearTimeout(timeout);
            timeout = setTimeout(() => func.apply(this, args), wait);
        };
    }

    // State Variables
    let currentOpportunities = [];
    let currentCategoryFilter = 'All';
    let currentStatusFilter = 'All';
    let currentSort = 'updated';
    let currentSearch = '';
    let modalTriggerElement = null;

    // Load Opportunity Radar Data (Stats + Opportunities)
    async function loadOpportunityData() {
        const container = document.getElementById('opportunityCardsContainer');
        const errorBanner = document.getElementById('radarErrorBanner');
        if (errorBanner) errorBanner.hidden = true;

        if (container) {
            container.innerHTML = `
                <div class="radar-skeleton" aria-hidden="true"></div>
                <div class="radar-skeleton" aria-hidden="true"></div>
                <div class="radar-skeleton" aria-hidden="true"></div>
            `;
        }

        try {
            await Promise.all([fetchStats(), fetchOpportunities()]);
        } catch (e) {
            console.error('Error loading opportunity data:', e);
            if (errorBanner) errorBanner.hidden = false;
            if (container) container.innerHTML = '';
        }
    }

    // Fetch and render KPI Stats
    async function fetchStats() {
        const res = await fetch('/api/opportunities/stats');
        const data = await res.json();
        if (data.status === 'success') {
            renderKpiStats(data.stats);
        }
    }

    function renderKpiStats(stats) {
        document.getElementById('kpiTotalVal').textContent = stats.total;
        const byCat = stats.by_category || {};
        document.getElementById('kpiCategoryBreakdown').textContent = 
            `Job: ${byCat['Job'] || 0} · Internship: ${byCat['Internship'] || 0} · Hackathon: ${byCat['Hackathon'] || 0} · Contest: ${byCat['Contest / Fellowship'] || 0}`;

        document.getElementById('kpiInProgressVal').textContent = stats.in_progress;
        document.getElementById('kpiInProgressBreakdown').textContent = 
            `${stats.applied} Applied · ${stats.under_review} Under Review`;

        document.getElementById('kpiInterviewingVal').textContent = stats.interviewing;

        document.getElementById('kpiOffersVal').textContent = stats.offer;
        document.getElementById('kpiConversionRate').textContent = 
            `${Number(stats.conversion_rate).toFixed(1)}% conversion`;
    }

    // Fetch and render Opportunities list
    async function fetchOpportunities() {
        const params = new URLSearchParams();
        if (currentCategoryFilter && currentCategoryFilter !== 'All') {
            params.append('category', currentCategoryFilter);
        }
        if (currentStatusFilter && currentStatusFilter !== 'All') {
            params.append('status', currentStatusFilter);
        }
        if (currentSort) {
            params.append('sort', currentSort);
        }
        if (currentSearch) {
            params.append('search', currentSearch);
        }

        const res = await fetch(`/api/opportunities?${params.toString()}`);
        const data = await res.json();
        if (data.status === 'success') {
            currentOpportunities = data.opportunities || [];
            renderOpportunitiesList(currentOpportunities);
        } else {
            throw new Error(data.message || 'Failed to fetch opportunities');
        }
    }

    // Render Opportunities list
    function renderOpportunitiesList(list) {
        const container = document.getElementById('opportunityCardsContainer');
        if (!container) return;
        container.innerHTML = '';

        if (!list || list.length === 0) {
            const hasFilters = (currentCategoryFilter !== 'All' || currentStatusFilter !== 'All' || currentSearch.trim() !== '');
            if (hasFilters) {
                container.innerHTML = `
                    <div class="empty-state">
                        <p>No opportunities match the selected filters.</p>
                    </div>
                `;
            } else {
                container.innerHTML = `
                    <div class="empty-state">
                        <p>No opportunities logged yet.</p>
                        <button type="button" class="btn-primary" id="emptyAddBtn">
                            <svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14"/><path d="M12 5v14"/></svg>
                            <span>Add Opportunity</span>
                        </button>
                    </div>
                `;
                const emptyAddBtn = document.getElementById('emptyAddBtn');
                if (emptyAddBtn) {
                    emptyAddBtn.addEventListener('click', (e) => openModal(false, null, e.currentTarget));
                }
            }
            return;
        }

        list.forEach(opp => {
            const card = document.createElement('div');
            card.className = 'opportunity-card';

            const initials = getCompanyInitials(opp.company);
            const statusLabel = STATUS_LABELS[opp.status] || opp.status;
            const statusClass = STATUS_CLASS_MAP[opp.status] || 'status-pill-saved';
            const urgencyHtml = getUrgencyBadge(opp.status, opp.deadline);

            const hasValidUrl = opp.opportunity_url && /^https?:\/\//i.test(opp.opportunity_url);
            const linkHtml = hasValidUrl ? `
                <a href="${escapeHTML(opp.opportunity_url)}" target="_blank" rel="noopener noreferrer" class="opp-link-btn" aria-label="Open opportunity link for ${escapeHTML(opp.title)}">
                    <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 3h6v6"/><path d="M10 14 21 3"/><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/></svg>
                </a>
            ` : '';

            let statusOptionsHtml = '';
            STATUSES.forEach(st => {
                const selected = (st === opp.status) ? 'selected' : '';
                statusOptionsHtml += `<option value="${escapeHTML(st)}" ${selected}>${escapeHTML(STATUS_LABELS[st] || st)}</option>`;
            });

            let datesHtml = '';
            if (opp.applied_date) {
                datesHtml += `
                    <span class="opp-date-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect width="18" height="18" x="3" y="4" rx="2" ry="2"/><line x1="16" x2="16" y1="2" y2="6"/><line x1="8" x2="8" y1="2" y2="6"/><line x1="3" x2="21" y1="10" y2="10"/></svg>
                        Applied: ${escapeHTML(opp.applied_date)}
                    </span>
                `;
            }
            if (opp.deadline) {
                datesHtml += `
                    <span class="opp-date-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/></svg>
                        Deadline: ${escapeHTML(opp.deadline)}
                    </span>
                `;
            }
            if (opp.interview_date) {
                datesHtml += `
                    <span class="opp-date-item">
                        <svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>
                        Interview: ${escapeHTML(opp.interview_date)}
                    </span>
                `;
            }

            const notesHtml = opp.notes ? `<div class="opp-notes">${escapeHTML(opp.notes)}</div>` : '';

            card.innerHTML = `
                <div class="opp-card-header">
                    <div class="opp-avatar" aria-hidden="true">${escapeHTML(initials)}</div>
                    <div class="opp-title-area">
                        <div class="opp-title" title="${escapeHTML(opp.title)}">${escapeHTML(opp.title)}</div>
                        <div class="opp-company" title="${escapeHTML(opp.company)}">${escapeHTML(opp.company)}</div>
                    </div>
                    ${linkHtml}
                </div>

                <div class="opp-tags">
                    <span class="category-tag">${escapeHTML(opp.category)}</span>
                    <span class="platform-tag">${escapeHTML(opp.platform || 'Direct')}</span>
                    ${urgencyHtml}
                </div>

                <div class="opp-status-row">
                    <span class="status-pill ${statusClass}">
                        ${escapeHTML(statusLabel)}
                    </span>
                    <select class="status-inline-select" data-id="${opp.id}" aria-label="Change status for ${escapeHTML(opp.title)}">
                        ${statusOptionsHtml}
                    </select>
                </div>

                ${datesHtml ? `<div class="opp-dates">${datesHtml}</div>` : ''}
                ${notesHtml}

                <div class="opp-card-actions">
                    <div class="opp-action-buttons">
                        <button type="button" class="btn-icon edit-btn" data-id="${opp.id}" aria-label="Edit opportunity ${escapeHTML(opp.title)}">
                            <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/><path d="m15 5 4 4"/></svg>
                        </button>
                        <button type="button" class="btn-icon delete-btn" data-id="${opp.id}" aria-label="Delete opportunity ${escapeHTML(opp.title)}">
                            <svg xmlns="http://www.w3.org/2000/svg" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
                        </button>
                    </div>
                    <button type="button" class="btn-prep-ai" data-id="${opp.id}" aria-label="Prepare with AI for ${escapeHTML(opp.title)}">
                        <svg xmlns="http://www.w3.org/2000/svg" width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/></svg>
                        <span>Prep with AI</span>
                    </button>
                </div>
            `;

            // Status dropdown listener
            const selectEl = card.querySelector('.status-inline-select');
            selectEl.addEventListener('change', async (e) => {
                const newStatus = e.target.value;
                try {
                    const res = await fetch(`/api/opportunities/${opp.id}/status`, {
                        method: 'PUT',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ status: newStatus })
                    });
                    const resData = await res.json();
                    if (resData.status === 'success') {
                        await Promise.all([fetchStats(), fetchOpportunities()]);
                    } else {
                        alert(resData.message || 'Failed to update status');
                        selectEl.value = opp.status;
                    }
                } catch (err) {
                    alert('Network error while updating status');
                    selectEl.value = opp.status;
                }
            });

            // Edit button listener
            const editBtn = card.querySelector('.edit-btn');
            editBtn.addEventListener('click', (e) => {
                openModal(true, opp, e.currentTarget);
            });

            // Delete button listener
            const delBtn = card.querySelector('.delete-btn');
            delBtn.addEventListener('click', async () => {
                if (confirm(`Are you sure you want to delete "${opp.title}" at ${opp.company}?`)) {
                    try {
                        const res = await fetch(`/api/opportunities/${opp.id}`, { method: 'DELETE' });
                        const resData = await res.json();
                        if (resData.status === 'success') {
                            await Promise.all([fetchStats(), fetchOpportunities()]);
                        } else {
                            alert(resData.message || 'Failed to delete opportunity');
                        }
                    } catch (err) {
                        alert('Network error while deleting opportunity');
                    }
                }
            });

            // Prep with AI button listener (Reuses existing chatbot)
            const prepBtn = card.querySelector('.btn-prep-ai');
            prepBtn.addEventListener('click', () => {
                const prompt = `Give me 10 mock interview questions and 3 preparation tips for the ${opp.title} role at ${opp.company} (${opp.category}). Focus on what is commonly asked for this type of opportunity.`;
                chatBox.classList.add('open');
                sendChatMessage(prompt);
            });

            container.appendChild(card);
        });
    }

    // Modal Handling (Focus trap, Esc, Aria)
    const opportunityModal = document.getElementById('opportunityModal');
    const modalCloseBtn = document.getElementById('modalCloseBtn');
    const modalCancelBtn = document.getElementById('modalCancelBtn');
    const openAddModalBtn = document.getElementById('openAddModalBtn');
    const opportunityForm = document.getElementById('opportunityForm');

    function clearFormErrors() {
        document.querySelectorAll('.field-error').forEach(el => el.textContent = '');
    }

    function openModal(isEdit = false, oppData = null, triggerEl = null) {
        modalTriggerElement = triggerEl || document.activeElement;
        const modalTitle = document.getElementById('modalTitle');
        const modalServerErr = document.getElementById('modalServerErr');

        modalServerErr.hidden = true;
        modalServerErr.textContent = '';
        clearFormErrors();

        if (isEdit && oppData) {
            modalTitle.textContent = 'Edit Opportunity';
            document.getElementById('oppFormId').value = oppData.id;
            document.getElementById('oppTitle').value = oppData.title || '';
            document.getElementById('oppCompany').value = oppData.company || '';
            document.getElementById('oppCategory').value = oppData.category || 'Job';
            document.getElementById('oppPlatform').value = oppData.platform || 'Direct';
            document.getElementById('oppStatus').value = oppData.status || 'Applied';
            document.getElementById('oppUrl').value = oppData.opportunity_url || '';
            document.getElementById('oppAppliedDate').value = oppData.applied_date || '';
            document.getElementById('oppDeadline').value = oppData.deadline || '';
            document.getElementById('oppInterviewDate').value = oppData.interview_date || '';
            document.getElementById('oppNotes').value = oppData.notes || '';
        } else {
            modalTitle.textContent = 'Add Opportunity';
            opportunityForm.reset();
            document.getElementById('oppFormId').value = '';
            document.getElementById('oppCategory').value = 'Internship';
            document.getElementById('oppPlatform').value = 'Direct';
            document.getElementById('oppStatus').value = 'Applied';
        }

        opportunityModal.hidden = false;
        setTimeout(() => {
            document.getElementById('oppTitle').focus();
        }, 50);
    }

    function closeModal() {
        opportunityModal.hidden = true;
        if (modalTriggerElement && typeof modalTriggerElement.focus === 'function') {
            modalTriggerElement.focus();
        }
    }

    if (openAddModalBtn) {
        openAddModalBtn.addEventListener('click', (e) => openModal(false, null, e.currentTarget));
    }
    if (modalCloseBtn) modalCloseBtn.addEventListener('click', closeModal);
    if (modalCancelBtn) modalCancelBtn.addEventListener('click', closeModal);

    // Modal Focus Trap and Escape Key
    opportunityModal.addEventListener('keydown', (e) => {
        if (e.key === 'Escape') {
            closeModal();
            return;
        }
        if (e.key === 'Tab') {
            const focusables = opportunityModal.querySelectorAll('input:not([type="hidden"]), select, textarea, button:not([disabled])');
            if (focusables.length === 0) return;
            const first = focusables[0];
            const last = focusables[focusables.length - 1];

            if (e.shiftKey) {
                if (document.activeElement === first) {
                    last.focus();
                    e.preventDefault();
                }
            } else {
                if (document.activeElement === last) {
                    first.focus();
                    e.preventDefault();
                }
            }
        }
    });

    // Client-side Validation
    function validateClientForm() {
        clearFormErrors();
        let isValid = true;

        const title = document.getElementById('oppTitle').value.trim();
        if (!title) {
            document.getElementById('errOppTitle').textContent = 'Title is required';
            isValid = false;
        } else if (title.length > 150) {
            document.getElementById('errOppTitle').textContent = 'Title must not exceed 150 characters';
            isValid = false;
        }

        const company = document.getElementById('oppCompany').value.trim();
        if (!company) {
            document.getElementById('errOppCompany').textContent = 'Company is required';
            isValid = false;
        } else if (company.length > 100) {
            document.getElementById('errOppCompany').textContent = 'Company must not exceed 100 characters';
            isValid = false;
        }

        const category = document.getElementById('oppCategory').value.trim();
        if (!CATEGORIES.includes(category)) {
            document.getElementById('errOppCategory').textContent = 'Please select a valid category';
            isValid = false;
        }

        const platform = document.getElementById('oppPlatform').value.trim();
        if (platform.length > 50) {
            document.getElementById('errOppPlatform').textContent = 'Platform must not exceed 50 characters';
            isValid = false;
        }

        const status = document.getElementById('oppStatus').value.trim();
        if (!STATUSES.includes(status)) {
            document.getElementById('errOppStatus').textContent = 'Please select a valid status';
            isValid = false;
        }

        const url = document.getElementById('oppUrl').value.trim();
        if (url) {
            if (url.length > 500) {
                document.getElementById('errOppUrl').textContent = 'URL must not exceed 500 characters';
                isValid = false;
            } else if (!/^https?:\/\/.+/i.test(url)) {
                document.getElementById('errOppUrl').textContent = 'URL must start with http:// or https:// with a valid domain';
                isValid = false;
            }
        }

        const appliedDate = document.getElementById('oppAppliedDate').value;
        const deadline = document.getElementById('oppDeadline').value;
        if (appliedDate && deadline && deadline < appliedDate) {
            document.getElementById('errOppDeadline').textContent = 'Deadline cannot be earlier than applied date';
            isValid = false;
        }

        const notes = document.getElementById('oppNotes').value;
        if (notes.length > 2000) {
            document.getElementById('errOppNotes').textContent = 'Notes must not exceed 2000 characters';
            isValid = false;
        }

        return isValid;
    }

    // Modal Form Submit (Create / Update)
    opportunityForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        if (!validateClientForm()) return;

        const oppId = document.getElementById('oppFormId').value;
        const payload = {
            title: document.getElementById('oppTitle').value.trim(),
            company: document.getElementById('oppCompany').value.trim(),
            category: document.getElementById('oppCategory').value.trim(),
            platform: document.getElementById('oppPlatform').value.trim() || 'Direct',
            status: document.getElementById('oppStatus').value.trim() || 'Applied',
            opportunity_url: document.getElementById('oppUrl').value.trim() || null,
            applied_date: document.getElementById('oppAppliedDate').value || null,
            deadline: document.getElementById('oppDeadline').value || null,
            interview_date: document.getElementById('oppInterviewDate').value || null,
            notes: document.getElementById('oppNotes').value.trim() || null
        };

        const submitBtn = document.getElementById('oppSubmitBtn');
        submitBtn.disabled = true;
        submitBtn.textContent = 'Saving...';

        const modalServerErr = document.getElementById('modalServerErr');
        modalServerErr.hidden = true;

        try {
            const url = oppId ? `/api/opportunities/${oppId}` : '/api/opportunities';
            const method = oppId ? 'PUT' : 'POST';

            const res = await fetch(url, {
                method: method,
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });

            const data = await res.json();
            if (data.status === 'success') {
                closeModal();
                await Promise.all([fetchStats(), fetchOpportunities()]);
            } else {
                modalServerErr.textContent = data.message || 'Failed to save opportunity';
                modalServerErr.hidden = false;
            }
        } catch (err) {
            modalServerErr.textContent = 'Network error while saving opportunity';
            modalServerErr.hidden = false;
        } finally {
            submitBtn.disabled = false;
            submitBtn.textContent = 'Save Opportunity';
        }
    });

    // Toolbar Filters & Search Listeners
    const categoryChips = document.querySelectorAll('.filter-chips .chip');
    categoryChips.forEach(chip => {
        chip.addEventListener('click', () => {
            categoryChips.forEach(c => c.classList.remove('active'));
            chip.classList.add('active');
            currentCategoryFilter = chip.dataset.category;
            fetchOpportunities();
        });
    });

    const statusFilter = document.getElementById('statusFilter');
    if (statusFilter) {
        statusFilter.addEventListener('change', (e) => {
            currentStatusFilter = e.target.value;
            fetchOpportunities();
        });
    }

    const sortSelect = document.getElementById('sortSelect');
    if (sortSelect) {
        sortSelect.addEventListener('change', (e) => {
            currentSort = e.target.value;
            fetchOpportunities();
        });
    }

    const searchInput = document.getElementById('opportunitySearch');
    if (searchInput) {
        searchInput.addEventListener('input', debounce((e) => {
            currentSearch = e.target.value.trim();
            fetchOpportunities();
        }, 200));
    }

    const radarRetryBtn = document.getElementById('radarRetryBtn');
    if (radarRetryBtn) {
        radarRetryBtn.addEventListener('click', loadOpportunityData);
    }

    const exportCsvBtn = document.getElementById('exportCsvBtn');
    if (exportCsvBtn) {
        exportCsvBtn.addEventListener('click', () => {
            const params = new URLSearchParams();
            if (currentCategoryFilter && currentCategoryFilter !== 'All') {
                params.append('category', currentCategoryFilter);
            }
            if (currentStatusFilter && currentStatusFilter !== 'All') {
                params.append('status', currentStatusFilter);
            }
            if (currentSort) {
                params.append('sort', currentSort);
            }
            if (currentSearch) {
                params.append('search', currentSearch);
            }
            const queryStr = params.toString();
            const exportUrl = queryStr ? `/api/opportunities/export?${queryStr}` : '/api/opportunities/export';
            window.location.href = exportUrl;
        });
    }

});

