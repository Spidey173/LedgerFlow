"""
LedgerFlow — Executive Banking Data Platform & Lakehouse Portal
---------------------------------------------------------------
Clean, professional corporate red theme (HSBC / Santander style)
featuring live PostgreSQL-backed Chart.js visualizations, KPI cards,
and data explorer with zero hardcoded counts.
"""


def map_dashboard_metrics(payload: dict) -> dict:
    """Validate and map the aggregate-only /dashboard-metrics payload for the dashboard UI."""
    aggs = payload["aggregates"]
    return {
        "active_schema": payload["active_schema"],
        "kpis": payload["kpis"],
        "table_counts": payload["table_counts"],
        "customer_segments": payload["customer_segments"],
        "channel_breakdown": payload["channel_breakdown"],
        "pipeline_run": payload["pipeline_run"],
        "pipeline_runs": payload["pipeline_runs"],
        "tabs": {
            "accounts_by_type": aggs["accounts_by_type"],
            "loans_by_type": aggs["loans_by_type"],
            "channels": payload["channel_breakdown"],
            "segments": payload["customer_segments"],
            "fraud_by_category": aggs["fraud_by_category"],
            "branches_by_state": aggs["branches_by_state"],
        },
    }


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

        html, body {
            overflow-x: hidden;
            width: 100%;
        }

        body {
            font-family: 'IBM Plex Sans', 'Segoe UI', -apple-system, sans-serif;
            background-color: var(--bg-page);
            color: var(--text-body);
            line-height: 1.5;
            -webkit-font-smoothing: antialiased;
        }

        .top-navbar {
            background: linear-gradient(90deg, #8E1616 0%, #A61C1C 60%, #991B1B 100%);
            color: #FFFFFF;
            padding: 13px 0;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.12);
            width: 100%;
        }

        .nav-container {
            width: 100%;
            max-width: 1440px;
            margin: 0 auto;
            padding: 0 28px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
        }

        .brand-section {
            display: flex;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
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
            gap: 10px;
            flex-wrap: wrap;
        }

        .nav-btn {
            background-color: rgba(255, 255, 255, 0.12);
            color: #FFFFFF;
            padding: 7px 14px;
            border-radius: 6px;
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
            width: 100%;
            max-width: 1440px;
            margin: 24px auto;
            padding: 0 28px 48px;
        }

        @media (max-width: 640px) {
            .nav-container, .main-container { padding-left: 16px; padding-right: 16px; }
        }

        .intro-banner {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-left: 4px solid var(--red-primary);
            border-radius: 10px;
            padding: 20px 24px;
            margin-bottom: 20px;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 16px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        .intro-text h1 {
            font-size: 21px;
            font-weight: 700;
            color: var(--text-title);
            margin-bottom: 4px;
            letter-spacing: -0.015em;
        }

        .intro-text p { font-size: 13.5px; color: var(--text-muted); }

        .status-cluster { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }

        .system-status {
            display: inline-flex;
            align-items: center;
            gap: 8px;
            font-size: 12.5px;
            font-weight: 600;
            color: var(--green);
            background-color: #F0FDF4;
            border: 1px solid #BBF7D0;
            padding: 6px 12px;
            border-radius: 9999px;
        }

        .system-status.offline { color: var(--red-primary); background-color: #FEF2F2; border-color: #FECACA; }

        .status-dot {
            width: 8px;
            height: 8px;
            background-color: #22C55E;
            border-radius: 50%;
            box-shadow: 0 0 0 3px rgba(34, 197, 94, 0.2);
        }

        .system-status.offline .status-dot { background-color: #EF4444; box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.2); }

        .refresh-btn {
            background: #F8FAFC;
            border: 1px solid var(--border-color);
            color: var(--text-body);
            padding: 6px 12px;
            border-radius: 6px;
            font-size: 12.5px;
            font-weight: 600;
            cursor: pointer;
            font-family: inherit;
        }

        .refresh-btn:hover { background: #F1F5F9; border-color: #CBD5E1; color: var(--text-title); }

        .kpi-grid {
            display: grid;
            grid-template-columns: repeat(6, minmax(0, 1fr));
            gap: 16px;
            margin-bottom: 20px;
        }

        @media (max-width: 1280px) { .kpi-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
        @media (max-width: 768px) { .kpi-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; } }
        @media (max-width: 480px) { .kpi-grid { grid-template-columns: minmax(0, 1fr); } }

        .kpi-card {
            min-width: 0;
            overflow: hidden;
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 16px 18px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }

        .kpi-card:hover { border-color: #CBD5E1; box-shadow: 0 4px 10px rgba(15, 23, 42, 0.06); }

        .kpi-label {
            font-size: 11px;
            font-weight: 600;
            color: var(--text-muted);
            text-transform: uppercase;
            letter-spacing: 0.05em;
            margin-bottom: 6px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .kpi-number {
            font-size: 23px;
            font-weight: 700;
            color: var(--text-title);
            font-family: 'IBM Plex Mono', monospace;
            font-variant-numeric: tabular-nums;
            letter-spacing: -0.02em;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .kpi-subtext {
            font-size: 12px;
            color: var(--text-muted);
            margin-top: 4px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }

        .kpi-highlight { color: var(--red-primary); }

        .charts-row {
            display: grid;
            grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr) minmax(0, 1fr);
            gap: 16px;
            margin-bottom: 20px;
        }

        @media (max-width: 1150px) { .charts-row { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
        @media (max-width: 768px) { .charts-row { grid-template-columns: minmax(0, 1fr); } }

        .chart-card {
            min-width: 0;
            overflow: hidden;
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 18px 20px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        .chart-header {
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            margin-bottom: 14px;
            padding-bottom: 10px;
            border-bottom: 1px solid var(--border-subtle);
            gap: 8px;
        }

        .chart-header h3 { font-size: 14.5px; font-weight: 700; color: var(--text-title); }
        .chart-header .chart-meta { font-size: 11.5px; color: var(--text-muted); white-space: nowrap; }

        .chart-container {
            position: relative;
            height: 290px;
            width: 100%;
            min-width: 0;
            overflow: hidden;
        }

        .chart-container canvas {
            max-width: 100% !important;
        }

        .chart-empty {
            display: none;
            position: absolute;
            inset: 0;
            align-items: center;
            justify-content: center;
            text-align: center;
            padding: 18px;
            color: var(--text-muted);
            font-size: 13px;
            background: rgba(248, 250, 252, 0.92);
            border-radius: 6px;
            border: 1px dashed #CBD5E1;
        }

        .chart-empty.visible { display: flex; }

        .pipeline-flow {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            padding: 18px 22px;
            margin-bottom: 20px;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }

        .flow-headline {
            font-size: 12.5px;
            font-weight: 700;
            color: var(--text-title);
            margin-bottom: 14px;
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }

        .flow-grid {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: 12px;
        }

        @media (max-width: 1100px) { .flow-grid { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
        @media (max-width: 640px) { .flow-grid { grid-template-columns: minmax(0, 1fr); } }

        .flow-box {
            min-width: 0;
            background: #FAFAFA;
            border: 1px solid #E2E8F0;
            border-radius: 8px;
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

        .flow-name { font-size: 13.5px; font-weight: 600; color: var(--text-title); margin-bottom: 3px; }
        .flow-detail { font-size: 12px; color: var(--text-muted); }

        .table-section {
            background: var(--bg-card);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            overflow: hidden;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
            margin-bottom: 20px;
        }

        .table-toolbar {
            padding: 15px 20px;
            background: #FFFFFF;
            border-bottom: 1px solid var(--border-color);
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 12px;
        }

        .table-title { font-size: 15px; font-weight: 700; color: var(--text-title); }
        .toolbar-controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
        .search-input { padding: 6px 11px; border: 1px solid var(--border-color); border-radius: 6px; font-size: 12.5px; font-family: inherit; color: var(--text-title); background: #F8FAFC; min-width: 185px; outline: none; }
        .search-input:focus { border-color: var(--red-primary); background: #FFFFFF; }
        .pill { display: inline-block; padding: 2px 8px; border-radius: 9999px; font-size: 11px; font-weight: 600; font-family: 'IBM Plex Sans', sans-serif; }
        .pill-green { background: #F0FDF4; color: #15803D; border: 1px solid #BBF7D0; }
        .pill-amber { background: #FFFBEB; color: #B45309; border: 1px solid #FDE68A; }
        .pill-red { background: #FEF2F2; color: #A61C1C; border: 1px solid #FECACA; }
        .pill-slate { background: #F1F5F9; color: #475569; border: 1px solid #E2E8F0; }
        .tab-buttons { display: flex; gap: 5px; flex-wrap: wrap; }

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
                <p id="introSubtitle">Topological Batch ETL, Exact Decimal Validation, Audited DLQ, and Non-Blocking Shadow-Schema Swaps.</p>
            </div>
            <div class="status-cluster">
                <div class="system-status" id="statusPill">
                    <span class="status-dot" id="dbStatusDot"></span>
                    <span id="dbStatusText">Checking PostgreSQL Warehouse...</span>
                </div>
                <button class="refresh-btn" id="refreshBtn">↻ Refresh</button>
            </div>
        </section>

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
                    <h3>Curated Rows by Warehouse Table</h3>
                    <span class="chart-meta">Live DB Counts</span>
                </div>
                <div class="chart-container">
                    <canvas id="ingestionBarChart"></canvas>
                    <div class="chart-empty" id="barEmpty">Connect PostgreSQL to render live table counts.</div>
                </div>
            </div>

            <div class="chart-card">
                <div class="chart-header">
                    <h3>Customer Risk Portfolio</h3>
                    <span class="chart-meta">Credit Score Tiers</span>
                </div>
                <div class="chart-container">
                    <canvas id="segmentDoughnutChart"></canvas>
                    <div class="chart-empty" id="pieEmpty">Connect PostgreSQL to render risk segments.</div>
                </div>
            </div>

            <div class="chart-card">
                <div class="chart-header">
                    <h3>Transactions by Channel</h3>
                    <span class="chart-meta">Live Volume Split</span>
                </div>
                <div class="chart-container">
                    <canvas id="channelBarChart"></canvas>
                    <div class="chart-empty" id="channelEmpty">Connect PostgreSQL to render channel volume.</div>
                </div>
            </div>
        </section>

        <section class="pipeline-flow">
            <div class="flow-headline">Pipeline &amp; Non-Blocking Load Architecture</div>
            <div class="flow-grid">
                <div class="flow-box">
                    <div class="flow-num">Stage 01</div>
                    <div class="flow-name">Synthetic Generator</div>
                    <div class="flow-detail">10 Relational CSVs + Fault Manifest</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 02</div>
                    <div class="flow-name">Validation &amp; DLQ</div>
                    <div class="flow-detail">Decimal Math, FKs &amp; Cross-Chunk PK</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 03</div>
                    <div class="flow-name">Shadow-Schema COPY</div>
                    <div class="flow-detail">Bulk COPY into Bare Tables</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 04</div>
                    <div class="flow-name">Post-Load Constraints</div>
                    <div class="flow-detail">PKs, Indexes &amp; FK Validate</div>
                </div>
                <div class="flow-box">
                    <div class="flow-num">Stage 05</div>
                    <div class="flow-name">Atomic Schema Swap</div>
                    <div class="flow-detail">ALTER SCHEMA RENAME (Zero Blocking)</div>
                </div>
            </div>
        </section>

        <section class="table-section">
            <div class="table-toolbar">
                <div class="table-title">Live Warehouse Aggregate Summary</div>
                <div class="toolbar-controls">
                    <input type="text" id="explorerSearch" class="search-input" placeholder="Filter aggregate rows...">
                    <div class="tab-buttons">
                        <button class="tab-btn active" data-tab="accounts_by_type">Account Types</button>
                        <button class="tab-btn" data-tab="loans_by_type">Loan Portfolio</button>
                        <button class="tab-btn" data-tab="channels">Channels</button>
                        <button class="tab-btn" data-tab="segments">Risk Tiers</button>
                        <button class="tab-btn" data-tab="fraud_by_category">Fraud Categories</button>
                        <button class="tab-btn" data-tab="branches_by_state">Branch States</button>
                    </div>
                </div>
            </div>
            <div class="table-wrapper">
                <table id="dataTable">
                    <tbody><tr><td>Loading live warehouse aggregates...</td></tr></tbody>
                </table>
            </div>
        </section>

        <section class="table-section">
            <div class="table-toolbar">
                <div class="table-title">Recent Pipeline Runs (public.pipeline_runs)</div>
                <span id="runsCountBadge" class="pill pill-slate">Live Lineage</span>
            </div>
            <div class="table-wrapper">
                <table id="runsTable">
                    <thead>
                        <tr>
                            <th>Run ID</th>
                            <th>Timestamp</th>
                            <th>Rows Loaded</th>
                            <th>Git SHA</th>
                        </tr>
                    </thead>
                    <tbody>
                        <tr><td colspan="4">Loading pipeline run history...</td></tr>
                    </tbody>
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

        const channelChart = new Chart(document.getElementById('channelBarChart').getContext('2d'), {
            type: 'bar',
            data: { labels: [], datasets: [{ label: 'Transactions', data: [], backgroundColor: '#334155', borderRadius: 4 }] },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: ctx => Number(ctx.raw).toLocaleString() + ' txns' } }
                },
                scales: {
                    x: { grid: { color: '#EDF2F7' }, ticks: { callback: val => val >= 1000 ? (val / 1000) + 'k' : val, font: { family: 'IBM Plex Mono', size: 10.5 } } },
                    y: { grid: { display: false }, ticks: { font: { family: 'IBM Plex Sans', size: 11 } } }
                }
            }
        });

        let liveAggregates = { accounts_by_type: [], loans_by_type: [], channels: [], segments: [], fraud_by_category: [], branches_by_state: [] };
        let activeTab = 'accounts_by_type';

        function escapeHtml(val) {
            return String(val ?? '')
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;');
        }

        function renderBadge(text) {
            const s = String(text ?? '');
            const lower = s.toLowerCase();
            if (lower.includes('premium') || lower === 'active' || lower === 'resolved') return `<span class="pill pill-green">${escapeHtml(s)}</span>`;
            if (lower.includes('standard') || lower === 'dormant' || lower === 'open') return `<span class="pill pill-amber">${escapeHtml(s)}</span>`;
            if (lower.includes('subprime') || lower.includes('fraud') || lower === 'defaulted' || lower === 'blocked') return `<span class="pill pill-red">${escapeHtml(s)}</span>`;
            return `<span class="pill pill-slate">${escapeHtml(s)}</span>`;
        }

        function renderExplorerTable(name) {
            const table = document.getElementById('dataTable');
            const filterText = (document.getElementById('explorerSearch').value || '').trim().toLowerCase();
            const rawRows = liveAggregates[name] || [];
            const schemas = {
                accounts_by_type: {
                    headers: ['Account Type', 'Account Count', 'Total Balance'],
                    map: r => [r.account_type, formatInt(r.account_count), formatCurrencyCompact(r.total_balance)],
                    badgeCols: [0]
                },
                loans_by_type: {
                    headers: ['Loan Type', 'Status', 'Loan Count', 'Total Principal', 'Avg Rate (%)'],
                    map: r => [r.loan_type, r.status, formatInt(r.loan_count), formatCurrencyCompact(r.total_principal), r.avg_rate],
                    badgeCols: [1]
                },
                channels: {
                    headers: ['Channel', 'Transaction Count', 'Total Volume'],
                    map: r => [r.channel, formatInt(r.count), formatCurrencyCompact(r.volume)],
                    badgeCols: [0]
                },
                segments: {
                    headers: ['Customer Risk Tier', 'Customer Count'],
                    map: r => [r.customer_segment, formatInt(r.count)],
                    badgeCols: [0]
                },
                fraud_by_category: {
                    headers: ['Merchant Category', 'Flagged Count', 'Flagged Volume'],
                    map: r => [r.merchant_category, formatInt(r.fraud_count), formatCurrencyCompact(r.fraud_volume)],
                    badgeCols: []
                },
                branches_by_state: {
                    headers: ['State', 'Branch Count'],
                    map: r => [r.state, formatInt(r.branch_count)],
                    badgeCols: []
                }
            };
            const spec = schemas[name];
            const mapped = rawRows.map(r => spec.map(r));
            const filtered = filterText
                ? mapped.filter(cols => cols.some(c => String(c ?? '').toLowerCase().includes(filterText)))
                : mapped;
            let html = '<thead><tr>' + spec.headers.map(h => `<th>${escapeHtml(h)}</th>`).join('') + '</tr></thead><tbody>';
            if (!filtered.length) {
                html += `<tr><td colspan="${spec.headers.length}">No live aggregates available for ${escapeHtml(name)}.</td></tr>`;
            } else {
                filtered.forEach(cols => {
                    html += '<tr>' + cols.map((c, idx) => `<td>${spec.badgeCols.includes(idx) ? renderBadge(c) : escapeHtml(c)}</td>`).join('') + '</tr>';
                });
            }
            html += '</tbody>';
            table.innerHTML = html;
        }

        function renderRunsTable(runs) {
            const tbody = document.querySelector('#runsTable tbody');
            const badge = document.getElementById('runsCountBadge');
            if (!runs || !runs.length) {
                badge.textContent = 'No runs recorded';
                tbody.innerHTML = '<tr><td colspan="4">No pipeline runs found in public.pipeline_runs.</td></tr>';
                return;
            }
            badge.textContent = `Latest ${runs.length} runs`;
            tbody.innerHTML = runs.map(r => `<tr><td>#${escapeHtml(r.run_id)}</td><td>${escapeHtml(r.timestamp)}</td><td>${formatInt(r.dataset_size)}</td><td><span class="pill pill-slate">${escapeHtml(r.git_sha || 'unknown')}</span></td></tr>`).join('');
        }

        function setChartEmptyOverlays(isOffline) {
            ['barEmpty', 'pieEmpty', 'channelEmpty'].forEach(id => {
                document.getElementById(id).classList.toggle('visible', isOffline);
            });
        }

        document.querySelectorAll('.tab-btn[data-tab]').forEach(btn => {
            btn.addEventListener('click', () => {
                activeTab = btn.getAttribute('data-tab');
                document.querySelectorAll('.tab-btn[data-tab]').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                renderExplorerTable(activeTab);
            });
        });

        document.getElementById('explorerSearch').addEventListener('input', () => renderExplorerTable(activeTab));
        document.getElementById('refreshBtn').addEventListener('click', () => loadDashboardFromDb());

        async function loadDashboardFromDb() {
            const pill = document.getElementById('statusPill');
            const label = document.getElementById('dbStatusText');
            const footer = document.getElementById('dashboardFooter');
            const refreshBtn = document.getElementById('refreshBtn');
            refreshBtn.disabled = true;
            refreshBtn.textContent = '↻ Loading...';

            function setUnavailable() {
                pill.classList.add('offline');
                label.textContent = 'Warehouse unavailable';
                footer.textContent = 'Warehouse unavailable';
                setChartEmptyOverlays(true);
                document.querySelectorAll('.kpi-number').forEach(el => { el.textContent = '—'; });
                liveAggregates = { accounts_by_type: [], loans_by_type: [], channels: [], segments: [], fraud_by_category: [], branches_by_state: [] };
                renderExplorerTable(activeTab);
                renderRunsTable([]);
            }

            try {
                const resp = await fetch('/dashboard-metrics');
                if (!resp.ok) { setUnavailable(); return; }
                const data = await resp.json();
                if (!data.available) { setUnavailable(); return; }

                pill.classList.remove('offline');
                setChartEmptyOverlays(false);

                const schema = data.active_schema || 'warehouse';
                label.textContent = `PostgreSQL Active (${schema})`;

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

                if (run && run.timestamp) {
                    document.getElementById('kpiPipelineSub').textContent = `Commit ${run.git_sha || 'unknown'}`;
                    footer.textContent = `Live PostgreSQL (${schema}) • Pipeline run ${run.timestamp} • ${formatInt(run.dataset_size)} rows`;
                } else {
                    footer.textContent = `Live PostgreSQL (${schema}) • ${formatInt(totalWarehouseRows)} curated rows`;
                }

                const tables = data.table_counts || [];
                barChart.data.labels = tables.map(t => t.label);
                barChart.data.datasets[0].data = tables.map(t => t.rows);
                barChart.update();

                const segments = data.customer_segments || [];
                pieChart.data.labels = segments.map(s => s.customer_segment);
                pieChart.data.datasets[0].data = segments.map(s => s.count);
                pieChart.update();

                const channels = data.channel_breakdown || [];
                channelChart.data.labels = channels.map(c => c.channel);
                channelChart.data.datasets[0].data = channels.map(c => c.count);
                channelChart.update();

                const aggs = data.aggregates || {};
                liveAggregates = {
                    accounts_by_type: aggs.accounts_by_type || [],
                    loans_by_type: aggs.loans_by_type || [],
                    channels: channels,
                    segments: segments,
                    fraud_by_category: aggs.fraud_by_category || [],
                    branches_by_state: aggs.branches_by_state || [],
                };
                renderExplorerTable(activeTab);
                renderRunsTable(data.pipeline_runs || []);
            } catch (err) {
                setUnavailable();
            } finally {
                refreshBtn.disabled = false;
                refreshBtn.textContent = '↻ Refresh';
            }
        }

        loadDashboardFromDb();
    </script>
</body>
</html>
"""
