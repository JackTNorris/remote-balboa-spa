import asyncio
import logging
from aiohttp import web
from pybalboa import SpaClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("spa-control")

SPA_IP = "192.168.1.75"  # <-- Replace with your Balboa spa's local IP
POLL_MS = 5000           # 5 seconds between UI refreshes (reads from memory)

spa = SpaClient(SPA_IP)
spa_lock = asyncio.Lock()

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,maximum-scale=1">
<title>Balboa Spa Control</title>
<style>
  :root {{
    --bg: #07131d;
    --card: #0e2233;
    --card-border: #1b3a54;
    --accent: #00d2ff;
    --accent-warm: #ff7b54;
    --text: #eef6fc;
    --muted: #7ea0b8;
    --active-bg: #133b52;
  }}
  * {{ box-sizing: border-box; -webkit-tap-highlight-color: transparent; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: radial-gradient(circle at top, #0d2a40 0%, var(--bg) 65%);
    color: var(--text);
    min-height: 100vh;
    padding: 1.25rem 1rem 2rem;
  }}
  .wrap {{ max-width: 420px; margin: 0 auto; }}
  header {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    margin-bottom: 1.25rem;
  }}
  header h1 {{ font-size: 1.15rem; margin: 0; letter-spacing: 0.5px; font-weight: 600; }}
  .pill {{
    font-size: 0.72rem;
    padding: 0.25rem 0.65rem;
    border-radius: 999px;
    background: rgba(0, 210, 255, 0.12);
    color: var(--accent);
    border: 1px solid rgba(0, 210, 255, 0.3);
  }}
  .pill.err {{
    background: rgba(255, 92, 92, 0.15);
    color: #ff7b7b;
    border-color: rgba(255, 92, 92, 0.35);
  }}
  .thermo-card {{
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 24px;
    padding: 1.5rem 1rem;
    text-align: center;
    margin-bottom: 1rem;
    box-shadow: 0 12px 30px rgba(0, 0, 0, 0.35);
  }}
  .dial {{
    width: 196px;
    height: 196px;
    margin: 0 auto 1.1rem;
    border-radius: 50%;
    background: conic-gradient(from 220deg, #0077b6, #00d2ff, #0b1e2d 75%, #0b1e2d);
    padding: 6px;
    display: flex;
    align-items: center;
    justify-content: center;
    box-shadow: 0 0 28px rgba(0, 210, 255, 0.18);
  }}
  .dial-inner {{
    width: 100%;
    height: 100%;
    border-radius: 50%;
    background: radial-gradient(circle, #112a3e 0%, #091824 100%);
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
  }}
  .temp-label {{ font-size: 0.72rem; color: var(--muted); text-transform: uppercase; letter-spacing: 1px; }}
  .temp-val {{ font-size: 3.1rem; font-weight: 700; line-height: 1.05; margin: 0.15rem 0; }}
  .target-val {{ font-size: 0.9rem; color: var(--accent); font-weight: 500; }}
  .temp-controls {{ display: flex; justify-content: center; gap: 1.5rem; align-items: center; }}
  .circle-btn {{
    width: 54px;
    height: 54px;
    border-radius: 50%;
    border: 1px solid var(--card-border);
    background: #132c40;
    color: var(--text);
    font-size: 1.6rem;
    cursor: pointer;
    transition: transform 0.08s ease, background 0.15s ease;
  }}
  .circle-btn:active {{ transform: scale(0.93); background: var(--active-bg); }}
  .grid {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 0.85rem;
    margin-bottom: 1rem;
  }}
  .tile {{
    background: var(--card);
    border: 1px solid var(--card-border);
    border-radius: 18px;
    padding: 1.1rem 0.9rem;
    text-align: left;
    color: var(--text);
    cursor: pointer;
    transition: all 0.15s ease;
  }}
  .tile:active {{ transform: scale(0.97); }}
  .tile.on {{
    background: var(--active-bg);
    border-color: var(--accent);
    box-shadow: 0 0 18px rgba(0, 210, 255, 0.18);
  }}
  .tile .name {{ font-size: 0.95rem; font-weight: 600; margin-bottom: 0.35rem; }}
  .tile .state {{ font-size: 0.8rem; color: var(--muted); text-transform: uppercase; letter-spacing: 0.6px; }}
  .tile.on .state {{ color: var(--accent); font-weight: 600; }}
  .footer-bar {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 0.78rem;
    color: var(--muted);
    padding: 0 0.25rem;
  }}
  .refresh-btn {{
    background: transparent;
    border: 1px solid var(--card-border);
    color: var(--muted);
    border-radius: 8px;
    padding: 0.3rem 0.65rem;
    font-size: 0.75rem;
    cursor: pointer;
  }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <h1>Balboa Spa</h1>
    <span id="conn" class="pill">Connecting…</span>
  </header>

  <div class="thermo-card">
    <div class="dial">
      <div class="dial-inner">
        <div class="temp-label">Water Temp</div>
        <div class="temp-val" id="water">--°</div>
        <div class="target-val" id="target">Target: --°</div>
      </div>
    </div>
    <div class="temp-controls">
      <button class="circle-btn" onclick="act('temp_down')">−</button>
      <button class="circle-btn" onclick="act('temp_up')">+</button>
    </div>
  </div>

  <div class="grid">
    <button class="tile" id="tile-pump1" onclick="act('pump1')">
      <div class="name">Pump 1</div>
      <div class="state" id="state-pump1">--</div>
    </button>
    <button class="tile" id="tile-pump2" onclick="act('pump2')">
      <div class="name">Pump 2</div>
      <div class="state" id="state-pump2">--</div>
    </button>
    <button class="tile" id="tile-pump3" onclick="act('pump3')">
      <div class="name">Pump 3</div>
      <div class="state" id="state-pump3">--</div>
    </button>
    <button class="tile" id="tile-light" onclick="act('light')">
      <div class="name">Lights</div>
      <div class="state" id="state-light">--</div>
    </button>
  </div>

  <div class="footer-bar">
    <span id="sync-note">Auto-sync: 5s</span>
    <button class="refresh-btn" onclick="refresh()">Refresh</button>
  </div>
</div>

<script>
function setTile(id, label, isOn) {{
  const tile = document.getElementById('tile-' + id);
  const state = document.getElementById('state-' + id);
  state.innerText = label;
  tile.classList.toggle('on', Boolean(isOn));
}}

async function refresh() {{
  const pill = document.getElementById('conn');
  try {{
    const r = await fetch('/api/status');
    const d = await r.json();
    if (!r.ok || d.error) {{
      pill.innerText = 'Offline';
      pill.classList.add('err');
      document.getElementById('sync-note').innerText = d.error || 'Spa unreachable';
      return;
    }}
    pill.innerText = 'Connected';
    pill.classList.remove('err');
    document.getElementById('water').innerText = d.temp !== null ? `${{d.temp}}°` : '--°';
    document.getElementById('target').innerText = d.target !== null ? `Target: ${{d.target}}°` : 'Target: --°';
    setTile('pump1', d.pumps[0].label, d.pumps[0].on);
    setTile('pump2', d.pumps[1].label, d.pumps[1].on);
    setTile('pump3', d.pumps[2].label, d.pumps[2].on);
    setTile('light', d.light.label, d.light.on);
    const now = new Date().toLocaleTimeString([], {{ hour: '2-digit', minute: '2-digit', second: '2-digit' }});
    document.getElementById('sync-note').innerText = `Updated ${{now}}`;
  }} catch (e) {{
    pill.innerText = 'Error';
    pill.classList.add('err');
  }}
}}

async function act(cmd) {{
  try {{
    await fetch('/api/' + cmd, {{ method: 'POST' }});
    setTimeout(refresh, 750);
  }} catch (e) {{
    refresh();
  }}
}}

refresh();
setInterval(() => {{
  if (document.visibilityState === 'visible') {{
    refresh();
  }}
}}, {POLL_MS});
</script>
</body>
</html>"""


async def safe_disconnect():
    try:
        if spa.connected:
            await asyncio.wait_for(spa.disconnect(), timeout=5)
    except Exception:
        pass


async def ensure_connected():
    """Maintain a single persistent TCP connection under a lock."""
    async with spa_lock:
        if spa.connected:
            return
        try:
            logger.info("Connecting to Balboa spa at %s...", SPA_IP)
            await asyncio.wait_for(spa.connect(), timeout=10)
            await asyncio.wait_for(spa.async_configuration_loaded(), timeout=15)
            logger.info("Connected and configuration loaded.")
        except Exception as err:
            logger.warning("Connection failed (%s); closing socket.", err)
            await safe_disconnect()
            raise


def pump_info(idx: int):
    if idx < len(spa.pumps):
        p = spa.pumps[idx]
        name = p.state.name.replace("_", " ").title()
        return {"label": name, "on": p.state.value != 0}
    return {"label": "N/A", "on": False}


async def cycle_pump(idx: int):
    if idx >= len(spa.pumps):
        return
    p = spa.pumps[idx]
    opts = list(p.options)
    if not opts:
        return
    cur_pos = opts.index(p.state) if p.state in opts else 0
    next_state = opts[(cur_pos + 1) % len(opts)]
    await p.set_state(next_state)


async def on_startup(app):
    try:
        await ensure_connected()
    except Exception:
        logger.warning("Spa unreachable at startup; will retry on request.")


async def on_cleanup(app):
    logger.info("Shutting down cleanly; closing spa TCP socket.")
    async with spa_lock:
        await safe_disconnect()


async def index(request):
    return web.Response(text=HTML, content_type="text/html")


async def status(request):
    try:
        await ensure_connected()
        light_on = bool(spa.lights and spa.lights[0].state)
        return web.json_response({
            "temp": spa.temperature,
            "target": spa.target_temperature,
            "pumps": [pump_info(0), pump_info(1), pump_info(2)],
            "light": {"label": "On" if light_on else "Off", "on": light_on},
        })
    except Exception as err:
        return web.json_response({"error": str(err)}, status=503)


async def action(request):
    cmd = request.match_info["cmd"]
    try:
        await ensure_connected()
        async with spa_lock:
            if cmd == "temp_up" and spa.target_temperature is not None:
                await spa.set_temperature(spa.target_temperature + 1)
            elif cmd == "temp_down" and spa.target_temperature is not None:
                await spa.set_temperature(spa.target_temperature - 1)
            elif cmd == "light" and spa.lights:
                await spa.lights[0].set_state(not spa.lights[0].state)
            elif cmd == "pump1":
                await cycle_pump(0)
            elif cmd == "pump2":
                await cycle_pump(1)
            elif cmd == "pump3":
                await cycle_pump(2)
        return web.json_response({"ok": True})
    except Exception as err:
        async with spa_lock:
            await safe_disconnect()
        return web.json_response({"error": str(err)}, status=503)


app = web.Application()
app.on_startup.append(on_startup)
app.on_cleanup.append(on_cleanup)
app.router.add_get("/", index)
app.router.add_get("/api/status", status)
app.router.add_post("/api/{cmd}", action)

if __name__ == "__main__":
    web.run_app(app, host="0.0.0.0", port=8080)

