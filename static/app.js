let pollMs = 5000;
let pollTimer = null;

function showError(code, msg) {
  const banner = document.getElementById('err-banner');
  if (!code && !msg) {
    banner.classList.remove('show');
    return;
  }
  document.getElementById('err-code').innerText = code || 'ERROR';
  document.getElementById('err-msg').innerText = msg || 'Unknown error';
  banner.classList.add('show');
}

function setTile(id, label, isOn) {
  const tile = document.getElementById('tile-' + id);
  const state = document.getElementById('state-' + id);
  state.innerText = label;
  tile.classList.toggle('on', Boolean(isOn));
}

function setPill(text, cls) {
  const pill = document.getElementById('conn');
  pill.innerText = text;
  pill.classList.remove('err', 'syncing');
  if (cls) pill.classList.add(cls);
}

function startPolling(ms) {
  if (pollTimer && pollMs === ms) return;
  if (pollTimer) clearInterval(pollTimer);
  pollMs = ms;
  pollTimer = setInterval(() => {
    if (document.visibilityState === 'visible') {
      refresh(false);
    }
  }, pollMs);
}

async function refresh(manual = false) {
  const btn = document.getElementById('refresh-btn');
  if (manual) btn.classList.add('loading');
  try {
    const r = await fetch(manual ? '/api/status?force=1' : '/api/status');
    //const r = await fetch('/api/status');
    const d = await r.json();
    if (!r.ok || d.error) {
      setPill('Offline', 'err');
      showError(d.code || `HTTP ${r.status}`, d.error || 'Spa unreachable');
      document.getElementById('sync-note').innerText = 'Sync failed';
      return;
    }

    if (d.poll_ms) startPolling(d.poll_ms);

    if (d.fault) {
      showError(d.fault.code, d.fault.detail);
    } else {
      showError(null, null);
    }
    if (d.circ) {
      const circTile = document.getElementById('tile-circ');
      const circState = document.getElementById('state-circ');
      if (circTile) circTile.classList.toggle('on', Boolean(d.circ.on));
      if (circState) circState.textContent = d.circ.label;
    }

    const hasTemp = d.temp !== null && d.temp !== undefined;
    document.getElementById('water').innerText = hasTemp ? `${d.temp}°` : '--°';
    document.getElementById('target').innerText =
      d.target !== null && d.target !== undefined ? `Target: ${d.target}°` : 'Target: --°';
    setTile('pump1', d.pumps[0].label, d.pumps[0].on);
    setTile('pump2', d.pumps[1].label, d.pumps[1].on);
    setTile('pump3', d.pumps[2].label, d.pumps[2].on);
    setTile('light', d.light.label, d.light.on);

    if (hasTemp) {
      setPill('Connected', '');
    } else {
      setPill('Syncing…', 'syncing');
    }

    const now = new Date().toLocaleTimeString([], {
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
    });
    document.getElementById('sync-note').innerText = hasTemp
      ? `Updated ${now}`
      : `Waiting for data… (${now})`;
  } catch (e) {
    setPill('Error', 'err');
    showError('NETWORK', e.message || 'Could not reach server');
  } finally {
    if (manual) btn.classList.remove('loading');
  }
}

async function act(cmd, el) {
  if (el) el.classList.add('loading');
  try {
    const r = await fetch('/api/' + cmd, { method: 'POST' });
    const d = await r.json().catch(() => ({}));
    if (!r.ok || d.error) {
      showError(d.code || `HTTP ${r.status}`, d.error || 'Command failed');
      return;
    }
    await new Promise((res) => setTimeout(res, 750));
    await refresh(false);
  } catch (e) {
    showError('NETWORK', e.message || 'Command request failed');
  } finally {
    if (el) el.classList.remove('loading');
  }
}

refresh(false);
startPolling(pollMs);

