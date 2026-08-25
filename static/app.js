/**
 * Loblaw Bio - Interactive Dashboard Application Logic
 */

let currentFreqPage = 1;
const freqLimit = 50;
let charts = {};

document.addEventListener('DOMContentLoaded', () => {
    initNavigation();
    loadOverview();
    loadSchema();
    loadFrequencies();
    loadStatistics('all');
    loadSubsetAnalysis();
    initEventListeners();
});

// -----------------------------------------------------------------------------
// Navigation Tabs
// -----------------------------------------------------------------------------
function initNavigation() {
    const navButtons = document.querySelectorAll('.nav-item');
    const tabContents = document.querySelectorAll('.tab-content');
    const pageTitle = document.getElementById('page-title');

    const titles = {
        overview: 'Trial Analytics Overview',
        part1: 'Part 1: Relational Schema & Ingestion',
        part2: 'Part 2: Cell Population Relative Frequencies',
        part3: 'Part 3: Response Prediction & Statistical Analysis',
        part4: 'Part 4: Baseline Data Subset Breakdown',
        outputs: 'Artifacts & Output Data Hub'
    };

    navButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            const tab = btn.dataset.tab;
            navButtons.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.remove('active'));

            btn.classList.add('active');
            const target = document.getElementById(`tab-${tab}`);
            if (target) target.classList.add('active');
            if (pageTitle && titles[tab]) pageTitle.innerText = titles[tab];
        });
    });
}

// -----------------------------------------------------------------------------
// Event Listeners
// -----------------------------------------------------------------------------
function initEventListeners() {
    // Frequency table search & filter
    const searchInput = document.getElementById('freq-search');
    const popFilter = document.getElementById('freq-pop-filter');
    const btnPrev = document.getElementById('btn-prev');
    const btnNext = document.getElementById('btn-next');

    let debounceTimer;
    searchInput.addEventListener('input', () => {
        clearTimeout(debounceTimer);
        debounceTimer = setTimeout(() => {
            currentFreqPage = 1;
            loadFrequencies();
        }, 300);
    });

    popFilter.addEventListener('change', () => {
        currentFreqPage = 1;
        loadFrequencies();
    });

    btnPrev.addEventListener('click', () => {
        if (currentFreqPage > 1) {
            currentFreqPage--;
            loadFrequencies();
        }
    });

    btnNext.addEventListener('click', () => {
        currentFreqPage++;
        loadFrequencies();
    });

    // Timepoint Toggle Buttons
    const tpButtons = document.querySelectorAll('#tp-btn-group .btn-toggle');
    tpButtons.forEach(btn => {
        btn.addEventListener('click', () => {
            tpButtons.forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            const tp = btn.dataset.tp;
            loadStatistics(tp);
        });
    });
}

// -----------------------------------------------------------------------------
// Tab 0: Overview & KPIs
// -----------------------------------------------------------------------------
async function loadOverview() {
    try {
        const res = await fetch('/api/overview');
        const data = await res.json();

        document.getElementById('kpi-projects').innerText = data.projects_count || '3';
        document.getElementById('kpi-subjects').innerText = (data.subjects_count || 3500).toLocaleString();
        document.getElementById('kpi-samples').innerText = (data.samples_count || 10500).toLocaleString();
        document.getElementById('kpi-counts').innerText = (data.cell_counts_count || 52500).toLocaleString();

        renderOverviewPie();
    } catch (e) {
        console.error('Failed to load overview:', e);
    }
}

