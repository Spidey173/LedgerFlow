"""
LedgerFlow — Executive Banking Data Platform & Lakehouse Portal
---------------------------------------------------------------
Clean, professional corporate red theme (HSBC / Santander style)
featuring live PostgreSQL-backed Chart.js visualizations, KPI cards,
and data explorer with zero hardcoded counts.
"""


def render_dashboard_html() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>LedgerFlow — Banking Data Engineering Platform</title>
    <link rel="preconnect" href="https://fonts.googleapis.com">
    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
    <link href="https://fonts.googleapis.com/css2?family=Segoe+UI:wght@400;600;700&family=IBM+Plex+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap" rel="stylesheet">
    <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
    <style>
        :root {
            --red-primary: #A61C1C;
            --red-dark: #7A1212;
            --red-hover: #8C1616;
            --red-light: #FDF2F2;
            --red-border: #F8D7DA;
            --bg-page: #F5F6F8;
            --bg-card: #FFFFFF;
            --text-title: #1A1F2C;
            --text-body: #4A5568;
            --text-muted: #718096;
            --border-color: #E2E8F0;
            --border-subtle: #EDF2F7;
            --green: #2B8A3E;
            --gray-tag: #EDF2F7;
        }

        * { margin: 0; padding: 0; box-sizing: border-box; }

        body {
            font-family: 'IBM Plex Sans', 'Segoe UI', -apple-system, sans-serif;
            background-color: var(--bg-page);
            color: var(--text-body);
            line-height: 1.5;
            -webkit-font-smoothing: antialiased;
        }

        .top-navbar {
            background-color: var(--red-primary);
            color: #FFFFFF;
            padding: 12px 0;
            box-shadow: 0 2px 4px rgba(0,0,0,0.08);
            width: 100%;
        }

        .nav-container {
            width: 95%;
            max-width: 1800px;
            margin: 0 auto;
            padding: 0 8px;
            display: flex;
            justify-content: space-between;
            align-items: center;
        }

        .brand-section {
            display: flex;
            align-items: center;
            gap: 14px;
        }

        .brand-logo {
            font-weight: 700;
            font-size: 19px;
            letter-spacing: -0.01em;
            color: #FFFFFF;
            display: flex;
            align-items: center;
            gap: 8px;
        }

        .brand-tag {
            font-size: 11px;
            background-color: rgba(255, 255, 255, 0.2);
            padding: 3px 8px;
            border-radius: 4px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }

        .nav-links {
            display: flex;
            align-items: center;
            gap: 12px;
        }

        .nav-btn {
            background-color: rgba(255, 255, 255, 0.12);
            color: #FFFFFF;
            padding: 7px 14px;
            border-radius: 5px;
            font-size: 13px;
            font-weight: 600;
            text-decoration: none;
            transition: background-color 0.15s ease;
            border: 1px solid rgba(255, 255, 255, 0.2);
        }

        .nav-btn:hover { background-color: rgba(255, 255, 255, 0.25); }

        .nav-btn-white {
            background-color: #FFFFFF;
            color: var(--red-primary);
            border: 1px solid #FFFFFF;
        }

        .nav-btn-white:hover {
            background-color: #FFF5F5;
            color: var(--red-dark);
        }

        .main-container {
            width: 95%;
            max-width: 1800px;
            margin: 20px auto;
            padding: 0 8px 48px;
        }

        .intro-banner {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-left: 5px solid var(--red-primary);
            border-radius: 6px;
            padding: 20px 24px;
            margin-bottom: 22px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.04);
        }

        .intro-text h1 {
            font-size: 22px;
            font-weight: 700;
            color: var(--text-title);
            margin-bottom: 4px;
        }

        .intro-text p { font-size: 14px; color: var(--text-muted); }

        .system-status {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 12px;
            font-weight: 600;
            color: var(--green);
            background-color: #EBFBEE;
            border: 1px solid #D3F9D8;
            padding: 6px 12px;
            border-radius: 4px;
        }

        .status-dot {
            width: 8px;
            height: 8px;
            background-color: var(--green);
            border-radius: 50%;
        }

        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(6, 1fr);
            gap: 14px;
            margin-bottom: 22px;
        }

        @media (max-width: 1380px) { .kpi-grid { grid-template-columns: repeat(3, 1fr); gap: 12px; } }
        @media (max-width: 768px) { .kpi-grid { grid-template-columns: repeat(2, 1fr); gap: 10px; } }
        @media (max-width: 480px) { .kpi-grid { grid-template-columns: 1fr; } }

        .kpi-card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 16px 18px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.03);
            transition: border-color 0.15s ease;
        }

        .kpi-card:hover { border-color: #CBD5E1; }

        .kpi-label {
            font-size: 11px;
            font-weight: 600;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 6px;
        }

        .kpi-number {
            font-size: 24px;
            font-weight: 700;
            color: var(--text-title);
            font-family: 'IBM Plex Mono', monospace;
            letter-spacing: -0.02em;
        }

        .kpi-subtext {
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
        }

        .kpi-highlight { color: var(--red-primary); }

        .charts-row {
            display: grid;
            grid-template-columns: 2.1fr 1fr;
            gap: 18px;
            margin-bottom: 22px;
        }

        @media (max-width: 1100px) { .charts-row { grid-template-columns: 1fr; } }

        .chart-card {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 20px 22px;
            box-shadow: 0 1px 3px rgba(0,0,0,0.03);
        }

        .chart-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            margin-bottom: 16px;
            padding-bottom: 12px;
            border-bottom: 1px solid var(--border-subtle);
        }

        .chart-header h3 { font-size: 15px; font-weight: 700; color: var(--text-title); }
        .chart-header .chart-meta { font-size: 12px; color: var(--text-muted); }

        .chart-container {
            position: relative;
            height: 330px;
            width: 100%;
        }

        .pipeline-flow {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            padding: 20px 24px;
            margin-bottom: 22px;
        }

        .flow-headline {
            font-size: 13px;
            font-weight: 700;
            color: var(--text-title);
            margin-bottom: 14px;
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }

        .flow-grid {
            display: grid;
            grid-template-columns: repeat(5, 1fr);
            gap: 12px;
        }

        @media (max-width: 1100px) { .flow-grid { grid-template-columns: repeat(3, 1fr); } }
        @media (max-width: 640px) { .flow-grid { grid-template-columns: 1fr; } }

        .flow-box {
            background: #FAFAFA;
            border: 1px solid #E2E8F0;
            border-radius: 6px;
            padding: 14px 16px;
            border-top: 3px solid var(--red-primary);
        }

        .flow-num {
            font-size: 11px;
            font-weight: 700;
            color: var(--red-primary);
            text-transform: uppercase;
            letter-spacing: 0.06em;
            margin-bottom: 4px;
        }

        .flow-name { font-size: 14px; font-weight: 600; color: var(--text-title); margin-bottom: 3px; }
        .flow-detail { font-size: 12px; color: var(--text-muted); }

        .table-section {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 6px;
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(0,0,0,0.03);
            margin-bottom: 32px;
        }

        .table-toolbar {
            padding: 16px 20px;
            background: #FFFFFF;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
        }

        .table-title { font-size: 15px; font-weight: 700; color: var(--text-title); }

        .tab-buttons { display: flex; gap: 6px; }

        .tab-btn {
            background: #EDF2F7;
            border: 1px solid #E2E8F0;
            color: var(--text-body);
            padding: 6px 14px;
            border-radius: 4px;
            font-size: 13px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.15s ease;
        }

        .tab-btn.active {
            background: var(--red-primary);
            color: #FFFFFF;
            border-color: var(--red-primary);
        }

        .tab-btn:hover:not(.active) { background: #E2E8F0; }

        .table-wrapper { overflow-x: auto; }

        table { width: 100%; border-collapse: collapse; text-align: left; }

        th {
            background: #F8FAFC;
            color: var(--text-muted);
            font-size: 12px;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            padding: 11px 16px;
            border-bottom: 1px solid var(--border-color);
        }

        td {
            padding: 12px 16px;
            font-size: 13px;
            border-bottom: 1px solid #F1F5F9;
            color: var(--text-title);
            font-family: 'IBM Plex Mono', monospace;
        }

        tr:hover td { background-color: #F8FAFC; }

        .footer {
            text-align: center;
            color: var(--text-muted);
            font-size: 13px;
            padding-top: 24px;
            border-top: 1px solid var(--border-color);
        }
    </style>
</head>
<body>

    <header class="top-navbar">
        <div class="nav-container">
            <div class="brand-section">
                <div class="brand-logo">
                    <span>🏦</span> LedgerFlow
                </div>
                <span class="brand-tag">Banking Data Warehouse</span>
                <span class="synthetic-badge" style="background: rgba(239, 68, 68, 0.2); border: 1px solid rgba(239, 68, 68, 0.4); color: #fca5a5; font-size: 11px; font-weight: 600; padding: 3px 8px; border-radius: 9999px; text-transform: uppercase; letter-spacing: 0.05em; display: inline-flex; align-items: center; gap: 4px;">
                    <span style="display: inline-block; width: 6px; height: 6px; border-radius: 50%; background: #ef4444;"></span> Synthetic Demo Data
                </span>
            </div>
            <div class="nav-links">
                <a href="/audit-report" class="nav-btn">📑 Quality Audit Report</a>
                <a href="/docs" class="nav-btn nav-btn-white">⚡ Swagger API Docs</a>
                <a href="https://github.com/Spidey173/LedgerFlow" target="_blank" class="nav-btn">🐙 GitHub</a>
                <a href="/?format=json" class="nav-btn">💾 JSON</a>
            </div>
        </div>
    </header>

    <main class="main-container">

        <section class="intro-banner">
            <div class="intro-text">
                <h1>Banking Data Pipeline &amp; Analytical Warehouse</h1>
                <p id="introSubtitle">Topological Batch ETL, Dead Letter Queue (DLQ) Auditing, and Live PostgreSQL Warehouse Metrics.</p>
            </div>
            <div class="system-status">
                <span class="status-dot" id="dbStatusDot"></span>
                <span id="dbStatusText">Checking PostgreSQL Warehouse...</span>
            </div>
        </section>

        <div class="synthetic-notice-banner" style="background: linear-gradient(135deg, rgba(239, 68, 68, 0.12) 0%, rgba(185, 28, 28, 0.08) 100%); border: 1px solid rgba(239, 68, 68, 0.35); border-radius: 12px; padding: 14px 20px; margin-bottom: 24px; display: flex; align-items: center; justify-content: space-between; gap: 16px; flex-wrap: wrap;">
            <div style="display: flex; align-items: center; gap: 12px;">
                <span style="font-size: 20px;">🛡️</span>
                <div>
                    <strong style="color: #f87171; font-size: 13.5px; text-transform: uppercase; letter-spacing: 0.04em;">Notice: Synthetic Demo Data Environment</strong>
                    <p style="margin: 2px 0 0 0; color: #4A5568; font-size: 12.5px; line-height: 1.4;">
                        All customer names, accounts, balances, loan portfolios, and transaction records displayed on this dashboard and warehouse are <strong>synthetically generated for demonstration and load-testing purposes</strong>. No real banking customer or financial account data is stored or processed.
                    </p>
                </div>
            </div>
            <span id="datasetBadge" style="font-size: 11px; color: #94a3b8; background: rgba(15, 23, 42, 0.85); padding: 4px 10px; border-radius: 6px; border: 1px solid rgba(255, 255, 255, 0.08); white-space: nowrap;">
                Synthetic Workload • Live DB
            </span>
        </div>

        <section class="kpi-grid">
            <div class="kpi-card">
                <div class="kpi-label">Total Deposits</div>
                <div class="kpi-number kpi-highlight" id="kpiDeposits">—</div>
                <div class="kpi-subtext">Active Account Balances</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Curated Customers</div>
                <div class="kpi-number" id="kpiCustomers">—</div>
                <div class="kpi-subtext">Loaded in Warehouse</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Curated Accounts</div>
                <div class="kpi-number" id="kpiAccounts">—</div>
                <div class="kpi-subtext">Savings, Current, FD, NRI</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Transactions</div>
                <div class="kpi-number" id="kpiTransactions">—</div>
                <div class="kpi-subtext">Topologically Validated</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Active Loans</div>
                <div class="kpi-number" id="kpiLoanPortfolio">—</div>
                <div class="kpi-subtext" id="kpiActiveLoansSub">Active Portfolios</div>
            </div>
            <div class="kpi-card">
                <div class="kpi-label">Pipeline Run Rows</div>
                <div class="kpi-number" id="kpiPipelineRows" style="color: var(--red-primary);">—</div>
                <div class="kpi-subtext" id="kpiPipelineSub">Latest Loaded Batch</div>
            </div>
        </section>

        <section class="charts-row">
            <div class="chart-card">
                <div class="chart-header">
                    <h3>Warehouse Curated Row Counts by Table</h3>
                    <span class="chart-meta">Live PostgreSQL Query</span>
                </div>
                <div class="chart-container">
                    <canvas id="ingestionBarChart"></canvas>
                </div>
            </div>

            <div class="chart-card">
                <div class="chart-header">
                    <h3>Customer Risk Portfolio</h3>
                    <span class="chart-meta">Credit Score Segments (DB)</span>
                </div>
                <div class="chart-container">
                    <canvas id="segmentDoughnutChart"></canvas>
                </div>
            </div>
        </section>

        <section class="pipeline-flow">
            <div class="flow-headline">End-to-End Enterprise Architecture</div>
            <div class="flow-grid">
                <div class="flow-box">
                    <div class="flow-num">Stage 01</div>
                    <div class="flow-name">Secure Payload</div>
                    <div class="flow-detail">AES-256 Protected ZIP</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 02</div>
                    <div class="flow-name">AWS SSM Key</div>
                    <div class="flow-detail">KMS SecureString Decryption</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 03</div>
                    <div class="flow-name">AWS S3 Bronze</div>
                    <div class="flow-detail">Raw Object Storage</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 04</div>
                    <div class="flow-name">Data Quality</div>
                    <div class="flow-detail">Schema, FK, Domain &amp; Decimal DLQ</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 05</div>
                    <div class="flow-name">PostgreSQL</div>
                    <div class="flow-detail">Shadow-Schema Swap &amp; Analytics</div>
                </div>
            </div>
        </section>

        <section class="table-section">
            <div class="table-toolbar">
                <div class="table-title">Live Warehouse Data Explorer</div>
                <div class="tab-buttons">
                    <button class="tab-btn active" onclick="switchTable('customers', this)">Customers</button>
                    <button class="tab-btn" onclick="switchTable('accounts', this)">Accounts</button>
                    <button class="tab-btn" onclick="switchTable('transactions', this)">Transactions</button>
                    <button class="tab-btn" onclick="switchTable('c360', this)">Customer 360</button>
                </div>
            </div>
            <div class="table-wrapper">
                <table id="dataTable">
                    <tbody><tr><td>Loading live warehouse records...</td></tr></tbody>
                </table>
            </div>
        </section>

        <footer class="footer" id="dashboardFooter">
            Checking warehouse status...
        </footer>
    </main>

    <script>
        function formatCurrencyCompact(value) {
            const num = Number(value);
            if (!Number.isFinite(num)) return '—';
            if (Math.abs(num) >= 1e9) return '$' + (num / 1e9).toFixed(2) + 'B';
            if (Math.abs(num) >= 1e6) return '$' + (num / 1e6).toFixed(2) + 'M';
            if (Math.abs(num) >= 1e3) return '$' + (num / 1e3).toFixed(1) + 'K';
            return '$' + num.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
        }

        function formatInt(value) {
            const num = Number(value);
            return Number.isFinite(num) ? num.toLocaleString() : '—';
        }

        const ctxBar = document.getElementById('ingestionBarChart').getContext('2d');
        const barChart = new Chart(ctxBar, {
            type: 'bar',
            data: {
                labels: [],
                datasets: [{
                    label: 'Warehouse Curated Rows',
                    data: [],
                    backgroundColor: '#A61C1C',
                    borderRadius: 4
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'top',
                        labels: { font: { family: 'IBM Plex Sans', size: 12 }, boxWidth: 14 }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                return context.dataset.label + ': ' + Number(context.raw).toLocaleString() + ' rows';
                            }
                        }
                    }
                },
                scales: {
                    x: {
                        grid: { display: false },
                        ticks: { font: { family: 'IBM Plex Sans', size: 11 } }
                    },
                    y: {
                        grid: { color: '#EDF2F7' },
                        ticks: {
                            callback: function(val) {
                                return (val >= 1000000 ? (val / 1000000) + 'M' : (val >= 1000 ? (val / 1000) + 'k' : val));
                            },
                            font: { family: 'IBM Plex Mono', size: 11 }
                        }
                    }
                }
            }
        });

        const ctxPie = document.getElementById('segmentDoughnutChart').getContext('2d');
        const pieChart = new Chart(ctxPie, {
            type: 'doughnut',
            data: {
                labels: [],
                datasets: [{
                    data: [],
                    backgroundColor: ['#A61C1C', '#E2A03F', '#2B8A3E'],
                    borderWidth: 2,
                    borderColor: '#FFFFFF'
                }]
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: {
                        position: 'bottom',
                        labels: { font: { family: 'IBM Plex Sans', size: 11 }, boxWidth: 12, padding: 12 }
                    },
                    tooltip: {
                        callbacks: {
                            label: function(context) {
                                const values = context.dataset.data || [];
                                const total = values.reduce((acc, v) => acc + Number(v || 0), 0);
                                const pct = total > 0 ? ((context.raw / total) * 100).toFixed(1) : '0.0';
                                return context.label + ': ' + Number(context.raw).toLocaleString() + ' (' + pct + '%)';
                            }
                        }
                    }
                },
                cutout: '62%'
            }
        });

        let liveSamples = { customers: [], accounts: [], transactions: [], c360: [] };
        let activeTab = 'customers';

        function escapeHtml(val) {
            return String(val ?? '')
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;');
        }

        function renderExplorerTable(name) {
            const table = document.getElementById('dataTable');
            const rows = liveSamples[name] || [];
            const schemas = {
                customers: {
                    headers: ['Cust ID', 'Name', 'City', 'State', 'Occupation', 'Income', 'Credit Score'],
                    map: r => [r.customer_id, r.name, r.city, r.state, r.occupation, formatCurrencyCompact(r.annual_income), r.credit_score]
                },
                accounts: {
                    headers: ['Account ID', 'Customer ID', 'Branch ID', 'Account Type', 'Balance', 'Open Date', 'Status'],
                    map: r => [r.account_id, r.customer_id, r.branch_id, r.account_type, formatCurrencyCompact(r.balance), r.open_date, r.status]
                },
                transactions: {
                    headers: ['Txn ID', 'Account ID', 'Date', 'Type', 'Amount', 'Channel', 'Merchant Category'],
                    map: r => [r.transaction_id, r.account_id, r.txn_date, r.txn_type, formatCurrencyCompact(r.amount), r.channel, r.merchant_category]
                },
                c360: {
                    headers: ['Customer', 'Accounts', 'Total Balance', 'Loans', 'Cards', 'Lifetime Txns', 'Risk Tier'],
                    map: r => [r.name, r.total_accounts, formatCurrencyCompact(r.total_deposit_balance), r.total_loans, r.total_cards, formatInt(r.lifetime_transactions), r.customer_segment]
                }
            };
            const spec = schemas[name];
            let html = '<thead><tr>' + spec.headers.map(h => `<th>${escapeHtml(h)}</th>`).join('') + '</tr></thead><tbody>';
            if (!rows.length) {
                html += `<tr><td colspan="${spec.headers.length}">No live records available for ${escapeHtml(name)}.</td></tr>`;
            } else {
                rows.forEach(r => {
                    html += '<tr>' + spec.map(r).map(c => `<td>${escapeHtml(c)}</td>`).join('') + '</tr>';
                });
            }
            html += '</tbody>';
            table.innerHTML = html;
        }

        function switchTable(name, btnEl) {
            activeTab = name;
            document.querySelectorAll('.tab-btn').forEach(btn => btn.classList.remove('active'));
            if (btnEl) btnEl.classList.add('active');
            renderExplorerTable(name);
        }

        async function loadDashboardFromDb() {
            const dot = document.getElementById('dbStatusDot');
            const label = document.getElementById('dbStatusText');
            const footer = document.getElementById('dashboardFooter');

            function setUnavailable() {
                dot.style.background = '#ef4444';
                label.textContent = 'Warehouse unavailable';
                footer.textContent = 'Warehouse unavailable';
                document.querySelectorAll('.kpi-number').forEach(el => { el.textContent = '—'; });
                liveSamples = { customers: [], accounts: [], transactions: [], c360: [] };
                renderExplorerTable(activeTab);
            }

            try {
                const resp = await fetch('/dashboard-metrics');
                if (!resp.ok) {
                    setUnavailable();
                    return;
                }
                const data = await resp.json();
                if (!data.available) {
                    setUnavailable();
                    return;
                }

                dot.style.background = '#22c55e';
                label.textContent = 'PostgreSQL Warehouse Active';

                const kpis = data.kpis || {};
                document.getElementById('kpiDeposits').textContent = formatCurrencyCompact(kpis.total_deposits);
                document.getElementById('kpiCustomers').textContent = formatInt(kpis.total_customers);
                document.getElementById('kpiAccounts').textContent = formatInt(kpis.total_accounts);
                document.getElementById('kpiTransactions').textContent = formatInt(kpis.lifetime_transactions);
                document.getElementById('kpiLoanPortfolio').textContent = formatCurrencyCompact(kpis.active_loan_portfolio);
                document.getElementById('kpiActiveLoansSub').textContent = `${formatInt(kpis.total_active_loans)} Active Portfolios`;

                const run = data.pipeline_run;
                const totalWarehouseRows = (data.table_counts || []).reduce((acc, t) => acc + Number(t.rows || 0), 0);
                const runRows = run && run.dataset_size ? run.dataset_size : totalWarehouseRows;
                document.getElementById('kpiPipelineRows').textContent = formatInt(runRows);
                document.getElementById('datasetBadge').textContent = `Synthetic Workload • ${formatInt(runRows)} Warehouse Rows`;

                if (run && run.timestamp) {
                    document.getElementById('kpiPipelineSub').textContent = `Run ${run.git_sha || ''}`.trim();
                    footer.textContent = `Data from pipeline run ${run.timestamp}, ${formatInt(run.dataset_size)} rows`;
                } else {
                    footer.textContent = `PostgreSQL Warehouse Active (${formatInt(totalWarehouseRows)} curated rows)`;
                }

                const tables = data.table_counts || [];
                barChart.data.labels = tables.map(t => t.label);
                barChart.data.datasets[0].data = tables.map(t => t.rows);
                barChart.update();

                const segments = data.customer_segments || [];
                pieChart.data.labels = segments.map(s => s.customer_segment);
                pieChart.data.datasets[0].data = segments.map(s => s.count);
                pieChart.update();

                liveSamples = data.samples || { customers: [], accounts: [], transactions: [], c360: [] };
                renderExplorerTable(activeTab);
            } catch (err) {
                setUnavailable();
            }
        }

        loadDashboardFromDb();
    </script>
</body>
</html>
"""
