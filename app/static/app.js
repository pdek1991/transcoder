const API_BASE = '/api';
let thumbCache = Date.now();
let allChannels = [];
let editId = null;

// Helper for UI Time
function formatTime(ts) {
    if (ts === "PERMANENT") return "Lifetime";
    if (!ts) return "Unknown";
    const left = ts - (Date.now() / 1000);
    if (left < 0) return "Expired";
    return Math.floor(left / 86400) + "d " + Math.floor((left % 86400) / 3600) + "h";
}

// License Display UI
function updateLicDisplay(data) {
    const el = document.getElementById('lic-info');
    if (!el) return;
    const valid = data.valid;
    const color = valid ? '#0aff9d' : '#ff334b';
    el.innerHTML = `
        <div style="background:rgba(255,255,255,0.03); padding:20px; border-radius:12px; border:1px solid ${color};">
            <h2 style="color:${color}; margin:0 0 10px 0;">${data.msg}</h2>
            <div style="display:grid; grid-template-columns:1fr 1fr; gap:10px; font-size:13px; color:#ccc;">
                <div>Type: <b style="color:#fff">${data.data.type || '-'}</b></div>
                <div>Limit: <b style="color:#fff">${data.data.channels || 0} Ch</b></div>
                <div>Expiry: <b style="color:#fff">${formatTime(data.data.expiry)}</b></div>
            </div>
        </div>
    `;
}

// Main Dashboard Renderer
async function renderDashboard() {
    try {
        const res = await fetch(`${API_BASE}/channels`);
        const data = await res.json();
        allChannels = data; // Update global state

        const grid = document.getElementById('dashboard-grid');
        if (!grid) return;
        grid.innerHTML = '';

        if (allChannels.length === 0) {
            grid.innerHTML = '<div style="color:#555; padding:20px;">No channels configured.</div>';
            return;
        }

        allChannels.forEach(ch => {
            const isRun = ch.status === 'RUNNING';
            const isNoSignal = ch.stats && ch.stats.bitrate === "NO SIGNAL";
            const statusColor = isRun ? 'st-running' : (ch.status.toLowerCase().includes('stop') ? 'st-stopped' : 'st-error');

            let imgHtml = '<div class="placeholder">OFFLINE</div>';
            if (isNoSignal) {
                imgHtml = '<div class="placeholder" style="background:#ff334b; color:#fff; font-weight:bold">NO SIGNAL</div>';
            } else if (isRun && ch.preview_url) {
                imgHtml = `<img src="${ch.preview_url}&cache=${thumbCache}">`;
            } else if (ch.status === 'STARTING') {
                imgHtml = '<div class="placeholder" style="color:var(--primary)">STARTING...</div>';
            }

            let statsHtml = '';
            if (isRun && ch.stats && !isNoSignal) {
                const cpuColor = ch.stats.cpu > 70 ? 'var(--danger)' : '#aaa';
                statsHtml = `
                    <div class="stats-row" style="flex-wrap:wrap">
                        <span class="badg">CPU <b style="color:${cpuColor}">${ch.stats.cpu}%</b></span>
                        <span class="badg">MEM <b>${ch.stats.mem_mb} MB</b></span>
                        <span class="badg" style="background:rgba(255,255,255,0.1)">BITRATE: <b>${ch.stats.bitrate || '0'}</b></span>
                        <span class="badg">FPS: <b>${ch.stats.fps || '0'}</b></span>
                    </div>
                `;
            } else if (isNoSignal) {
                statsHtml = '<div class="stats-row" style="color:var(--danger); font-weight:bold">SIGNAL LOSS DETECTED</div>';
            }

            let buttons = '';
            if (isRun || ch.status === 'STARTING') {
                buttons = `
                    <button class="btn btn-danger" onclick="doCtrl(${ch.id}, 'stop')">STOP</button>
                    ${isRun ? `<button class="btn" onclick="doCtrl(${ch.id}, 'restart')">RESTART</button>` : ''}
                `;
            } else {
                buttons = `
                    <button class="btn btn-primary" onclick="doCtrl(${ch.id}, 'start')">START</button>
                    <button class="btn" onclick="openEdit(${ch.id})">EDIT</button>
                `;
            }

            // Assemble Card
            grid.innerHTML += `
               <div class="card ${isRun ? 'card-active' : ''}">
                   <div class="card-header">
                       <h3><span class="status-dot ${statusColor}"></span>${ch.name}</h3>
                       <span style="font-size:10px; color:#666">ID: ${ch.id}</span>
                   </div>
                   <div class="card-body">
                       <div class="preview">${imgHtml}</div>
                       <div class="details">
                           ${statsHtml}
                           <p><span class="label">IN</span> <span style="font-size:11px; color:#eee">${ch.input}</span></p>
                           <p><span class="label">OUT</span> <span style="font-size:11px; color:#eee">${ch.output}</span></p>
                           <p><span class="label">INT</span> ${ch.interface || 'Auto (Default)'}</p>
                           <p><span class="label">CFG</span> ${ch.profile?.res || '720p'} / ${ch.profile?.bitrate || '2M'}</p>
                           ${ch.last_error ? `<div style="color:var(--danger); font-size:11px; margin-top:5px; border-top:1px solid #322; padding-top:5px;">${ch.last_error}</div>` : ''}
                       </div>
                   </div>
                   <div class="actions">${buttons}</div>
               </div>
            `;
        });
    } catch (e) {
        console.error("Dashboard Render Failed:", e);
    }
}

