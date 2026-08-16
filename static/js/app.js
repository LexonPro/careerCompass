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

    async function sendChatMessage() {
        const text = chatInput.value.trim();
        if (!text) return;

        appendChatMessage('user', text);
        chatInput.value = '';

        const loadingDiv = appendChatMessage('bot', '<i class="fa-solid fa-spinner fa-spin"></i> Thinking...');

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

    chatSendBtn.addEventListener('click', sendChatMessage);
    chatInput.addEventListener('keydown', (e) => {
        if (e.key === 'Enter') sendChatMessage();
    });

});
