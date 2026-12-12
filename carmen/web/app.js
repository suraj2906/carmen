(() => {
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const state = {me: null, range: '7d', status: '', q: '', agent: '', weekOffset: 0};
const STAT = {new: 'New', contacted: 'Contacted', qualifying: 'Qualifying', awaiting_slot: 'Awaiting slot', booked: 'Booked', handoff: 'Needs broker', cold: 'Cold', opted_out: 'Opted out'};
const CHIPS = ['', 'handoff', 'new', 'qualifying', 'awaiting_slot', 'booked', 'cold', 'opted_out'];

async function api(path, opts = {}) {
  const r = await fetch(path, {credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, ...opts});
  if (r.status === 401 && path !== '/auth/login') { const had = state.me; state.me = null; if (had) render(); throw new Error('signed out'); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}
const money = n => { n = Number(n); if (!n) return ''; const c = state.me?.currency || 'AED';
  if (c === 'INR') return n >= 1e7 ? `₹${+(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `₹${+(n / 1e5).toFixed(1)} L` : `₹${n.toLocaleString('en-IN')}`;
  return `${c} ${n.toLocaleString()}`; };
const secs = s => s == null ? '–' : s < 90 ? `${s}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
const tz = () => state.me?.tz || undefined;
const fmtT = iso => iso ? new Date(iso).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', timeZone: tz()}) : '';
const fmtD = iso => iso ? new Date(iso).toLocaleDateString([], {day: 'numeric', month: 'short', timeZone: tz()}) : '';
const ago = iso => { if (!iso) return ''; const m = (Date.now() - new Date(iso)) / 60000;
  return m < 1 ? 'just now' : m < 60 ? `${Math.round(m)}m ago` : m < 1440 ? `${Math.round(m / 60)}h ago` : fmtD(iso); };
const pill = s => `<span class="pill ${esc(s)}">${esc(STAT[s] || s)}</span>`;
const qual = q => [q.bedrooms && `${q.bedrooms} bed`, q.area, q.budget_aed && money(q.budget_aed)].filter(Boolean).map(esc).join(' · ') || '<span class="sub">–</span>';

// ---------- login
function loginView() {
  $('#root').innerHTML = `<div class="login"><form class="dark" id="lf"><h1>Carmen</h1><p class="sub">Your AI lead responder. Sign in to see who she's talking to.</p>
  <label class="lbl">Username</label><input name="u" autocomplete="username" required>
  <label class="lbl">Password</label><input name="p" type="password" autocomplete="current-password" required>
  <div class="err" id="err"></div><button class="btn">Sign in</button></form></div>`;
  $('#lf').onsubmit = async e => { e.preventDefault(); const f = new FormData(e.target);
    try { await api('/auth/login', {method: 'POST', body: JSON.stringify({username: f.get('u'), password: f.get('p')})}); state.me = await api('/me'); location.hash = '#/dashboard'; render(); }
    catch (x) { $('#err').textContent = x.message; } };
}

// ---------- shell
const NAV = [['dashboard', 'Dashboard', '◧'], ['leads', 'Leads', '☰'], ['viewings', 'Viewings', '▦']];
function shell(route, html) {
  const m = state.me;
  $('#root').innerHTML = `<div class="app"><aside class="side"><div class="brand">${esc(m.persona)}</div><nav class="nav">
  ${NAV.map(([k, t, i]) => `<a href="#/${k}" class="${route === k ? 'on' : ''}">${i} ${t}</a>`).join('')}
  ${['Calls', 'Settings', 'Compliance'].map(t => `<a class="soon">${t}<small>soon</small></a>`).join('')}</nav>
  <div class="me dark"><span class="on-badge">ON</span><h2 style="margin:8px 0 2px;font-size:22px">${esc(m.persona)}</h2><div style="color:#a3a3b2">AI lead responder · ${esc(m.agency)}</div>
  <div style="margin-top:8px"><span class="dot"></span>${m.whatsapp_live ? 'WhatsApp live' : 'WhatsApp dry-run'}</div>
  <div style="margin-top:10px;color:#a3a3b2">${esc(m.username)} (${esc(m.role)}) · <a href="#" id="lo" style="color:#fff">Sign out</a></div></div></aside>
  <main class="main"><div class="top"><h1 class="serif" style="margin:0;font-size:30px">${esc(NAV.find(n => n[0] === route)[1])}</h1><span class="grow"></span>
  ${route === 'dashboard' ? `<div class="chips">${[['today', 'Today'], ['7d', '7 days'], ['30d', '30 days']].map(([k, t]) => `<button class="chip ${state.range === k ? 'on' : ''}" data-r="${k}">${t}</button>`).join('')}</div>` : ''}
  <span class="sub">${esc(m.agency)}</span></div><div id="view">${html || '<div class="empty">Loading…</div>'}</div></main></div>`;
  $('#lo').onclick = async e => { e.preventDefault(); await api('/auth/logout', {method: 'POST'}); state.me = null; render(); };
  document.querySelectorAll('[data-r]').forEach(b => b.onclick = () => { state.range = b.dataset.r; render(); });
}

// ---------- dashboard
const BAR = {cash: ['Cash', '#1f9d6b'], mortgage: ['Mortgage', '#2f6bff'], renter: ['Renters', '#8b5cf6'], unknown: ['Not asked yet', '#cbd5e1']};
async function dashboard() {
  shell('dashboard');
  const d = await api('/stats?range=' + state.range);
  const w = d.waiting_on_you, qt = d.buyer_quality, tot = Object.values(qt).reduce((a, b) => a + b, 0);
  const delta = (a, b) => b ? `<span class="${a >= b ? 'up' : 'down'}">${a >= b ? '▲' : '▼'} ${Math.abs(a - b)} vs previous</span>` : '<span class="sub">no previous period</span>';
  const max = Math.max(1, ...Object.values(d.per_day));
  const src = Object.entries(d.sources).sort((a, b) => b[1] - a[1]);
  $('#view').innerHTML = `
  <div class="card wait ${w.length ? '' : 'clear'}" style="margin-bottom:16px"><div class="lbl">Waiting on you <span class="n" style="${w.length ? '' : 'background:#1f9d6b'}">${w.length}</span></div>
  ${w.length ? w.map(x => `<div class="wait-row" data-lead="${x.id}"><b>${esc(x.name)}</b><span class="sub grow" style="flex:1">${esc(x.why || 'Needs a broker')}</span><span class="sub">${esc(x.agent || 'unassigned')} · ${ago(x.since)}</span><span>›</span></div>`).join('')
    : '<p style="margin:8px 0 0">Nothing needs a broker right now. Carmen has it covered.</p>'}</div>
  <div class="grid g2" style="margin-bottom:16px">
   <div class="card"><div class="lbl">Speed to lead · median first reply</div><div class="big">${secs(d.median_first_reply_seconds)}</div>
    <div class="sub">${d.answered_within_60s_pct == null ? 'No replies in this period yet' : `<b class="up">${d.answered_within_60s_pct}%</b> of enquiries answered within 60 seconds`} · ${d.after_hours_leads} arrived after hours</div></div>
   <div class="card"><div class="lbl">Buyer quality · can they actually buy?</div>
    ${tot ? `<div class="qbar">${Object.entries(qt).map(([k, v]) => `<i style="width:${100 * v / tot}%;background:${(BAR[k] || BAR.unknown)[1]}"></i>`).join('')}</div>
    <div class="legend">${Object.entries(qt).map(([k, v]) => `<span><s style="background:${(BAR[k] || BAR.unknown)[1]}"></s>${(BAR[k] || [k])[0]} ${v}</span>`).join('')}</div>` : '<p class="sub">No leads in this period.</p>'}</div></div>
  <div class="grid g3" style="margin-bottom:16px">
   <div class="card"><div class="lbl">New leads</div><div class="mid">${d.new_leads}</div>${delta(d.new_leads, d.new_leads_prev)}</div>
   <div class="card"><div class="lbl">Viewings booked</div><div class="mid">${d.viewings_booked}</div><span class="sub">in this period</span></div>
   <div class="card"><div class="lbl">Handed to a broker</div><div class="mid">${d.handed_to_broker}</div><span class="sub">needed a human</span></div></div>
  <div class="grid g2"><div style="display:grid;gap:16px"><div class="card"><div class="lbl">Leads per day</div>
    <div class="bars">${Object.entries(d.per_day).map(([k, v]) => `<div title="${esc(k)}: ${v}" style="height:${Math.max(3, 100 * v / max)}%"></div>`).join('')}</div></div>
   <div class="card"><div class="lbl">Where leads come from</div>${src.length ? src.map(([k, v]) => `<div style="display:flex;gap:10px;align-items:center;margin-top:8px"><span style="width:110px">${esc(k)}</span><div style="flex:1;background:#eef1f6;border-radius:9px;height:10px"><div style="width:${100 * v / src[0][1]}%;height:10px;border-radius:9px;background:var(--blue)"></div></div><b>${v}</b></div>`).join('') : '<p class="sub">None yet.</p>'}</div></div>
   <div class="card feed"><div class="lbl" style="margin-bottom:6px">Activity</div>${d.activity.length ? d.activity.map(a => `<div class="it" data-lead="${a.lead_id}"><time>${ago(a.ts)}</time><div style="flex:1"><b>${esc(a.name)}</b><div class="sub">${esc(a.what)}</div></div>${pill(a.status)}</div>`).join('') : '<p class="sub">Quiet so far.</p>'}</div></div>`;
  bindLeadClicks();
}

// ---------- leads
async function leads() {
  shell('leads');
  const qs = new URLSearchParams({status: state.status, q: state.q});
  const [rows, c] = await Promise.all([api('/leads?' + qs), api('/leads/counts')]);
  $('#view').innerHTML = `<div class="bar-in"><input type="search" id="q" placeholder="Search name, phone, area, listing" value="${esc(state.q)}"></div>
  <div class="chips" style="margin-bottom:14px">${CHIPS.map(k => `<button class="chip ${k === 'handoff' ? 'red' : ''} ${state.status === k ? 'on' : ''}" data-s="${k}">${k ? STAT[k] : 'All'}<b>${k ? (c[k] || 0) : c.all}</b></button>`).join('')}</div>
  <div class="card" style="padding:6px 10px;overflow:auto">${rows.length ? `<table><thead><tr><th>Lead</th><th class="hm">Source</th><th>Wants</th><th>Status</th><th class="hm">Agent</th><th class="hm">First reply</th><th>Last activity</th></tr></thead><tbody>
  ${rows.map(l => `<tr class="row" data-lead="${l.id}"><td><b>${esc(l.name || 'Unknown')}</b><div class="sub">${esc(l.phone)}</div></td><td class="hm">${esc(l.source)}<div class="sub">${esc(l.listing)}</div></td>
   <td>${esc(l.intent)} · ${qual(l.qualification)}</td><td>${pill(l.status)}</td><td class="hm">${esc(l.agent || '–')}</td><td class="hm">${secs(l.first_reply_seconds)}</td><td>${ago(l.last_activity)}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No leads match.</div>'}</div>`;
  document.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { state.status = b.dataset.s; leads(); });
  let t; $('#q').oninput = e => { clearTimeout(t); t = setTimeout(async () => { state.q = e.target.value; const pos = e.target.selectionStart; await leads(); const i = $('#q'); i.focus(); i.setSelectionRange(pos, pos); }, 350); };
  bindLeadClicks();
}
function bindLeadClicks() { document.querySelectorAll('[data-lead]').forEach(el => el.onclick = () => openLead(el.dataset.lead)); }

async function openLead(id) {
  closeDrawer();
  document.body.insertAdjacentHTML('beforeend', '<div class="scrim" id="sc"></div><div class="drawer" id="dr"><div class="empty">Loading…</div></div>');
  $('#sc').onclick = closeDrawer;
  try {
    const [l, t] = await Promise.all([api('/leads/' + id), api(`/leads/${id}/transcript`)]);
    const msgs = t.messages, handoff = l.status === 'handoff';
    // contact timeline: one tile per (day, channel)
    const tiles = []; msgs.forEach(m => { const k = fmtD(m.ts) + m.channel, last = tiles[tiles.length - 1];
      if (last && last.k === k) last.n++; else tiles.push({k, ch: m.channel, d: fmtD(m.ts), t: fmtT(m.ts), n: 1}); });
    const icon = ch => ch === 'voice' ? '📞 Call' : ch === 'whatsapp' ? '💬 WhatsApp' : '✉️ ' + ch;
    const q = l.qualification, F = {budget_aed: 'Budget', bedrooms: 'Bedrooms', area: 'Area', timeline: 'Timeline', financing: 'Financing'};
    const thread = []; let i = 0;
    while (i < msgs.length) { const m = msgs[i];
      if (m.channel === 'voice') { const grp = []; while (i < msgs.length && msgs[i].channel === 'voice') grp.push(msgs[i++]);
        thread.push(`<details class="msg call" style="max-width:100%"><summary>📞 Call · ${fmtD(grp[0].ts)} ${fmtT(grp[0].ts)} · ${grp.length} turns</summary>${grp.map(g => `<div style="margin-top:6px"><b>${g.dir === 'in' ? 'Caller' : esc(state.me.persona)}:</b> ${esc(g.body)}</div>`).join('')}</details>`); }
      else { thread.push(`<div class="msg ${m.dir}">${esc(m.body)}<small>${m.dir === 'in' ? 'Lead' : esc(state.me.persona)} · ${icon(m.channel)} · ${fmtD(m.ts)} ${fmtT(m.ts)}</small></div>`); i++; } }
    $('#dr').innerHTML = `<div class="dh"><div><h2>${esc(l.name || 'Unknown lead')}</h2><div class="sub">${esc(l.phone)} · ${esc(l.source)} ${l.listing ? '· ' + esc(l.listing) : ''} · ${esc(l.language)}</div></div> ${pill(l.status)}<button class="x" id="cl">✕</button></div>
    <div class="tl">${tiles.length ? tiles.map(x => `<div><b>${icon(x.ch)}</b><span>${x.d} ${x.t} · ${x.n} msg</span></div>`).join('') : '<span class="sub">No contact yet.</span>'}</div>
    <div class="dgrid"><div><div class="card" style="margin-bottom:16px"><div class="lbl" style="margin-bottom:10px">Conversation</div><div class="thread">${thread.join('') || '<span class="sub">No messages yet.</span>'}</div></div></div>
    <div style="display:grid;gap:16px;align-content:start">
     <div class="card brief ${handoff ? 'hand' : ''}"><div class="lbl">${handoff ? 'Handoff brief · needs you' : "Carmen's running brief"}</div><p style="margin:8px 0 0">${esc(l.brief.summary)}</p>
      ${l.brief.handoff_reason ? `<p style="margin:8px 0 0"><b>Why handed over:</b> ${esc(l.brief.handoff_reason)}</p>` : ''}${l.brief.missing.length ? `<p class="miss" style="margin:8px 0 0">Still unknown: ${l.brief.missing.map(m => esc(F[m] || m)).join(', ')}</p>` : ''}</div>
     <div class="card"><div class="lbl" style="margin-bottom:8px">Qualification</div><dl class="kv">${Object.entries(F).map(([k, n]) => `<dt>${n}</dt><dd>${q[k] != null ? esc(k === 'budget_aed' ? money(q[k]) : q[k]) : '<span class="miss">missing</span>'}</dd>`).join('')}</dl></div>
     <div class="card"><div class="lbl" style="margin-bottom:8px">Viewings</div>${l.viewings.length ? l.viewings.map(v => `<div>${fmtD(v.start)} ${fmtT(v.start)} · ${esc(v.agent || 'unassigned')} <span class="pill ${esc(v.status)}">${esc(v.status)}</span></div>`).join('') : '<span class="sub">None booked.</span>'}
      ${l.offered_slots.length ? `<div class="sub" style="margin-top:8px">Offered: ${l.offered_slots.map(s => fmtD(s) + ' ' + fmtT(s)).join(', ')}</div>` : ''}</div>
     <div class="card"><div class="lbl" style="margin-bottom:8px">Audit trail</div>${t.audit.length ? t.audit.map(a => `<div class="aud"><b>${esc(a.event)}</b> ${esc(a.detail)}<br>${fmtD(a.ts)} ${fmtT(a.ts)}</div>`).join('') : '<span class="sub">Nothing logged.</span>'}</div></div></div>`;
    $('#cl').onclick = closeDrawer;
  } catch (e) { $('#dr').innerHTML = `<div class="empty">Could not load: ${esc(e.message)}</div>`; }
}
function closeDrawer() { $('#sc')?.remove(); $('#dr')?.remove(); }

// ---------- viewings
async function viewings() {
  shell('viewings');
  const now = new Date(), mon = new Date(now); mon.setHours(0, 0, 0, 0); mon.setDate(mon.getDate() - ((mon.getDay() + 6) % 7) + 7 * state.weekOffset);
  const end = new Date(mon); end.setDate(end.getDate() + 7);
  const all = await api(`/viewings?frm=${encodeURIComponent(new Date(mon - 864e5).toISOString())}&to=${encodeURIComponent(new Date(+end + 864e5).toISOString())}`);
  const agents = [...new Set(all.map(v => v.agent || ''))];
  const list = all.filter(v => state.agent === '' || v.agent === state.agent);
  const dayKey = d => new Date(d).toLocaleDateString('en-CA', {timeZone: tz()});
  const days = [...Array(7)].map((_, i) => { const d = new Date(mon); d.setDate(d.getDate() + i); return d; });
  const H0 = 8, H1 = 20, hr = iso => +new Date(iso).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', hour12: false, timeZone: tz()}).slice(0, 2);
  const mn = iso => +new Date(iso).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', hour12: false, timeZone: tz()}).slice(3, 5);
  const todayK = dayKey(now), todays = list.filter(v => dayKey(v.start) === todayK);
  let cells = '<div></div>' + days.map(d => `<div class="h ${dayKey(d) === todayK ? 'today' : ''}">${d.toLocaleDateString([], {weekday: 'short', day: 'numeric'})}</div>`).join('');
  for (let h = H0; h < H1; h++) { cells += `<div class="t">${h}:00</div>` + days.map(d => {
    const k = d.toLocaleDateString('en-CA'); const evs = list.filter(v => dayKey(v.start) === k && hr(v.start) === h);
    return `<div class="c">${evs.map(v => `<div class="ev ${esc(v.status)}" data-lead="${v.lead_id}" style="top:${mn(v.start) / 60 * 44}px;height:${Math.max(24, (new Date(v.end) - new Date(v.start)) / 60000 / 60 * 44)}px"><b>${fmtT(v.start)}</b> ${esc(v.lead_name)}</div>`).join('')}</div>`; }).join(''); }
  $('#view').innerHTML = `<div class="top" style="margin-bottom:10px"><div class="chips"><button class="chip ${state.agent === '' ? 'on' : ''}" data-a="">All agents</button>${agents.map(a => `<button class="chip ${state.agent === a ? 'on' : ''}" data-a="${esc(a)}">${esc(a || 'Unassigned')}</button>`).join('')}</div><span class="grow"></span>
  <button class="btn o" id="pw">‹</button><span>${days[0].toLocaleDateString([], {day: 'numeric', month: 'short'})} – ${days[6].toLocaleDateString([], {day: 'numeric', month: 'short'})}</span><button class="btn o" id="nw">›</button><button class="btn o" id="tw">Today</button></div>
  <div class="grid g2" style="grid-template-columns:2.2fr 1fr"><div class="card calw" style="padding:8px">${list.length || true ? `<div class="cal">${cells}</div>` : ''}</div>
  <div class="card today-l"><div class="lbl" style="margin-bottom:6px">Today</div>${todays.length ? todays.map(v => `<div class="it" data-lead="${v.lead_id}"><b style="width:56px">${fmtT(v.start)}</b><div><b>${esc(v.lead_name)}</b><div class="sub">${esc(v.agent || 'unassigned')} ${v.listing ? '· ' + esc(v.listing) : ''}</div></div></div>`).join('') : '<p class="sub">No viewings today.</p>'}</div></div>`;
  document.querySelectorAll('[data-a]').forEach(b => b.onclick = () => { state.agent = b.dataset.a; viewings(); });
  $('#pw').onclick = () => { state.weekOffset--; viewings(); }; $('#nw').onclick = () => { state.weekOffset++; viewings(); }; $('#tw').onclick = () => { state.weekOffset = 0; viewings(); };
  bindLeadClicks();
}

// ---------- router
const ROUTES = {dashboard, leads, viewings};
async function render() {
  closeDrawer();
  if (!state.me) { try { state.me = await api('/me'); } catch { return loginView(); } }
  const r = (location.hash.replace('#/', '') || 'dashboard');
  try { await (ROUTES[r] || dashboard)(); } catch (e) { if (e.message !== 'signed out') $('#view') && ($('#view').innerHTML = `<div class="empty">Something went wrong: ${esc(e.message)}</div>`); }
}
addEventListener('hashchange', render);
render();
})();
