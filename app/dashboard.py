DASHBOARD_HTML = """
<!DOCTYPE html>
<html lang="en" class="h-full bg-slate-950">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Distributed Rate Limiter Dashboard</title>
    <script src="https://cdn.tailwindcss.com"></script>
    <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
    <link href="https://fonts.googleapis.com/css2?family=Outfit:wght@300;400;500;600;700&display=swap" rel="stylesheet">
    <style>
        body {
            font-family: 'Outfit', sans-serif;
        }
        .glass {
            background: rgba(30, 41, 59, 0.45);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(255, 255, 255, 0.05);
        }
    </style>
</head>
<body class="h-full text-slate-100 flex flex-col">
    <!-- Navbar -->
    <header class="glass sticky top-0 z-40 border-b border-slate-800">
        <div class="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between">
            <div class="flex items-center gap-3">
                <div class="w-8 h-8 rounded-lg bg-indigo-600 flex items-center justify-center shadow-lg shadow-indigo-500/30 animate-pulse">
                    <svg class="w-5 h-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor">
                        <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2.5" d="M13 10V3L4 14h7v7l9-11h-7z" />
                    </svg>
                </div>
                <div>
                    <h1 class="text-lg font-bold tracking-wide bg-gradient-to-r from-indigo-400 via-purple-400 to-pink-400 bg-clip-text text-transparent">Antigravity Rate Limiter</h1>
                    <p class="text-xs text-slate-500 font-medium">Distributed Redis State Monitoring</p>
                </div>
            </div>
            <div class="flex items-center gap-4">
                <span class="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                    <span class="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-ping"></span>
                    Live Connected
                </span>
            </div>
        </div>
    </header>

    <!-- Main Content -->
    <main class="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6 overflow-y-auto">
        
        <!-- Status Summary Cards -->
        <div class="grid grid-cols-1 md:grid-cols-4 gap-6">
            <div class="glass rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <span class="text-sm font-semibold text-slate-400">Total Requests</span>
                <span class="text-3xl font-extrabold mt-2 text-indigo-400" id="stat-total">0</span>
                <span class="text-xs text-slate-500 mt-1">Accumulated overall hits</span>
            </div>
            <div class="glass rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <span class="text-sm font-semibold text-slate-400">Allowed Requests</span>
                <span class="text-3xl font-extrabold mt-2 text-emerald-400" id="stat-allowed">0</span>
                <span class="text-xs text-slate-500 mt-1">Requests passed successfully</span>
            </div>
            <div class="glass rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <span class="text-sm font-semibold text-slate-400">Blocked Requests</span>
                <span class="text-3xl font-extrabold mt-2 text-rose-500" id="stat-blocked">0</span>
                <span class="text-xs text-slate-500 mt-1">429 Rate limited requests</span>
            </div>
            <div class="glass rounded-xl p-5 shadow-xl flex flex-col justify-between">
                <span class="text-sm font-semibold text-slate-400">Block Rate</span>
                <span class="text-3xl font-extrabold mt-2 text-amber-400" id="stat-rate">0%</span>
                <span class="text-xs text-slate-500 mt-1">Percentage of blocked hits</span>
            </div>
        </div>

        <!-- Middle Section: Chart & Policy configuration -->
        <div class="grid grid-cols-1 lg:grid-cols-3 gap-6">
            <!-- Traffic Chart -->
            <div class="glass rounded-xl p-6 shadow-xl lg:col-span-2 flex flex-col">
                <div class="flex items-center justify-between mb-4">
                    <h2 class="text-base font-bold text-slate-200">Real-Time Traffic Ratio</h2>
                    <span class="text-xs text-slate-500">Updates every 2 seconds</span>
                </div>
                <div class="flex-1 min-h-[220px] flex items-center justify-center">
                    <canvas id="trafficChart" class="w-full max-h-[260px]"></canvas>
                </div>
            </div>

            <!-- Dynamic Policy Form -->
            <div class="glass rounded-xl p-6 shadow-xl flex flex-col">
                <h2 class="text-base font-bold text-slate-200 mb-4">Dynamic Policy Config</h2>
                <form id="policyForm" class="space-y-4 flex-1 flex flex-col justify-between">
                    <div>
                        <label class="block text-xs font-semibold text-slate-400 mb-1">Tier</label>
                        <select id="policyTier" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-indigo-500" onchange="loadSelectedPolicy()">
                            <option value="free">Free Tier</option>
                            <option value="paid">Paid Tier</option>
                            <option value="admin">Admin Tier</option>
                        </select>
                    </div>
                    <div>
                        <label class="block text-xs font-semibold text-slate-400 mb-1">Algorithm</label>
                        <select id="policyAlgo" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-indigo-500">
                            <option value="fixed_window">Fixed Window Counter</option>
                            <option value="sliding_window_log">Sliding Window Log</option>
                            <option value="sliding_window_counter">Sliding Window Counter (Approx)</option>
                            <option value="token_bucket">Token Bucket</option>
                        </select>
                    </div>
                    <div class="grid grid-cols-2 gap-3">
                        <div>
                            <label class="block text-xs font-semibold text-slate-400 mb-1">Request Limit</label>
                            <input type="number" id="policyLimit" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-indigo-500" min="1">
                        </div>
                        <div>
                            <label class="block text-xs font-semibold text-slate-400 mb-1">Window (Secs)</label>
                            <input type="number" id="policyWindow" class="w-full bg-slate-900 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 focus:outline-none focus:border-indigo-500" min="1">
                        </div>
                    </div>
                    <button type="submit" class="w-full mt-4 bg-indigo-600 hover:bg-indigo-500 active:bg-indigo-700 text-white font-semibold py-2 px-4 rounded-lg transition text-sm shadow-lg shadow-indigo-600/20">
                        Update Policy
                    </button>
                </form>
            </div>
        </div>

        <!-- Lower Section: Active Clients & Live Log -->
        <div class="grid grid-cols-1 lg:grid-cols-2 gap-6">
            <!-- Active Clients Table -->
            <div class="glass rounded-xl p-6 shadow-xl flex flex-col">
                <h2 class="text-base font-bold text-slate-200 mb-4">Active Clients</h2>
                <div class="flex-1 overflow-x-auto">
                    <table class="w-full text-left text-sm border-collapse">
                        <thead>
                            <tr class="border-b border-slate-800 text-slate-400 font-semibold text-xs">
                                <th class="pb-3">Client Identifier</th>
                                <th class="pb-3 text-center">Tier</th>
                                <th class="pb-3 text-right">Allowed</th>
                                <th class="pb-3 text-right text-rose-400">Blocked</th>
                                <th class="pb-3 text-right">Block Rate</th>
                            </tr>
                        </thead>
                        <tbody id="clients-tbody" class="divide-y divide-slate-800">
                            <!-- Populated dynamically -->
                            <tr>
                                <td colspan="5" class="py-4 text-center text-slate-500 text-xs">No active clients yet. Send some traffic!</td>
                            </tr>
                        </tbody>
                    </table>
                </div>
            </div>

            <!-- Live Activity Log -->
            <div class="glass rounded-xl p-6 shadow-xl flex flex-col">
                <h2 class="text-base font-bold text-slate-200 mb-4">Live Request Stream</h2>
                <div class="flex-1 max-h-[300px] overflow-y-auto space-y-3 pr-2" id="activity-log">
                    <p class="text-slate-500 text-center py-8 text-xs">No request activity recorded yet.</p>
                </div>
            </div>
        </div>
    </main>

    <footer class="border-t border-slate-900 bg-slate-950 py-4 text-center text-xs text-slate-600 font-medium">
        Distributed Rate Limiter Service. Powered by FastAPI & Redis Lua Engine.
    </footer>

    <!-- Scripting -->
    <script>
        let chart = null;
        let policyData = {};

        function initChart() {
            const ctx = document.getElementById('trafficChart').getContext('2d');
            chart = new Chart(ctx, {
                type: 'doughnut',
                data: {
                    labels: ['Allowed Requests', 'Blocked Requests'],
                    datasets: [{
                        data: [0, 0],
                        backgroundColor: [
                            'rgba(16, 185, 129, 0.75)',
                            'rgba(244, 63, 94, 0.75)'
                        ],
                        borderColor: [
                            'rgba(16, 185, 129, 1)',
                            'rgba(244, 63, 94, 1)'
                        ],
                        borderWidth: 2,
                        hoverOffset: 6
                    }]
                },
                options: {
                    responsive: true,
                    maintainAspectRatio: false,
                    plugins: {
                        legend: {
                            position: 'bottom',
                            labels: {
                                color: '#94a3b8',
                                font: {
                                    size: 12,
                                    family: 'Outfit'
                                }
                            }
                        }
                    },
                    cutout: '60%'
                }
            });
        }

        async function fetchMetrics() {
            try {
                const res = await fetch('/metrics');
                if (!res.ok) throw new Error('API Error');
                const data = await res.json();
                
                // Update counters
                document.getElementById('stat-total').innerText = data.total_requests || 0;
                document.getElementById('stat-allowed').innerText = data.allowed_requests || 0;
                document.getElementById('stat-blocked').innerText = data.blocked_requests || 0;
                
                const rate = data.total_requests > 0 
                    ? ((data.blocked_requests / data.total_requests) * 100).toFixed(1) 
                    : "0.0";
                document.getElementById('stat-rate').innerText = rate + "%";

                // Update Chart
                if (chart) {
                    chart.data.datasets[0].data = [data.allowed_requests || 0, data.blocked_requests || 0];
                    chart.update();
                }

                // Update policies cache
                policyData = data.policies || {};
                
                // Initialize policy form values on first load
                if (Object.keys(policyData).length > 0 && !window.policyLoaded) {
                    loadSelectedPolicy();
                    window.policyLoaded = true;
                }

                // Update Clients Table
                const tbody = document.getElementById('clients-tbody');
                if (data.clients && data.clients.length > 0) {
                    tbody.innerHTML = data.clients.map(c => {
                        const total = c.allowed + c.blocked;
                        const blockRate = total > 0 ? ((c.blocked / total) * 100).toFixed(1) + "%" : "0%";
                        return `
                            <tr class="hover:bg-slate-800/30 transition text-xs border-b border-slate-900">
                                <td class="py-3 font-semibold text-slate-300 font-mono">${c.id}</td>
                                <td class="py-3 text-center">
                                    <span class="px-2 py-0.5 rounded-full font-bold ${
                                        c.tier === 'paid' ? 'bg-indigo-500/10 text-indigo-400' :
                                        c.tier === 'admin' ? 'bg-purple-500/10 text-purple-400' :
                                        'bg-slate-500/10 text-slate-400'
                                    }">${c.tier}</span>
                                </td>
                                <td class="py-3 text-right font-medium text-emerald-400">${c.allowed}</td>
                                <td class="py-3 text-right font-medium text-rose-500">${c.blocked}</td>
                                <td class="py-3 text-right text-slate-400 font-medium">${blockRate}</td>
                            </tr>
                        `;
                    }).join('');
                } else {
                    tbody.innerHTML = `
                        <tr>
                            <td colspan="5" class="py-4 text-center text-slate-500 text-xs">No active clients yet. Send some traffic!</td>
                        </tr>
                    `;
                }

                // Update Activity Stream
                const log = document.getElementById('activity-log');
                if (data.activity && data.activity.length > 0) {
                    log.innerHTML = data.activity.map(act => {
                        const date = new Date(act.timestamp * 1000).toLocaleTimeString();
                        return `
                            <div class="flex items-center justify-between p-2 rounded-lg bg-slate-900/60 border border-slate-850 hover:border-slate-800 transition">
                                <div class="flex items-center gap-2">
                                    <span class="px-1.5 py-0.5 rounded text-[10px] font-bold ${
                                        act.allowed ? 'bg-emerald-500/10 text-emerald-400' : 'bg-rose-500/10 text-rose-400'
                                    }">
                                        ${act.allowed ? 'PASS' : 'BLOCK'}
                                    </span>
                                    <span class="text-xs text-slate-300 font-semibold font-mono">${act.client_id}</span>
                                    <span class="text-xs text-slate-500">→</span>
                                    <span class="text-xs text-indigo-300 font-mono">${act.path}</span>
                                </div>
                                <div class="text-[10px] text-slate-600 font-medium">
                                    ${date} (${act.algorithm})
                                </div>
                            </div>
                        `;
                    }).join('');
                } else {
                    log.innerHTML = `<p class="text-slate-500 text-center py-8 text-xs">No request activity recorded yet.</p>`;
                }

            } catch (err) {
                console.error("Failed to fetch metrics", err);
            }
        }

        function loadSelectedPolicy() {
            const tier = document.getElementById('policyTier').value;
            const policy = policyData[tier];
            if (policy) {
                // If it has endpoints with "/api/resource", prioritize showing that config or default
                const config = policy.endpoints["/api/resource"] || policy.default;
                document.getElementById('policyAlgo').value = config.algorithm;
                document.getElementById('policyLimit').value = config.limit;
                document.getElementById('policyWindow').value = config.window;
            }
        }

        document.getElementById('policyForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const tier = document.getElementById('policyTier').value;
            const config = {
                default: {
                    algorithm: document.getElementById('policyAlgo').value,
                    limit: parseInt(document.getElementById('policyLimit').value),
                    window: parseInt(document.getElementById('policyWindow').value)
                },
                endpoints: {
                    "/api/resource": {
                        algorithm: document.getElementById('policyAlgo').value,
                        limit: parseInt(document.getElementById('policyLimit').value),
                        window: parseInt(document.getElementById('policyWindow').value)
                    }
                }
            };

            try {
                const res = await fetch(`/admin/policy/${tier}`, {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify(config)
                });
                
                if (res.ok) {
                    alert(`Successfully updated policy for ${tier}!`);
                    fetchMetrics();
                } else {
                    alert('Failed to update policy');
                }
            } catch (err) {
                console.error(err);
                alert('Connection error');
            }
        });

        // Initialize
        initChart();
        fetchMetrics();
        // Poll every 2s
        setInterval(fetchMetrics, 2000);
    </script>
</body>
</html>
"""