function renderOverviewPie() {
    const ctx = document.getElementById('overviewPieChart');
    if (!ctx) return;

    if (charts.overview) charts.overview.destroy();
    charts.overview = new Chart(ctx, {
        type: 'doughnut',
        data: {
            labels: ['Melanoma (Miraclib/Phauximab)', 'Carcinoma (Miraclib/Phauximab)', 'Healthy Volunteers'],
            datasets: [{
                data: [5175, 3903, 1422],
                backgroundColor: ['#3b82f6', '#8b5cf6', '#10b981'],
                borderColor: '#1e293b',
                borderWidth: 2
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: {
                    position: 'bottom',
                    labels: { color: '#94a3b8', boxWidth: 12, font: { size: 11 } }
                }
            }
        }
    });
}

// -----------------------------------------------------------------------------
// Tab 1: Schema Details
// -----------------------------------------------------------------------------
async function loadSchema() {
    try {
        const res = await fetch('/api/schema');
        const schema = await res.json();
        const container = document.getElementById('schema-details-container');
        if (!container) return;

        container.innerHTML = '';
        for (const [tableName, info] of Object.entries(schema)) {
            const card = document.createElement('div');
            card.className = 'schema-card';
            
            const colsList = info.columns.map(c => 
                `<li><code>${c.name}</code> <span style="color:#64748b">(${c.type})</span> ${c.pk ? '<span style="color:#f59e0b;font-size:0.75rem;">PK</span>' : ''}</li>`
            ).join('');

            card.innerHTML = `
                <h4>
                    <span>${tableName}</span>
                    <span style="font-size:0.75rem;color:#94a3b8">${info.count.toLocaleString()} rows</span>
                </h4>
                <ul style="list-style:none;padding:4px 0;font-size:0.8rem;display:flex;flex-direction:column;gap:4px;">
                    ${colsList}
                </ul>
            `;
            container.appendChild(card);
        }
    } catch (e) {
        console.error('Failed to load schema:', e);
    }
}

// -----------------------------------------------------------------------------
// Tab 2: Cell Frequencies
// -----------------------------------------------------------------------------
async function loadFrequencies() {
    const tbody = document.getElementById('frequencies-tbody');
    const searchVal = document.getElementById('freq-search').value;
    const popVal = document.getElementById('freq-pop-filter').value;
    const pageInfo = document.getElementById('page-info');
    const btnPrev = document.getElementById('btn-prev');
    const btnNext = document.getElementById('btn-next');

    tbody.innerHTML = '<tr><td colspan="6" class="loading-cell">Loading frequency records...</td></tr>';

    try {
        const params = new URLSearchParams({
            page: currentFreqPage,
            limit: freqLimit,
            population: popVal,
            search: searchVal
        });

        const res = await fetch(`/api/frequencies?${params}`);
        const result = await res.json();

        tbody.innerHTML = '';
        if (result.data.length === 0) {
            tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;padding:24px;color:#94a3b8">No records match the filter criteria.</td></tr>';
            return;
        }

        const popColors = {
            b_cell: '#3b82f6',
            cd8_t_cell: '#8b5cf6',
            cd4_t_cell: '#10b981',
            nk_cell: '#f59e0b',
            monocyte: '#ec4899'
        };

        const popNames = {
            b_cell: 'B Cell',
            cd8_t_cell: 'CD8+ T Cell',
            cd4_t_cell: 'CD4+ T Cell',
            nk_cell: 'NK Cell',
            monocyte: 'Monocyte'
        };

        result.data.forEach(r => {
            const tr = document.createElement('tr');
            const color = popColors[r.population] || '#3b82f6';
            const popName = popNames[r.population] || r.population;

            tr.innerHTML = `
                <td><code>${r.sample}</code></td>
                <td>${r.total_count.toLocaleString()}</td>
                <td><span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${color};margin-right:6px;"></span>${popName}</td>
                <td>${r.count.toLocaleString()}</td>
                <td><strong>${parseFloat(r.percentage).toFixed(2)}%</strong></td>
                <td style="width:160px;">
                    <div class="pct-bar-container">
                        <div class="pct-bar-fill" style="width:${Math.min(r.percentage * 2, 100)}%;background:${color};"></div>
                    </div>
                </td>
            `;
            tbody.appendChild(tr);
        });

        const startIdx = (result.page - 1) * result.limit + 1;
        const endIdx = Math.min(result.page * result.limit, result.total);
        pageInfo.innerText = `Showing ${startIdx.toLocaleString()} - ${endIdx.toLocaleString()} of ${result.total.toLocaleString()}`;

        btnPrev.disabled = result.page <= 1;
        btnNext.disabled = result.page >= result.total_pages;

    } catch (e) {
        tbody.innerHTML = `<tr><td colspan="6" style="color:#ef4444;text-align:center;padding:20px;">Error loading frequencies: ${e.message}</td></tr>`;
    }
}

// -----------------------------------------------------------------------------
// Tab 3: Statistical Analysis & Boxplots
// -----------------------------------------------------------------------------
async function loadStatistics(timepoint = 'all') {
    const wrapper = document.getElementById('boxplots-wrapper');
    const tableBody = document.getElementById('stats-table-tbody');
    if (!wrapper || !tableBody) return;

    wrapper.innerHTML = '<div style="grid-column: span 5; text-align: center; padding: 20px; color: #94a3b8;">Loading statistical models...</div>';
    tableBody.innerHTML = '<tr><td colspan="7" style="text-align:center;padding:20px;">Calculating statistics...</td></tr>';

    try {
        const res = await fetch(`/api/statistics?timepoint=${timepoint}`);
        const data = await res.json();

        wrapper.innerHTML = '';
        tableBody.innerHTML = '';

        const popLabels = {
            b_cell: 'B Cells',
            cd8_t_cell: 'CD8+ T Cells',
            cd4_t_cell: 'CD4+ T Cells',
            nk_cell: 'NK Cells',
            monocyte: 'Monocytes'
        };

        for (const [pop, stats] of Object.entries(data.populations)) {
            const displayName = popLabels[pop] || pop;
            const card = document.createElement('div');
            card.className = 'box-card';

            const resp = stats.responders;
            const nonResp = stats.non_responders;
            const pVal = stats.p_value_welch;
            const isSig = pVal < 0.05;

            card.innerHTML = `
                <div class="box-card-title">${displayName}</div>
                <div style="font-size:0.75rem;margin-bottom:8px;">
                    ${isSig ? '<span class="badge badge-sig">p < 0.05</span>' : '<span class="badge badge-ns">p = ' + pVal.toFixed(3) + '</span>'}
                </div>
                
                <div style="height:120px;display:flex;align-items:flex-end;justify-content:center;gap:18px;padding-bottom:8px;">
                    <!-- Non-Resp Bar/Box -->
                    <div style="display:flex;flex-direction:column;align-items:center;width:40px;">
                        <span style="font-size:0.75rem;color:#ef4444;font-weight:700;">${nonResp.median}%</span>
                        <div style="height:${Math.min(nonResp.median * 2.8, 90)}px;width:100%;background:rgba(239,68,68,0.3);border:2px solid #ef4444;border-radius:4px;position:relative;">
                            <div style="position:absolute;top:50%;left:0;right:0;height:2px;background:#ef4444;"></div>
                        </div>
                        <span style="font-size:0.7rem;color:#94a3b8;margin-top:4px;">No</span>
                    </div>

                    <!-- Resp Bar/Box -->
                    <div style="display:flex;flex-direction:column;align-items:center;width:40px;">
                        <span style="font-size:0.75rem;color:#10b981;font-weight:700;">${resp.median}%</span>
                        <div style="height:${Math.min(resp.median * 2.8, 90)}px;width:100%;background:rgba(16,185,129,0.3);border:2px solid #10b981;border-radius:4px;position:relative;">
                            <div style="position:absolute;top:50%;left:0;right:0;height:2px;background:#10b981;"></div>
                        </div>
                        <span style="font-size:0.7rem;color:#94a3b8;margin-top:4px;">Yes</span>
                    </div>
                </div>

                <div class="box-stats-row">
                    <div class="box-stat-col">
                        <span style="color:#94a3b8">Non-Resp IQR</span>
                        <strong class="text-non-resp">${(nonResp.q75 - nonResp.q25).toFixed(2)}%</strong>
                    </div>
                    <div class="box-stat-col">
                        <span style="color:#94a3b8">Resp IQR</span>
                        <strong class="text-resp">${(resp.q75 - resp.q25).toFixed(2)}%</strong>
                    </div>
                </div>
            `;
            wrapper.appendChild(card);

            // Table row
            const diff = (resp.mean - nonResp.mean).toFixed(2);
            const diffSign = diff > 0 ? `+${diff}%` : `${diff}%`;
            const row = document.createElement('tr');
            
            let potentialBadge = '<span class="badge badge-ns">Neutral Baseline</span>';
            if (isSig) {
                potentialBadge = diff > 0 
                    ? '<span class="badge badge-sig">Positive Predictor</span>' 
                    : '<span class="badge badge-sig" style="background:rgba(239,68,68,0.2);color:#fca5a5;">Negative Predictor</span>';
            }

            row.innerHTML = `
                <td><strong>${displayName}</strong></td>
                <td><span class="text-resp">${resp.mean}%</span> <small style="color:#64748b">±${resp.std}%</small></td>
                <td><span class="text-non-resp">${nonResp.mean}%</span> <small style="color:#64748b">±${nonResp.std}%</small></td>
                <td><strong>${diffSign}</strong></td>
                <td>${pVal < 0.001 ? pVal.toExponential(3) : pVal.toFixed(4)}</td>
                <td>${pVal < 0.001 ? pVal.toExponential(3) : pVal.toFixed(4)}</td>
                <td>${potentialBadge}</td>
            `;
            tableBody.appendChild(row);
        }

    } catch (e) {
        console.error('Error loading statistics:', e);
    }
}

// -----------------------------------------------------------------------------
// Tab 4: Part 4 Baseline Subset Analysis
// -----------------------------------------------------------------------------
async function loadSubsetAnalysis() {
    try {
        const res = await fetch('/api/subset');
        const data = await res.json();

        // 1. Project Chart
        const projCtx = document.getElementById('projectPieChart');
        if (projCtx) {
            if (charts.proj) charts.proj.destroy();
            charts.proj = new Chart(projCtx, {
                type: 'doughnut',
                data: {
                    labels: Object.keys(data.projects),
                    datasets: [{
                        data: Object.values(data.projects),
                        backgroundColor: ['#3b82f6', '#8b5cf6'],
                        borderColor: '#0f172a',
                        borderWidth: 2
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
            });
        }

        // 2. Response Chart
        const respCtx = document.getElementById('responsePieChart');
        if (respCtx) {
            if (charts.resp) charts.resp.destroy();
            charts.resp = new Chart(respCtx, {
                type: 'doughnut',
                data: {
                    labels: ['Responders (yes)', 'Non-Responders (no)'],
                    datasets: [{
                        data: [data.responses.yes, data.responses.no],
                        backgroundColor: ['#10b981', '#ef4444'],
                        borderColor: '#0f172a',
                        borderWidth: 2
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
            });
        }

        // 3. Sex Chart
        const sexCtx = document.getElementById('sexPieChart');
        if (sexCtx) {
            if (charts.sex) charts.sex.destroy();
            charts.sex = new Chart(sexCtx, {
                type: 'doughnut',
                data: {
                    labels: ['Male (M)', 'Female (F)'],
                    datasets: [{
                        data: [data.sexes.M, data.sexes.F],
                        backgroundColor: ['#0284c7', '#ec4899'],
                        borderColor: '#0f172a',
                        borderWidth: 2
                    }]
                },
                options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { display: false } } }
            });
        }

        // Matrix table
        const matrixTbody = document.getElementById('subset-matrix-tbody');
        if (matrixTbody && data.breakdown_matrix) {
            matrixTbody.innerHTML = '';
            const total = data.total_baseline_samples;
            data.breakdown_matrix.forEach(row => {
                const tr = document.createElement('tr');
                const pct = ((row.count / total) * 100).toFixed(1);
                const respBadge = row.response === 'yes' 
                    ? '<span class="text-success font-weight-bold">Responder (yes)</span>' 
                    : '<span class="text-danger font-weight-bold">Non-Responder (no)</span>';
                const sexBadge = row.sex === 'M' ? 'Male (M)' : 'Female (F)';

                tr.innerHTML = `
                    <td><code>${row.project_id}</code></td>
                    <td>${respBadge}</td>
                    <td>${sexBadge}</td>
                    <td><strong>${row.count}</strong></td>
                    <td>${pct}%</td>
                `;
                matrixTbody.appendChild(tr);
            });
        }

    } catch (e) {
        console.error('Failed to load subset analysis:', e);
    }
}
