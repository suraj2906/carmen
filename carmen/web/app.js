(() => {
const $ = (s, el = document) => el.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
let still = false;
const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;
const state = {me: null, range: '7d', status: '', q: '', agent: '', weekOffset: 0};
const STAT = {new: 'New', contacted: 'Contacted', qualifying: 'Qualifying', awaiting_slot: 'Awaiting slot', booked: 'Booked', handoff: 'Needs broker', cold: 'Cold', opted_out: 'Opted out'};
const CHIPS = ['', 'handoff', 'new', 'qualifying', 'awaiting_slot', 'booked', 'cold', 'opted_out'];

// ---------- icons (inline SVG, no emoji)
const P = {
  dashboard: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  leads: '<path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
  revive: '<path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/>',
  calls: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
  viewings: '<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  phone: '<path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"/>',
  chat: '<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6 8.38 8.38 0 0 1 3.8-.9h.5a8.48 8.48 0 0 1 8 8z"/>',
  mail: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="m22 6-10 7L2 6"/>',
  x: '<path d="M18 6 6 18M6 6l12 12"/>', right: '<path d="m9 18 6-6-6-6"/>', left: '<path d="m15 18-6-6 6-6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.35-4.35"/>', out: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
  alert: '<path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0zM12 9v4M12 17h.01"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  check: '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14M22 4 12 14.01l-3-3"/>', clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
};
const ic = (n, c = '') => `<svg class="ic ${c}" viewBox="0 0 24 24" aria-hidden="true">${P[n] || ''}</svg>`;

async function api(path, opts = {}) {
  const r = await fetch(path, {credentials: 'same-origin', headers: {'Content-Type': 'application/json'}, ...opts});
  if (r.status === 401 && path !== '/auth/login') { const had = state.me; state.me = null; if (had) render(); throw new Error('signed out'); }
  if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
  return r.json();
}
const money = n => { n = Number(n); if (!n) return ''; const c = state.me?.currency || 'AED';
  if (c === 'INR') return n >= 1e7 ? `Rs ${+(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `Rs ${+(n / 1e5).toFixed(1)} L` : `Rs ${n.toLocaleString('en-IN')}`;
  return `${c} ${n.toLocaleString()}`; };
const secs = s => s == null ? '-' : s < 90 ? `${s}s` : s < 5400 ? `${Math.round(s / 60)} min` : `${(s / 3600).toFixed(1)} h`;
const tz = () => state.me?.tz || undefined;
const fmtT = iso => iso ? new Date(iso).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit', timeZone: tz()}) : '';
const fmtD = iso => iso ? new Date(iso).toLocaleDateString([], {day: 'numeric', month: 'short', timeZone: tz()}) : '';
const fmtDT = iso => iso ? `${fmtD(iso)}, ${fmtT(iso)}` : '';
const ago = iso => { if (!iso) return ''; const m = (Date.now() - new Date(iso)) / 60000;
  return m < 1 ? 'just now' : m < 60 ? `${Math.round(m)} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : fmtD(iso); };
const pill = s => `<span class="pill ${esc(s)}">${esc(STAT[s] || s)}</span>`;
const COLORS = ['#2f5bea', '#6a4fd1', '#0e7490', '#a15c07', '#1b8758', '#b5348a', '#475467'];
const label = l => l.name || fmtPhone(l.phone);
const fmtPhone = p => { const d = (p || '').replace(/\D/g, ''); return /^(91|971)?0{6,}$/.test(d) ? 'Unknown caller' : p || 'Unknown'; };
const avatar = (l, c = '') => { const n = label(l), h = [...n].reduce((a, ch) => a + ch.charCodeAt(0), 0);
  const inner = l.name && l.name !== 'Test caller' ? esc((l.name.match(/\b\w/g) || ['?']).slice(0, 2).join('').toUpperCase()) : ic('user');
  return `<span class="av ${c}" style="background:${COLORS[h % COLORS.length]}">${inner}</span>`; };
const qual = q => [q.bedrooms && `${q.bedrooms} bed`, q.area, q.budget_aed && money(q.budget_aed)].filter(Boolean).map(esc).join(' &middot; ') || '<span class="sub">Not yet known</span>';
const EVENTS = {sent: 'Message sent', handoff: 'Handed to a broker', booked: 'Viewing booked', inbound_call: 'Inbound call', call_ended: 'Call ended',
  guardrail_blocked: 'Reply blocked by guardrail', opt_out: 'Opted out', anonymous_call: 'Call with hidden number', call_from_opted_out: 'Call from an opted-out number',
  call_from_handoff_lead: 'Caller rang again while waiting for a broker', nudge_deferred: 'Follow-up postponed', nudge_sent: 'Follow-up sent'};
const auditText = a => EVENTS[a.event] || a.event.replace(/_/g, ' ').replace(/^./, c => c.toUpperCase());

// stagger index for bars, rows and call turns, and a short count-up for headline numbers
function polish() {
  document.querySelectorAll('.bars div, tbody tr, .turn').forEach((el, i) => el.style.setProperty('--i', el.matches('.turn') ? i : Math.min(i, 24)));
  if (reduced || still) return;
  document.querySelectorAll('.big, .mid').forEach(el => {
    const m = el.textContent.trim().match(/^(\d+)(.*)$/); if (!m || +m[1] === 0) return;
    const to = +m[1], tail = m[2], t0 = performance.now(), dur = 700;
    const step = t => { const k = Math.min(1, (t - t0) / dur), e = 1 - Math.pow(1 - k, 3); el.textContent = Math.round(to * e) + tail; if (k < 1) requestAnimationFrame(step); };
    el.textContent = '0' + tail; requestAnimationFrame(step);
  });
}

// ---------- login
function loginView() {
  $('#root').innerHTML = `<div class="login"><div class="l-art"><div class="brand"><i></i>Carmen</div>
  <div><h2>Every enquiry answered. Every broker briefed.</h2><p>Carmen replies on WhatsApp and phone, qualifies the lead, books the viewing and tells you who needs a person.</p></div><span class="sub">AI lead responder for property brokers</span></div>
  <div class="l-form"><form id="lf"><h1>Sign in</h1><p class="sub">See who Carmen is talking to right now.</p>
  <label for="lu">Username</label><input id="lu" name="u" autocomplete="username" spellcheck="false" autocapitalize="none" required>
  <label for="lp">Password</label><input id="lp" name="p" type="password" autocomplete="current-password" required>
  <div class="err" id="err" role="alert"></div><button class="btn">Sign in</button></form></div></div>`;
  $('#lf').onsubmit = async e => { e.preventDefault(); const f = new FormData(e.target);
    try { await api('/auth/login', {method: 'POST', body: JSON.stringify({username: f.get('u'), password: f.get('p')})}); state.me = await api('/me'); location.hash = '#/dashboard'; render(); }
    catch (x) { $('#err').textContent = x.message; } };
}

// ---------- shell
const NAV = [['dashboard', 'Dashboard'], ['leads', 'Leads'], ['revive', 'Revive'], ['calls', 'Calls'], ['viewings', 'Viewings']];
function shell(route, html) {
  const m = state.me;
  $('#root').innerHTML = `<a class="skip" href="#view">Skip to content</a><div class="app"><aside class="side"><div class="brand"><i></i>${esc(m.persona)}</div><nav class="nav" aria-label="Main">
  ${NAV.map(([k, t]) => `<a href="#/${k}" class="${route === k ? 'on' : ''}"${route === k ? ' aria-current="page"' : ''}>${ic(k)}<span>${t}</span></a>`).join('')}
  ${['Settings', 'Compliance'].map(t => `<span class="soon" aria-disabled="true">${ic('clock')}<span>${t}</span><small>soon</small></span>`).join('')}</nav>
  <div class="me"><b><span class="dot"></span>${esc(m.persona)} is on</b><div>AI lead responder for ${esc(m.agency)}</div>
  <div>${m.whatsapp_live ? 'WhatsApp live' : 'WhatsApp in dry-run'}</div><div>${esc(m.username)} (${esc(m.role)})</div></div></aside>
  <main class="main"><div class="top"><h1>${esc(NAV.find(n => n[0] === route)[1])}</h1><span class="grow"></span>
  ${route === 'dashboard' ? `<div class="seg" role="group" aria-label="Time range">${[['today', 'Today'], ['7d', '7 days'], ['30d', '30 days']].map(([k, t]) => `<button class="${state.range === k ? 'on' : ''}" data-r="${k}" aria-pressed="${state.range === k}">${t}</button>`).join('')}</div>` : ''}
  <button class="btn o" id="lo">${ic('out', 'sm')}Sign out</button></div><div id="view" tabindex="-1" aria-live="polite">${html || '<div class="skeleton mb"></div><div class="skeleton"></div>'}</div></main></div>`;
  if (still) $('#root').setAttribute('data-still', ''); else $('#root').removeAttribute('data-still');
  $('#lo').onclick = async () => { await api('/auth/logout', {method: 'POST'}); state.me = null; render(); };
  document.querySelectorAll('[data-r]').forEach(b => b.onclick = () => { state.range = b.dataset.r; render(); });
}

// ---------- dashboard
const BAR = {cash: ['Cash', '#2f5bea'], mortgage: ['Mortgage', '#14181f'], renter: ['Renters', '#f2a30c'], unknown: ['Not asked yet', '#d9d9d3']};
async function dashboard() {
  shell('dashboard');
  const d = await api('/stats?range=' + state.range);
  const w = d.waiting_on_you, qt = d.buyer_quality, tot = Object.values(qt).reduce((a, b) => a + b, 0);
  const delta = (a, b) => b ? `<span class="${a >= b ? 'up' : 'down'}">${a >= b ? 'Up' : 'Down'} ${Math.abs(a - b)} on the previous period</span>` : '<span class="sub">No previous period to compare</span>';
  const days = Object.entries(d.per_day), max = Math.max(1, ...days.map(x => x[1]));
  const src = Object.entries(d.sources).sort((a, b) => b[1] - a[1]);
  $('#view').innerHTML = `
  <section class="hero"><div class="hero-main"><div class="lbl">Median first reply</div><div class="big">${secs(d.median_first_reply_seconds)}</div>
    <p>${d.answered_within_60s_pct == null ? 'No replies in this period yet.' : `<b>${d.answered_within_60s_pct}%</b> of enquiries answered within 60 seconds.`} ${d.after_hours_leads} arrived after hours.</p></div>
   <div class="hero-stats"><div><div class="lbl">New leads</div><div class="mid">${d.new_leads}</div>${delta(d.new_leads, d.new_leads_prev)}</div>
    <div><div class="lbl">Viewings booked</div><div class="mid">${d.viewings_booked}</div><span class="sub">in this period</span></div>
    <div><div class="lbl">Handed to a broker</div><div class="mid">${d.handed_to_broker}</div><span class="sub">needed a human</span></div></div></section>
  <div class="cols"><div class="stack">
   <section class="panel need ${w.length ? '' : 'clear'}"><h3>${ic(w.length ? 'alert' : 'check', 'sm')}Needs you${w.length ? `<span class="n">${w.length}</span>` : ''}</h3>
   ${w.length ? w.map(x => `<div class="need-row" data-lead="${x.id}"><b>${esc(x.name)}</b><span class="sub" style="flex:1">${esc(x.why || 'Needs a broker')}</span><span class="sub">${esc(x.agent || 'Unassigned')} &middot; ${ago(x.since)}</span>${ic('right', 'sm')}</div>`).join('')
    : '<p style="margin:0" class="sub">Nothing needs a broker right now. Carmen has it covered.</p>'}</section>
   <section class="panel feed"><h3>Activity</h3>${d.activity.length ? d.activity.map(a => `<div class="it" data-lead="${a.lead_id}"><time>${ago(a.ts)}</time><div><b>${esc(a.name)}</b><div class="sub">${esc(a.what)}</div></div>${pill(a.status)}</div>`).join('') : '<p class="sub">Quiet so far.</p>'}</section></div>
  <div class="stack">
   <section class="panel"><h3>Leads per day</h3><div class="bars">${days.map(([k, v]) => `<div title="${esc(k)}: ${v}" style="height:${Math.max(3, 100 * v / max)}%"></div>`).join('')}</div>
    <div class="axis"><span>${esc(days[0]?.[0] || '')}</span><span>${esc(days[days.length - 1]?.[0] || '')}</span></div></section>
   <section class="panel"><h3>Buyer quality</h3><div class="sub">Can these leads actually buy?</div>
    ${tot ? `<div class="qbar">${Object.entries(qt).map(([k, v]) => `<i style="width:${100 * v / tot}%;background:${(BAR[k] || BAR.unknown)[1]}"></i>`).join('')}</div>
    <div class="legend">${Object.entries(qt).map(([k, v]) => `<span><s style="background:${(BAR[k] || BAR.unknown)[1]}"></s>${(BAR[k] || [k])[0]} ${v}</span>`).join('')}</div>` : '<p class="sub">No leads in this period.</p>'}</section>
   <section class="panel"><h3>Where leads come from</h3>${src.length ? src.map(([k, v]) => `<div class="srcrow"><span>${esc(k)}</span><div class="t"><i style="width:${100 * v / src[0][1]}%"></i></div><b>${v}</b></div>`).join('') : '<p class="sub">None yet.</p>'}</section></div></div>`;
  bindLeadClicks(); polish();
}

// ---------- leads
async function leads() {
  shell('leads');
  const qs = new URLSearchParams({status: state.status, q: state.q});
  const [rows, c] = await Promise.all([api('/leads?' + qs), api('/leads/counts')]);
  $('#view').innerHTML = `<div class="search">${ic('search')}<input type="search" id="q" name="q" aria-label="Search leads" autocomplete="off" spellcheck="false" placeholder="Search name, phone, area or listing…" value="${esc(state.q)}"></div>
  <div class="tabs" role="group" aria-label="Filter by status">${CHIPS.map(k => `<button class="tab ${k === 'handoff' ? 'red' : ''} ${state.status === k ? 'on' : ''}" data-s="${k}" aria-pressed="${state.status === k}">${k ? STAT[k] : 'All'}<b>${k ? (c[k] || 0) : c.all}</b></button>`).join('')}</div>
  <div class="split"><div class="panel listcol">${rows.length ? `<table><thead><tr><th>Lead</th><th class="hm">Source</th><th>Wants</th><th>Status</th><th class="hm">Agent</th><th class="hm">First reply</th><th>Last activity</th></tr></thead><tbody>
  ${rows.map(l => `<tr class="row ${l.status === 'handoff' ? 'hand' : ''} ${String(l.id) === String(state.openId) ? 'sel' : ''}" data-lead="${l.id}" tabindex="0" role="button" aria-label="Open ${esc(label(l))}"><td><div class="who">${avatar(l)}<div><b>${esc(label(l))}</b><small>${esc(l.name ? fmtPhone(l.phone) : '')}</small></div></div></td>
   <td class="hm">${esc(l.source)}<div class="sub">${esc(l.listing)}</div></td><td><span style="text-transform:capitalize">${esc(l.intent)}</span><div class="sub">${qual(l.qualification)}</div></td>
   <td>${pill(l.status)}</td><td class="hm">${esc(l.agent || '-')}</td><td class="hm">${secs(l.first_reply_seconds)}</td><td>${ago(l.last_activity)}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No leads match. Clear the search or pick another status.</div>'}</div>
  <aside class="pane" id="pane" aria-label="Lead details" tabindex="-1"></aside></div>`;
  document.querySelectorAll('[data-s]').forEach(b => b.onclick = () => { state.status = b.dataset.s; still = true; leads(); });
  let t; $('#q').oninput = e => { clearTimeout(t); t = setTimeout(async () => { state.q = e.target.value; still = true; const pos = e.target.selectionStart; await leads(); const i = $('#q'); i.focus(); i.setSelectionRange(pos, pos); }, 350); };
  bindLeadClicks(); polish();
  if (state.openId && wide()) openLead(state.openId, true);
}
const wide = () => matchMedia('(min-width:1200px)').matches;
function bindLeadClicks() { document.querySelectorAll('[data-lead]').forEach(el => { el.onclick = () => openLead(el.dataset.lead); if (!el.matches('button,a')) { if (!el.hasAttribute('tabindex')) { el.tabIndex = 0; el.setAttribute('role', 'button'); } } if (!el.matches('button,a')) el.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); openLead(el.dataset.lead); } }; }); }

// Group messages into touches: a call (voice messages, gap < 30 min) with any WhatsApp message sent within 3 min of it attached,
// and WhatsApp chat runs. Keeps one test call as one card.
function groupTouches(msgs) {
  const out = [];
  msgs.forEach(m => {
    const t = +new Date(m.ts), last = out[out.length - 1];
    if (m.channel === 'voice') {
      if (last && last.kind === 'voice' && t - last.end < 30 * 60000) { last.msgs.push(m); last.end = t; return; }
      out.push({kind: 'voice', msgs: [m], start: t, end: t, sent: []}); return;
    }
    if (last && last.kind === 'voice' && m.dir === 'out' && t - last.end < 3 * 60000) { last.sent.push(m); last.end = Math.max(last.end, t); return; }
    if (last && last.kind === 'chat' && t - last.end < 6 * 3600000) { last.msgs.push(m); last.end = t; return; }
    out.push({kind: 'chat', msgs: [m], start: t, end: t});
  });
  return out;
}

async function openLead(id, restore) {
  const split = $('#view .split'), inPane = !!split && wide();
  if (!restore) opener = document.activeElement;
  let host;
  if (inPane) {
    closeDrawer(true); state.openId = id; split.classList.add('has-pane'); host = $('#pane');
    host.innerHTML = '<div class="skeleton mb"></div><div class="skeleton"></div>';
    document.querySelectorAll('tr.row').forEach(r => { const on = String(r.dataset.lead) === String(id); r.classList.toggle('sel', on); on ? r.setAttribute('aria-current', 'true') : r.removeAttribute('aria-current'); });
  } else {
    closeDrawer(true);
    document.body.insertAdjacentHTML('beforeend', '<div class="scrim" id="sc"></div><div class="drawer" id="dr" role="dialog" aria-modal="true" aria-label="Lead details" tabindex="-1"><div class="skeleton mb"></div><div class="skeleton"></div></div>');
    $('#sc').onclick = () => closeDrawer(); host = $('#dr');
  }
  try {
    const [l, t] = await Promise.all([api('/leads/' + id), api(`/leads/${id}/transcript`)]);
    const handoff = l.status === 'handoff', persona = esc(state.me.persona), q = l.qualification;
    const F = {budget_aed: 'Budget', bedrooms: 'Bedrooms', area: 'Area', timeline: 'Timeline', financing: 'Financing'};
    const touches = groupTouches(t.messages);
    const tiles = touches.map(g => {
      const n = g.msgs.length + (g.sent ? g.sent.length : 0), iso = new Date(g.start).toISOString();
      return g.kind === 'voice' ? `<div class="tile voice"><div class="h"><span class="ico">${ic('phone', 'sm')}</span>Call</div><span>${fmtDT(iso)} &middot; ${g.msgs.length} turns${g.sent.length ? ' + WhatsApp confirmation' : ''}</span></div>`
        : `<div class="tile whatsapp"><div class="h"><span class="ico">${ic('chat', 'sm')}</span>WhatsApp</div><span>${fmtDT(iso)} &middot; ${n} message${n > 1 ? 's' : ''}</span></div>`; });
    const thread = touches.map(g => {
      if (g.kind === 'voice') return `<details class="call" ${touches.length === 1 ? 'open' : ''}><summary><span class="ico">${ic('phone', 'sm')}</span>Phone call<small>${fmtDT(new Date(g.start).toISOString())} &middot; ${g.msgs.length} turns</small></summary>
        <div class="turns">${g.msgs.map(m => `<div class="turn ${m.dir === 'in' ? 'caller' : 'carmen'}"><b>${m.dir === 'in' ? 'Caller' : persona}</b><span>${esc(m.body)}</span></div>`).join('')}</div></details>`
        + g.sent.map(m => `<div class="sent">${ic('chat', 'sm')}Sent on WhatsApp after the call, ${fmtT(m.ts)}</div>`).join('');
      return g.msgs.map(m => `<div class="msg ${m.dir}">${esc(m.body)}<small>${ic('chat', 'sm')}${m.dir === 'in' ? 'Lead' : persona} on WhatsApp &middot; ${fmtDT(m.ts)}</small></div>`).join('');
    }).join('');
    const reason = l.brief.handoff_reason;
    host.innerHTML = `<div class="lp"><div class="lh">${avatar(l, 'lg')}<div style="flex:1;min-width:0"><h2>${esc(label(l))}</h2><div class="sub">${[l.name ? fmtPhone(l.phone) : '', l.source, l.listing].filter(Boolean).map(esc).join(' &middot; ')}</div></div>${pill(l.status)}<button class="ibtn" id="cl" aria-label="Close">${ic('x')}</button></div>
    <section class="brief ${handoff ? 'hand' : ''}"><h3>${handoff ? 'Needs you: handoff brief' : 'Carmen\'s running brief'}</h3><p>${esc(l.brief.summary)}</p>
      ${reason ? `<div class="why">${ic('alert', 'sm')}<div><b>Why Carmen handed over</b><br>${esc(reason)}</div></div>` : ''}
      ${l.brief.missing.length ? `<p class="miss">Still unknown: ${l.brief.missing.map(m => esc(F[m] || m)).join(', ')}</p>` : ''}</section>
    <div class="facts"><div class="fact"><span>Wants to</span><b>${esc(l.intent === 'unknown' ? 'Not known' : l.intent.charAt(0).toUpperCase() + l.intent.slice(1))}</b></div><div class="fact"><span>Budget</span><b>${q.budget_aed ? esc(money(q.budget_aed)) : '-'}</b></div>
     <div class="fact"><span>Area</span><b>${esc(q.area || '-')}</b></div><div class="fact"><span>Agent</span><b>${esc(l.agent || 'Unassigned')}</b></div><div class="fact"><span>First reply</span><b>${secs(l.first_reply_seconds)}</b></div></div>
    <section class="panel"><h3>Conversation</h3>${touches.length > 1 ? `<div class="tl">${tiles.join('')}</div>` : ''}<div class="thread" style="margin-top:10px">${thread || '<span class="sub">No messages yet.</span>'}</div></section>
    <section class="panel"><h3>Qualification</h3><dl class="kv">${Object.entries(F).map(([k, n]) => `<dt>${n}</dt><dd>${q[k] != null ? esc(k === 'budget_aed' ? money(q[k]) : q[k]) : '<span class="miss">Missing</span>'}</dd>`).join('')}</dl></section>
    <section class="panel"><h3>Viewings</h3>${l.viewings.length ? l.viewings.map(v => `<div style="padding:4px 0">${fmtDT(v.start)} &middot; ${esc(v.agent || 'Unassigned')} <span class="pill ${esc(v.status)}">${esc(v.status)}</span></div>`).join('') : '<span class="sub">None booked.</span>'}
      ${l.offered_slots.length ? `<div class="sub" style="margin-top:8px">Offered: ${l.offered_slots.map(fmtDT).join('; ')}</div>` : ''}</section>
    <section class="panel"><h3>Audit trail</h3>${t.audit.length ? t.audit.map(a => `<div class="aud"><time>${fmtDT(a.ts)}</time><div><b>${esc(auditText(a))}</b></div></div>`).join('') : '<span class="sub">Nothing logged.</span>'}</section></div>`;
    $('#cl').onclick = () => closeDrawer(); polish(); host.focus({preventScroll: true});
  } catch (e) { host.innerHTML = `<div class="empty">Could not load this lead: ${esc(e.message)}. Close it and try again.</div>`; }
}
let opener = null;
function closeDrawer(instant) {
  const pane = $('#pane');
  if (pane && pane.innerHTML) { pane.innerHTML = ''; pane.parentElement.classList.remove('has-pane'); state.openId = null;
    document.querySelectorAll('tr.row.sel').forEach(r => { r.classList.remove('sel'); r.removeAttribute('aria-current'); });
    if (instant !== true) { if (opener && document.contains(opener)) opener.focus({preventScroll: true}); opener = null; } return; }
  const sc = $('#sc'), dr = $('#dr'); if (!sc && !dr) return;
  if (instant !== true) { if (opener && document.contains(opener)) opener.focus({preventScroll: true}); opener = null; }
  if (instant === true || reduced) { sc?.remove(); dr?.remove(); return; }
  sc?.classList.add('closing'); dr?.classList.add('closing'); sc?.removeAttribute('id'); dr?.removeAttribute('id');
  setTimeout(() => { document.querySelectorAll('.closing').forEach(e => e.remove()); }, 210);
}

// ---------- revive (Lead Resurrection)
async function revive(msg) {
  shell('revive');
  const d = await api('/revive'), st = d.stats;
  const fact = (k, v) => `<div class="fact"><span>${k}</span><b>${v}</b></div>`;
  const note = d.mode === 'off'
    ? `<div class="rv-note"><b>Preview only.</b> These are the old leads each listing fits. Nothing is sent while sending is off: inviting old leads to new listings is a marketing message, so it needs an approved WhatsApp marketing template and a decision on consent first. Set CARMEN_REVIVE to manual or auto when that is settled.</div>`
    : d.mode === 'manual' ? `<div class="rv-note">Sending is on, by hand: press Invite on a listing to send its matching leads one WhatsApp message.${d.whatsapp_live ? '' : ' WhatsApp is in dry-run, so messages are recorded, not delivered.'}</div>`
    : `<div class="rv-note">Automatic: new listings are matched and invited as they appear in the sheet.${d.whatsapp_live ? '' : ' WhatsApp is in dry-run, so messages are recorded, not delivered.'}</div>`;
  const card = l => `<section class="panel rv-card ${l.available ? '' : 'off'}"><div class="rv-head"><div><h3>${esc(l.title)}${l.is_new ? '<span class="tag">New</span>' : ''}${l.available ? '' : `<span class="tag mute">${esc(l.status)}</span>`}</h3>
      <div class="sub">${esc(l.area)}${l.bedrooms ? ' &middot; ' + (l.bedrooms === 'studio' ? 'Studio' : esc(l.bedrooms) + ' bed') : ''} &middot; ${esc(l.price || 'Price not set')} &middot; ${l.deal === 'rent' ? 'For rent' : 'For sale'} &middot; ${esc(l.ref)}</div></div>
      <div class="rv-count"><b>${l.matches.length}</b><span>${l.matches.length === 1 ? 'lead fits' : 'leads fit'}</span>${l.invited ? `<small>${l.invited} invited</small>` : ''}</div></div>
    ${l.matches.length ? `<ul class="rv-list">${l.matches.map(m => `<li data-lead="${m.lead_id}"><span class="fit" title="Fit ${m.score} of 100"><i style="width:${m.score}%"></i></span><b>${esc(m.name)}</b><span class="sub">${esc(m.why.join(', '))}</span>${pill(m.status)}</li>`).join('')}</ul>` : `<p class="sub">${!l.available ? 'Not available, so nobody is invited.' : l.invited ? 'Everyone who fits has been invited.' : 'No old leads fit this one yet.'}</p>`}
    ${l.held.length ? `<details class="rv-held"><summary>${l.held.length} more fit but are held back</summary>${l.held.map(h => `<div data-lead="${h.lead_id}"><b>${esc(h.name)}</b> <span class="sub">${esc(h.why)}</span></div>`).join('')}</details>` : ''}
    ${d.can_send && l.available && l.matches.length ? `<button class="btn" data-send="${esc(l.ref)}" data-n="${l.matches.length}">Invite ${l.matches.length} ${l.matches.length === 1 ? 'lead' : 'leads'}</button>` : ''}</section>`;
  $('#view').innerHTML = `<div class="facts" style="margin-bottom:14px">${fact('Leads invited, 30 days', st.invited)}${fact('Replied', st.replied)}${fact('Viewings booked', st.booked)}${fact('Reply rate', st.invited ? Math.round(100 * st.replied / st.invited) + '%' : '-')}</div>
  ${msg ? `<div class="rv-note ok" role="status">${esc(msg)}</div>` : ''}${note}
  ${!d.listings_file ? '<div class="empty">No listings sheet yet. Set CARMEN_LISTINGS_FILE to a CSV of your listings (see data/listings.sample.csv).</div>'
    : d.listings.length ? `<div class="rv-grid">${d.listings.map(card).join('')}</div>` : '<div class="empty">The listings sheet is empty.</div>'}`;
  bindLeadClicks();
  document.querySelectorAll('[data-send]').forEach(b => b.onclick = async e => {
    e.stopPropagation();
    if (!confirm(`Send a WhatsApp invitation about ${b.dataset.send} to ${b.dataset.n} old ${b.dataset.n === '1' ? 'lead' : 'leads'}?`)) return;
    b.disabled = true;
    const r = await api(`/revive/${encodeURIComponent(b.dataset.send)}/send`, {method: 'POST', body: '{}'});
    still = true; revive(`Sent ${r.sent}.${r.deferred ? ` ${r.deferred} held for quiet hours or opt-outs.` : ''}`);
  });
}

// ---------- calls
async function calls() {
  shell('calls');
  const [rows, sm] = await Promise.all([api('/calls'), api('/calls/summary')]);
  const ms = v => v == null ? '-' : v < 1000 ? `${v} ms` : `${(v / 1000).toFixed(1)} s`;
  const fact = (k, v) => `<div class="fact"><span>${k}</span><b>${v}</b></div>`;
  $('#view').innerHTML = `<div class="facts" style="margin-bottom:14px">${fact('Calls', sm.calls)}${fact('Median first sound', ms(sm.median_first_sound_ms))}${fact('Slowest 1 in 10', ms(sm.p90_first_sound_ms))}
    ${fact('Turns not understood', sm.misheard_pct == null ? '-' : sm.misheard_pct + '%')}${fact('Booked / handed over', sm.booked + ' / ' + sm.handoff)}${fact('Estimated cost', '$' + sm.cost_est)}</div>
  <div class="panel listcol">${rows.length ? `<table><thead><tr><th>When</th><th>Lead</th><th class="hm">Direction</th><th>Turns</th><th>First sound</th><th class="hm">Not understood</th><th>Outcome</th><th class="hm">Cost</th></tr></thead><tbody>
  ${rows.map(c => `<tr data-lead="${c.lead_id}" tabindex="0" role="button" aria-label="Open ${esc(c.lead_name)}"><td>${fmtDT(c.started_at)}</td><td><b>${esc(c.lead_name)}</b></td><td class="hm">${c.direction === 'out' ? 'Carmen called' : 'Inbound'}</td>
   <td>${c.turns}</td><td>${ms(c.median_first_sound_ms)}</td><td class="hm">${c.misheard}</td><td>${c.outcome ? pill(c.outcome) : '-'}</td><td class="hm">$${(+c.cost_est).toFixed(2)}</td></tr>`).join('')}</tbody></table>`
    : '<p class="sub" style="padding:18px">No calls yet. They appear here after the first phone or browser test call.</p>'}</div>
  <p class="sub" style="margin-top:12px">First sound is the time from the caller stopping to Carmen starting to speak. Cost is an estimate from list prices.</p>`;
  bindLeadClicks();
}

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
  const H0 = 8, H1 = 20, hm = iso => new Date(iso).toLocaleTimeString('en-GB', {hour: '2-digit', minute: '2-digit', hour12: false, timeZone: tz()});
  const hr = iso => +hm(iso).slice(0, 2), mn = iso => +hm(iso).slice(3, 5);
  const todayK = dayKey(now), todays = list.filter(v => dayKey(v.start) === todayK);
  let cells = '<div class="h"></div>' + days.map(d => `<div class="h ${dayKey(d) === todayK ? 'today' : ''}">${d.toLocaleDateString([], {weekday: 'short'})}<small>${d.getDate()}</small></div>`).join('');
  for (let h = H0; h < H1; h++) { cells += `<div class="t">${h > 12 ? h - 12 : h} ${h >= 12 ? 'pm' : 'am'}</div>` + days.map(d => {
    const k = dayKey(d), evs = list.filter(v => dayKey(v.start) === k && hr(v.start) === h);
    return `<div class="c ${k === todayK ? 'today' : ''}">${evs.map(v => `<div class="ev ${esc(v.status)}" data-lead="${v.lead_id}" style="top:${mn(v.start) / 60 * 48}px;height:${Math.max(26, (new Date(v.end) - new Date(v.start)) / 3600000 * 48)}px"><b>${fmtT(v.start)}</b> ${esc(v.lead_name)}</div>`).join('')}</div>`; }).join(''); }
  $('#view').innerHTML = `<div class="top" style="margin-bottom:12px"><div class="chips"><button class="chip ${state.agent === '' ? 'on' : ''}" data-a="">All agents</button>${agents.map(a => `<button class="chip ${state.agent === a ? 'on' : ''}" data-a="${esc(a)}">${esc(a || 'Unassigned')}</button>`).join('')}</div><span class="grow"></span>
  <button class="ibtn" id="pw" aria-label="Previous week">${ic('left', 'sm')}</button><b>${days[0].toLocaleDateString([], {day: 'numeric', month: 'short'})} to ${days[6].toLocaleDateString([], {day: 'numeric', month: 'short'})}</b><button class="ibtn" id="nw" aria-label="Next week">${ic('right', 'sm')}</button><button class="btn o" id="tw">Today</button></div>
  <div class="vgrid"><div class="panel calw"><div class="cal">${cells}</div></div>
  <div class="panel today-l"><h3>Today</h3>${todays.length ? todays.map(v => `<div class="it" data-lead="${v.lead_id}"><b style="width:64px">${fmtT(v.start)}</b><div><b>${esc(v.lead_name)}</b><div class="sub">${esc(v.agent || 'Unassigned')}${v.listing ? ' &middot; ' + esc(v.listing) : ''}</div></div></div>`).join('') : '<p class="sub" style="margin:0">No viewings today.</p>'}</div></div>`;
  document.querySelectorAll('[data-a]').forEach(b => b.onclick = () => { state.agent = b.dataset.a; still = true; viewings(); });
  $('#pw').onclick = () => { state.weekOffset--; still = true; viewings(); }; $('#nw').onclick = () => { state.weekOffset++; still = true; viewings(); }; $('#tw').onclick = () => { state.weekOffset = 0; still = true; viewings(); };
  bindLeadClicks();
}

// ---------- router
const ROUTES = {dashboard, leads, revive, calls, viewings};
async function render() {
  closeDrawer(true); const wasStill = still; still = false;
  if (!state.me) { try { state.me = await api('/me'); } catch { return loginView(); } }
  const r = (location.hash.replace('#/', '') || 'dashboard');
  still = wasStill && r === 'leads'; if (r !== 'leads') state.openId = null;
  try { await (ROUTES[r] || dashboard)(); } catch (e) { if (e.message !== 'signed out') $('#view') && ($('#view').innerHTML = `<div class="empty">Something went wrong: ${esc(e.message)}</div>`); }
}
addEventListener('hashchange', () => { still = false; render(); });
addEventListener('keydown', e => { if (e.key === 'Escape') closeDrawer(); });
render();
})();