// Global Sync Loop
async function loop() {
    try {
        const sRes = await fetch(`${API_BASE}/status`);
        if (sRes.ok) {
            const data = await sRes.json();
            const cpuBar = document.getElementById('cpu-bar');
            const ramBar = document.getElementById('ram-bar');
            const uptimeLbl = document.getElementById('uptime-lbl');
            const displayHwid = document.getElementById('display-hwid');

            if (cpuBar) cpuBar.style.width = data.cpu + "%";
            if (ramBar) ramBar.style.width = data.memory + "%";
            if (uptimeLbl) uptimeLbl.innerText = "UP: " + Math.floor(data.uptime / 60) + "m";
            updateLicDisplay(data.license);
            if (data.hwid && displayHwid) displayHwid.innerText = data.hwid;
        }
        await renderDashboard();
        thumbCache = Date.now();
    } catch (e) {
        console.warn("Update Loop Interrupted:", e);
    }
}

// Sidebar Navigation
function showView(viewId) {
    document.querySelectorAll('.view').forEach(el => el.classList.remove('active'));
    document.querySelectorAll('.nav-btn').forEach(el => el.classList.remove('active'));
    const targetView = document.getElementById('view-' + viewId);
    if (targetView) targetView.classList.add('active');

    // Highlight sidebar
    const navBtns = document.querySelectorAll('.nav-btn');
    navBtns.forEach(btn => {
        if (btn.innerText.toLowerCase().includes(viewId)) btn.classList.add('active');
    });

    if (viewId === 'settings') loadSettings();
}

// Control Actions (Start/Stop/Restart)
async function doCtrl(id, action) {
    try {
        const res = await fetch(`${API_BASE}/channels/${id}/control?action=${action}`, { method: 'POST' });
        if (!res.ok) {
            const err = await res.json();
            alert(`Control Error: ${err.detail || 'Connection failed'}`);
        }
        loop(); // Force immediate UI refresh after action
    } catch (e) {
        alert("Server communication error.");
    }
}

// Channel Configuration (Modals)
// Helper for Bitrate Parsing
function parseBitrate(val) {
    if (!val) return null;
    val = String(val).toLowerCase();
    let mult = 1;
    if (val.includes('k')) mult = 1000;
    if (val.includes('m')) mult = 1000000;
    return parseInt(parseFloat(val.replace(/[km]/g, '')) * mult);
}

function toggleVbrField() {
    const mode = document.getElementById('ch-mode').value;
    const vbrGroup = document.getElementById('vbr-group');
    const vbrInput = document.getElementById('ch-max-bitrate');

    if (mode === 'vbr') {
        vbrGroup.style.opacity = '1';
        vbrGroup.style.pointerEvents = 'auto';
        vbrInput.disabled = false;
    } else {
        vbrGroup.style.opacity = '0.5';
        vbrGroup.style.pointerEvents = 'none';
        vbrInput.disabled = true;
        vbrInput.value = ''; // clear when disabled
    }
}

async function loadInterfaces(selectedIp) {
    try {
        const res = await fetch(`${API_BASE}/interfaces`);
        const ifaces = await res.json();
        const sel = document.getElementById('ch-interface');
        if (!sel) return;
        sel.innerHTML = '<option value="">Auto (Default)</option>';
        ifaces.forEach(iface => {
            const opt = document.createElement('option');
            opt.value = iface.ip;
            opt.innerText = iface.name;
            if (iface.ip === selectedIp) opt.selected = true;
            sel.appendChild(opt);
        });
    } catch (e) { }
}

function openAddModal() {
    editId = null;
    document.getElementById('modal-title').innerText = "New Channel";
    document.getElementById('ch-name').value = "";
    document.getElementById('ch-input').value = "";
    document.getElementById('ch-output').value = "";
    document.getElementById('ch-mode').value = "cbr";
    document.getElementById('ch-max-bitrate').value = "";
    toggleVbrField();
    loadInterfaces("");
    document.getElementById('channel-modal').classList.add('open');
    document.getElementById('btn-delete').style.display = 'none';
}

function openEdit(id) {
    const ch = allChannels.find(c => c.id == id);
    if (!ch) return;
    editId = id;
    document.getElementById('modal-title').innerText = "Edit " + ch.name;
    document.getElementById('ch-name').value = ch.name;
    document.getElementById('ch-input').value = ch.input;
    document.getElementById('ch-output').value = ch.output;
    document.getElementById('ch-res').value = ch.profile?.res || '720p';
    document.getElementById('ch-bitrate').value = ch.profile?.bitrate || '4000k';

    // New Fields
    document.getElementById('ch-mode').value = ch.profile?.bitrate_mode || ch.bitrate_mode || 'cbr';

    // Convert Int Max Bitrate to String for Display (e.g. 6000000 -> 6000k)
    let maxBr = ch.profile?.max_bitrate || ch.max_bitrate;
    if (maxBr && maxBr > 1000) maxBr = (maxBr / 1000) + "k";
    document.getElementById('ch-max-bitrate').value = maxBr || "";

    toggleVbrField();

    loadInterfaces(ch.interface || "");
    document.getElementById('channel-modal').classList.add('open');
    document.getElementById('btn-delete').style.display = 'block';
}

function closeModal() {
    document.getElementById('channel-modal').classList.remove('open');
}

async function submitChannelForm() {
    const mode = document.getElementById('ch-mode').value;
    const maxBrStr = document.getElementById('ch-max-bitrate').value;

    const payload = {
        id: editId || Date.now(),
        name: document.getElementById('ch-name').value,
        input: document.getElementById('ch-input').value,
        output: document.getElementById('ch-output').value,
        interface: document.getElementById('ch-interface').value,
        enabled: false,
        // Top Level Params
        bitrate_mode: mode,
        max_bitrate: (mode === 'vbr' && maxBrStr) ? parseBitrate(maxBrStr) : null,

        profile: {
            res: document.getElementById('ch-res').value,
            bitrate: document.getElementById('ch-bitrate').value,
            codec: 'libx264',
            // Also store in profile for legacy compatibility if needed
            bitrate_mode: mode,
            max_bitrate: (mode === 'vbr' && maxBrStr) ? parseBitrate(maxBrStr) : null
        }
    };

    if (!payload.input || !payload.name) {
        alert("Name and Input URL are required.");
        return;
    }

    // Validate VBR Logic
    if (mode === 'vbr') {
        const target = parseBitrate(payload.profile.bitrate);
        const max = payload.max_bitrate;
        if (!max || max <= target) {
            alert("For VBR, Max Bitrate MUST be higher than Target Bitrate.");
            return;
        }
    }

    const method = editId ? 'PUT' : 'POST';
    const url = editId ? `${API_BASE}/channels/${editId}` : `${API_BASE}/channels`;

    try {
        const res = await fetch(url, {
            method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        });
        if (!res.ok) {
            const err = await res.json();
            alert(`Save Error: ${err.detail}`);
            return;
        }
        closeModal();
        loop();
    } catch (e) { alert("Failed to save channel."); }
}

async function deleteChannel() {
    if (!editId || !confirm("Delete this channel permanently?")) return;
    try {
        const res = await fetch(`${API_BASE}/channels/${editId}`, { method: 'DELETE' });
        if (!res.ok) {
            const err = await res.json();
            alert(`Delete Denied: ${err.detail || 'Stop the channel first.'}`);
            return;
        }
        closeModal();
        loop();
    } catch (e) { alert("Delete failed."); }
}

// System Operations
async function loadSettings() {
    try {
        const res = await fetch(`${API_BASE}/settings`);
        const data = await res.json();
        document.getElementById('sys-port').value = data.http_port;
        document.getElementById('sys-log').value = data.log_level;
    } catch (e) { }
}

async function saveSettings() {
    const payload = {
        http_port: parseInt(document.getElementById('sys-port').value),
        log_level: document.getElementById('sys-log').value
    };
    await fetch(`${API_BASE}/settings`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
    });
    alert("System settings saved. Restart required for port changes.");
}

async function uploadLicense() {
    const fileEl = document.getElementById('lic-upload-file');
    const f = fileEl.files[0];
    if (!f) { alert("Please select a .lic file."); return; }
    const fd = new FormData();
    fd.append('file', f);
    try {
        const res = await fetch(`${API_BASE}/license/upload`, { method: 'POST', body: fd });
        if (res.ok) {
            alert("License installed successfully!");
            location.reload();
        } else alert("Invalid License File.");
    } catch (e) { alert("Upload error."); }
}

function copyHWID() {
    const text = document.getElementById('display-hwid').innerText;
    navigator.clipboard.writeText(text).then(() => alert("HWID copied to clipboard."));
}

// Initialize Application
setInterval(loop, 3000);
loop();
