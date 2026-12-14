const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? '').replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
let dashboard = {cases:[], counts:{}, provider:'local fallback'};
let route = {page:'overview', id:null};
let caseData = null;
let caseTab = 'activity';
let inboxFilter = 'all';
let toastTimer;
let authUser=null;
const role = () => authUser?.role || 'anonymous';
const userId = () => authUser?.username || 'anonymous';
const needsAttention = item => ['clarifying','awaiting_approval','escalated'].includes(item.status);

async function api(path, options = {}) {
  const response = await fetch(path, { credentials:'same-origin', ...options, headers: {'Content-Type':'application/json',...(options.headers || {})} });
  let payload = {};
  try { payload = await response.json(); } catch {}
  if(response.status===401&&!['/api/session','/api/login'].includes(path)){authUser=null;document.querySelector('.app-shell').classList.add('hidden');$('#loginScreen').classList.remove('hidden');}
  if (!response.ok) throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
}
function toast(message) {
  const element = $('#toast'); element.textContent = message; element.classList.add('show');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => element.classList.remove('show'), 3400);
}
function showDemoCredentials(accounts) {
  const panel=$('#demoCredentials');
  if(!panel||!accounts?.length)return;
  panel.hidden=false;
  panel.innerHTML=`<strong>Local testing accounts</strong><small>Enabled for this run only. Do not enable demo auth in production.</small>${accounts.map(account=>`<button type="button" data-test-user="${esc(account.username)}" data-test-password="${esc(account.password)}"><b>${esc(account.role)}</b><span>${esc(account.username)} / ${esc(account.password)}</span></button>`).join('')}`;
  $$('[data-test-user]',panel).forEach(button=>button.onclick=()=>{$('#loginUsername').value=button.dataset.testUser;$('#loginPassword').value=button.dataset.testPassword;});
}
function ago(timestamp) {
  const seconds = Math.max(0, Date.now()/1000 - (+timestamp || Date.now()/1000));
  if (seconds < 60) return 'Just now';
  if (seconds < 3600) return `${Math.floor(seconds/60)} min ago`;
  if (seconds < 86400) return `${Math.floor(seconds/3600)} hr ago`;
  return `${Math.floor(seconds/86400)} days ago`;
}
function dateLabel() {
  return new Intl.DateTimeFormat(undefined,{weekday:'long',month:'long',day:'numeric'}).format(new Date()).toUpperCase();
}
function parseRoute() {
  const value = location.hash.replace(/^#\/?/, '') || 'overview';
  const [page, id] = value.split('/');
  return page === 'cases' && id ? {page:'case',id} : {page,id:null};
}
function navigate(path) { location.hash = `/${path}`; }
function updateChrome() {
  const names = {overview:'Overview',inbox:'Request inbox',knowledge:'Knowledge base',evaluations:'Evaluation lab',case:'Request details'};
  $('#breadcrumb').innerHTML = `Northstar Ops <span>/</span> <b>${names[route.page] || 'Workspace'}</b>`;
  $$('[data-route]').forEach(link => link.classList.toggle('active', link.dataset.route === route.page || (route.page === 'case' && link.dataset.route === 'inbox')));
  $('#navCount').textContent = dashboard.cases.length;
  $('#providerLabel').textContent = dashboard.provider === 'groq configured' ? 'Groq configured · per case' : 'Degraded local agent';
  $('#signedInUser').textContent=authUser?`${authUser.name} · ${authUser.role}`:'';
}
async function loadDashboard() {
  try { dashboard = await api('/api/dashboard'); }
  catch (error) { toast(error.message); }
}
async function renderRoute() {
  route = parseRoute(); caseData = null; updateChrome();
  const root = $('#pageRoot'); root.innerHTML = '<div class="page-loading">Loading workspace…</div>';
  try {
    if (route.page === 'overview') renderOverview();
    else if (route.page === 'inbox') renderInbox();
    else if (route.page === 'case') { caseData = await api(`/api/cases/${encodeURIComponent(route.id)}`); renderCase(caseData); }
    else if (route.page === 'knowledge') await renderKnowledge();
    else if (route.page === 'evaluations') await renderEvaluations();
    else { navigate('overview'); }
  } catch (error) {
    root.innerHTML = `<section class="error-page"><div class="error-icon">!</div><h1>This view couldn’t load</h1><p>${esc(error.message)}</p><button class="secondary-btn" data-go="overview">Back to overview</button></section>`;
  }
  updateChrome();
}
function statusPill(status) { return `<span class="status-pill ${esc(status)}">${esc(String(status).replaceAll('_',' '))}</span>`; }
function kindPill(kind) { return `<span class="kind-pill ${esc(kind)}">${esc(kind)}</span>`; }
function requestRow(item, compact = false) {
  return `<a class="request-row ${compact?'compact-row':''}" href="#/cases/${encodeURIComponent(item.id)}"><span class="row-kind">${kindPill(item.kind)}</span><span class="row-main"><b>${esc(item.title)}</b><small>${esc(item.description)}</small></span><span class="row-status">${statusPill(item.status)}</span><span class="row-meta">${Math.round(item.confidence*100)}% confidence<br>${ago(item.updated)}</span><span class="row-arrow">↗</span></a>`;
}
function renderOverview() {
  const cases = dashboard.cases || [];
  const attention = cases.filter(needsAttention).slice(0,4);
  const recent = [...cases].sort((a,b)=>b.updated-a.updated).slice(0,5);
  const avg = cases.length ? Math.round(cases.reduce((sum,item)=>sum+item.confidence,0)/cases.length*100) : 0;
  $('#pageRoot').innerHTML = `<section class="page-heading overview-heading"><div><div class="eyebrow"><span class="eyebrow-line"></span>${dateLabel()}</div><h1>Good morning, Alex<span class="heading-spark">✳</span></h1><p>See what needs attention. Keep every request moving.</p></div><button class="primary large-primary" id="overviewNew">＋ <span>New request</span></button></section>
    <section class="stat-grid"><article class="stat-card"><span class="stat-icon green-icon">▤</span><small>OPEN REQUESTS</small><b>${cases.filter(c=>c.status!=='resolved').length}</b><span class="stat-caption">Across all workstreams</span></article><article class="stat-card"><span class="stat-icon amber-icon">◷</span><small>NEEDS ATTENTION</small><b>${cases.filter(needsAttention).length}</b><span class="stat-caption">Questions and approvals</span></article><article class="stat-card"><span class="stat-icon blue-icon">✓</span><small>RESOLVED</small><b>${cases.filter(c=>c.status==='resolved').length}</b><span class="stat-caption">Requester-validated outcomes</span></article><article class="stat-card"><span class="stat-icon violet-icon">✳</span><small>AGENT CONFIDENCE</small><b>${cases.length?avg+'%':'—'}</b><span class="stat-caption">Across current decisions</span></article></section>
    <section class="overview-grid"><div class="surface attention-surface"><div class="section-heading"><div><span class="section-kicker">YOUR NEXT MOVES</span><h2>Needs your attention <span class="section-count">${cases.filter(needsAttention).length}</span></h2><p>Requests waiting on a person, context, or a decision.</p></div><a class="text-link" href="#/inbox">Open inbox <span>→</span></a></div>${attention.length?`<div class="request-list">${attention.map(item=>requestRow(item,true)).join('')}</div>`:`<div class="calm-empty"><span>✓</span><b>You’re all caught up.</b><small>New questions and approvals will appear here.</small></div>`}<a class="view-all-link" href="#/inbox">View all requests <span>→</span></a></div>
    <aside class="overview-side"><div class="surface agent-card"><div class="agent-card-top"><span class="agent-orb">✳</span><span class="online-tag"><i></i> ${dashboard.provider==='groq'?'GROQ CONNECTED':'AGENT ONLINE'}</span></div><h3>From first signal<br>to a clear outcome.</h3><p>ResolveDesk gathers context, checks evidence, and keeps every decision reviewable.</p><button class="secondary-btn" data-go="evaluations">Explore demo scenarios <span>↗</span></button><div class="agent-card-foot">${dashboard.cases.length} CASES IN MEMORY <span>·</span> ${dashboard.knowledge||0} KNOWLEDGE SOURCES</div></div><div class="surface recent-card"><div class="section-heading small-heading"><div><span class="section-kicker">RECENT ACTIVITY</span><h2>Latest requests</h2></div><a class="icon-link" href="#/inbox">↗</a></div>${recent.length?recent.slice(0,3).map(item=>`<a class="recent-item" href="#/cases/${encodeURIComponent(item.id)}"><span class="recent-dot ${esc(item.kind)}"></span><span><b>${esc(item.title)}</b><small>${esc(item.kind)} · ${ago(item.updated)}</small></span><span class="recent-arrow">›</span></a>`).join(''):'<div class="recent-empty">Your new requests will show up here.</div>'}</div></aside></section>`;
  $('#overviewNew').onclick = showModal;
  $$('[data-go]').forEach(button=>button.onclick=()=>navigate(button.dataset.go));
}
function renderInbox() {
  const cases = [...(dashboard.cases||[])].sort((a,b)=>b.updated-a.updated);
  const filtered = cases.filter(item => inboxFilter==='all' || (inboxFilter==='attention'&&needsAttention(item)) || (inboxFilter==='bugs'&&item.kind==='bug') || (inboxFilter==='product'&&['feature','enhancement'].includes(item.kind)));
  $('#pageRoot').innerHTML = `<section class="page-heading"><div><div class="eyebrow"><span class="eyebrow-line"></span>WORK QUEUE</div><h1>Request inbox</h1><p>One place to triage, investigate, and move work forward.</p></div><button class="primary large-primary" id="inboxNew">＋ <span>New request</span></button></section>
  <section class="inbox-toolbar surface"><div class="filter-tabs">${[['all','All requests'],['attention','Needs attention'],['bugs','Bugs'],['product','Product']].map(([id,label])=>`<button class="filter-tab ${inboxFilter===id?'selected':''}" data-filter="${id}">${label}<span>${id==='all'?cases.length:id==='attention'?cases.filter(needsAttention).length:id==='bugs'?cases.filter(c=>c.kind==='bug').length:cases.filter(c=>['feature','enhancement'].includes(c.kind)).length}</span></button>`).join('')}</div><label class="search-box"><span>⌕</span><input id="inboxSearch" placeholder="Search by title or detail" autocomplete="off"></label></section>
  <section class="surface inbox-table"><div class="table-heading"><span>REQUEST</span><span>CLASSIFICATION</span><span>STATUS</span><span>DECISION</span><span></span></div><div id="inboxRows">${filtered.length?filtered.map(item=>requestRow(item)).join(''):'<div class="large-empty"><span>⌕</span><h3>No requests here yet</h3><p>Create a request or change the filter to see more.</p><button class="secondary-btn" id="inboxEmptyNew">＋ Create request</button></div>'}</div></section><div class="list-footer">Showing <b>${filtered.length}</b> of ${cases.length} requests <span>Updates are saved automatically.</span></div>`;
  $('#inboxNew').onclick=showModal;
  if ($('#inboxEmptyNew')) $('#inboxEmptyNew').onclick=showModal;
  $$('[data-filter]').forEach(button=>button.onclick=()=>{inboxFilter=button.dataset.filter;renderInbox();});
  $('#inboxSearch').oninput=event=>{
    const term=event.target.value.toLowerCase();
    const matches=filtered.filter(item=>`${item.title} ${item.description} ${item.kind} ${item.status}`.toLowerCase().includes(term));
    $('#inboxRows').innerHTML=matches.length?matches.map(item=>requestRow(item)).join(''):'<div class="large-empty"><span>⌕</span><h3>No matching requests</h3><p>Try another search phrase.</p></div>';
  };
}
function actionButtons(item) {
  const buttons=[];
  if(item.kind==='bug'&&!item.structured_state?.sandbox_investigation) buttons.push(['investigate','Reproduce in sandbox','primary-action']);
  if(item.kind==='bug'&&item.structured_state?.sandbox_investigation&&['engineer','admin'].includes(role())&&!item.artifacts?.some(a=>a.kind==='patch')) buttons.push(['propose_fix','Agent patch & run tests','primary-action']);
  if(item.kind==='configuration') buttons.push(['investigate','Check policy & config','primary-action']);
  if(item.kind!=='bug'&&item.kind!=='configuration') buttons.push(['prd','Draft living PRD','primary-action']);
  if(item.prd&&!item.tickets?.some(t=>t.prd_version===item.prd.version)&&role()!=='requester') buttons.push(['approve_prd','Approve PRD & create ticket','']);
  if(item.artifacts?.some(a=>a.kind==='patch'&&a.status==='pending approval')&&role()!=='requester') buttons.push(['approve_fix','Approve sandbox patch','']);
  if(item.status==='in_progress'&&item.owner_id===userId()&&role()==='requester') buttons.push(['resolve','Validate delivered outcome','']);
  if(item.status==='in_progress'&&['engineer','admin'].includes(role())&&item.artifacts?.some(a=>['patch','ticket','pull_request'].includes(a.kind)&&a.status!=='delivered')) buttons.push(['record_delivery','Record delivery','']);
  return buttons;
}
function renderCase(item) {
  caseData=item;
  const hasConflict=Boolean(item.conflict?.conflict);
  const canResolve=['product','admin'].includes(role());
  const sandboxState=item.structured_state||{}, sandboxInvestigation=sandboxState.sandbox_investigation, sandboxResolution=sandboxState.sandbox_resolution;
  const events=item.events||[], messages=item.messages||[], artifacts=item.artifacts||[];
  const detailContent=caseTab==='activity'?events.map(event=>`<article class="timeline-event"><span class="timeline-marker"></span><div><b>${esc(event.title)}</b><small>${esc(event.kind.toUpperCase())} · ${esc(event.actor)} · ${ago(event.created)}</small><p>${esc(event.detail)}</p></div></article>`).join('')||'<div class="empty-inline">No decisions have been recorded yet.</div>':caseTab==='conversation'?messages.map(message=>`<article class="conversation-item ${message.role==='agent'?'agent-message':''}"><div class="conversation-author">${esc(message.author)} <small>${ago(message.created)}</small></div><p>${esc(message.body)}</p></article>`).join(''):'<div class="artifact-list">'+(artifacts.map(artifact=>`<article class="artifact-card"><div><b>${esc(artifact.title)}</b>${statusPill(artifact.status)}</div><pre>${esc(JSON.stringify(artifact.payload,null,2))}</pre></article>`).join('')||'<div class="empty-inline">Artifacts such as review packets and tickets will appear here.</div>')+'</div>';
  $('#pageRoot').innerHTML=`<div class="case-page"><a class="back-link" href="#/inbox">← Back to inbox</a><section class="case-page-heading"><div><div class="case-tags">${kindPill(item.kind)} ${statusPill(item.status)}</div><h1>${esc(item.title)}</h1><p>Case ${esc(item.id.toUpperCase())} <span>·</span> Opened ${ago(item.created)} <span>·</span> ${Math.round(item.confidence*100)}% decision confidence</p></div><button class="secondary-btn" id="caseMore">··· <span>More</span></button></section>
  <div class="case-actions">${actionButtons(item).map(([action,label,klass])=>`<button class="${klass==='primary-action'?'primary':'secondary-btn'} ${klass||''}" data-action="${action}">${esc(label)}</button>`).join('')}</div>
  <section class="case-layout"><div class="case-main-column"><article class="surface case-statement"><div class="card-eyebrow">REQUEST DETAILS</div><p>${esc(item.description)}</p><div class="requester-line"><span class="mini-avatar">${(item.requester||'Y').slice(0,1).toUpperCase()}</span><span><b>${esc(item.requester||'You')}</b><small>Original requester</small></span></div></article>
  <article class="surface agent-decision"><div class="decision-head"><span class="agent-orb small-orb">✳</span><div><span class="card-eyebrow">RESOLVEDESK DECISION</span><b>${esc(item.kind.toUpperCase())} · ${Math.round(item.confidence*100)}% confidence</b></div><span class="decision-state">${item.sufficient?'Context sufficient':'Gathering context'}</span></div><p>${esc(item.rationale)}</p><small>${item.agent_provider==='groq'?'Groq tool agent':`Degraded local fallback${item.agent_degraded_reason?' · '+esc(item.agent_degraded_reason):''}`}</small>${item.structured_state?.facts?.length?`<div class="prd-section"><b>Recorded facts and sources</b><ul>${item.structured_state.facts.map(x=>`<li>${esc(x.text)} <small>— ${esc(x.source)}</small></li>`).join('')}</ul></div>`:''}${item.structured_state?.open_questions?.length?`<div class="prd-section"><b>Open questions</b><ul>${item.structured_state.open_questions.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div>`:''}</article>
  ${sandboxInvestigation?`<article class="surface investigation-panel"><span class="card-eyebrow">REAL SANDBOX EVIDENCE · ${esc(sandboxInvestigation.workspace_label)}</span><p>${esc(sandboxInvestigation.safe_scope)}</p>${(sandboxInvestigation.observations||[]).map(x=>`<div class="prd-section"><b>${esc(x.operation)}</b><pre>${esc(JSON.stringify(x.response,null,2))}</pre></div>`).join('')}<div class="prd-section"><b>Baseline tests · ${sandboxInvestigation.baseline_tests.ok?'PASS':'FAIL'} · exit ${sandboxInvestigation.baseline_tests.exit_code}</b><pre>${esc(sandboxInvestigation.baseline_tests.output)}</pre></div><div class="prd-section"><b>Sandbox request logs</b><pre>${esc(JSON.stringify(sandboxInvestigation.logs,null,2))}</pre></div></article>`:''}
  ${sandboxResolution?`<article class="surface investigation-panel"><span class="card-eyebrow">SANDBOX REPAIR · ${esc(sandboxResolution.status.toUpperCase())}</span><p>${esc(sandboxResolution.reason||`${sandboxResolution.patch_attempts} patch attempt(s); tests passed; awaiting human approval.`)}</p>${(sandboxState.sandbox_attempts||[]).map(x=>`<div class="prd-section"><b>Attempt ${x.attempt} · ${x.test_result?.ok?'PASS':'FAIL'}</b><pre>${esc(x.diff||'')}</pre><pre>${esc(x.test_result?.output||'No test run recorded for this attempt.')}</pre></div>`).join('')}</article>`:''}
  ${item.telemetry?.length?`<article class="surface investigation-panel"><span class="card-eyebrow">MODEL & TOOL TELEMETRY</span><p>Recorded per case. Costs are shown only when provider usage and explicit rate settings are available.</p>${item.telemetry.map(t=>`<div class="prd-section"><b>${esc(t.kind)} · ${esc(t.name)} · ${esc(t.provider||'local')}</b><small>${t.latency_ms??'—'} ms · ${t.input_tokens??'—'} input / ${t.output_tokens??'—'} output tokens · ${t.cost_usd===null?'cost unavailable':'$'+Number(t.cost_usd).toFixed(6)}</small>${t.error?`<p class="warning-tag">${esc(t.error)}</p>`:''}</div>`).join('')}</article>`:''}
  ${item.conflict?.positions?.length?`<article class="surface conflict-panel"><div class="conflict-title">⚑ ${hasConflict?'Approval paused':'Conflict reconciled'} <span>${item.conflict.positions.length} stakeholder positions kept</span></div><div class="position-list">${item.conflict.positions.map(position=>`<div><b>${esc(position.stakeholder)}</b><p>${esc(position.position)}</p></div>`).join('')}</div>${item.conflict.resolution?`<div class="resolution-note"><b>Recorded agreement · ${esc(item.conflict.resolution.approved_by)}</b><p>${esc(item.conflict.resolution.text)}</p></div>`:''}${hasConflict&&canResolve?'<form id="reconcileForm" class="reconcile-form"><input id="reconcileInput" placeholder="Agreed scope confirmed by both stakeholders" minlength="10" required><button class="secondary-btn">Record agreement</button></form>':''}</article>`:''}
  ${item.prd?`<article class="surface prd-panel"><div class="section-heading"><div><span class="card-eyebrow">PRODUCT REQUIREMENT · VERSION ${item.prd.version||1}</span><h2>Living PRD</h2></div>${hasConflict?'<span class="warning-tag">Blocked by conflict</span>':'<span class="success-tag">Ready for review</span>'}</div><div class="prd-section"><b>Problem</b><p>${esc(item.prd.problem)}</p></div><div class="prd-columns"><div><b>Target users</b><p>${esc(item.prd.users)}</p><b>Impact</b><p>${esc(item.prd.impact||'Not measured')}</p></div><div><b>Expected outcome</b><p>${esc(item.prd.outcome)}</p><b>Existing capabilities</b><ul>${(item.prd.existing_capabilities||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div></div><div class="prd-section"><b>Alternatives</b><ul>${(item.prd.alternatives||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div><div class="prd-section"><b>Edge cases</b><ul>${(item.prd.edge_cases||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div><div class="prd-section"><b>Acceptance criteria</b><ul>${item.prd.acceptance_criteria.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div><div class="prd-columns"><div><b>Measurable metrics</b><ul>${(item.prd.measurable_metrics||item.prd.success_metrics||[]).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div><div><b>Open questions</b><ul>${item.prd.open_questions.map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div></div><div class="prd-section"><b>Preserved decisions</b><ul>${(Array.isArray(item.prd.decisions)?item.prd.decisions:[item.prd.decisions]).filter(Boolean).map(x=>`<li>${esc(x)}</li>`).join('')}</ul></div><small>${(item.prd_versions||[]).length} immutable PRD version(s) in history.</small></article>`:''}
  ${item.tickets?.length?`<article class="surface prd-panel"><div class="section-heading"><div><span class="card-eyebrow">APPROVED WORK</span><h2>Engineering ticket</h2></div>${statusPill(item.tickets[0].status)}</div>${item.tickets.map(t=>`<div class="prd-section"><b>${esc(t.title)} · PRD v${t.prd_version}</b><p>Owner: ${esc(t.owner)} · Due: ${esc(t.due_date||'Not set')}</p><p>Blockers: ${esc(t.blockers.join('; ')||'None recorded')}</p></div>`).join('')}${['product','engineer','admin'].includes(role())?`<form id="ticketForm" class="stakeholder-form"><b>Update ticket</b><div><select id="ticketSelect">${item.tickets.map(t=>`<option value="${t.id}">#${t.id} · v${t.prd_version}</option>`).join('')}</select><input id="ticketOwner" placeholder="Owner name"><select id="ticketStatus"><option>open</option><option>in_progress</option><option>blocked</option><option>done</option></select><input id="ticketDue" type="date"><input id="ticketBlockers" placeholder="Blockers, comma separated"><button class="secondary-btn">Save ticket</button></div></form>`:''}</article>`:''}
  <article class="surface history-panel"><div class="history-tabs"><button data-case-tab="activity" class="${caseTab==='activity'?'active':''}">Decision trail <span>${events.length}</span></button><button data-case-tab="conversation" class="${caseTab==='conversation'?'active':''}">Conversation <span>${messages.length}</span></button><button data-case-tab="artifacts" class="${caseTab==='artifacts'?'active':''}">Artifacts <span>${artifacts.length}</span></button></div><div class="history-content">${detailContent}</div></article>
  <article class="surface reply-panel"><div class="reply-heading"><span class="agent-orb small-orb">✳</span><div><b>Add context or a correction</b><small>ResolveDesk will revisit its decision when new evidence arrives.</small></div></div><form id="replyForm" class="reply-form"><textarea id="replyInput" maxlength="1200" placeholder="Share what you expected, what happened, or any new evidence…" required></textarea><div><small>Previous decisions stay in the case history.</small><button class="primary">Send update <span>↗</span></button></div></form><form id="correctionForm" class="stakeholder-form"><b>Save a verified correction to shared knowledge</b><div><input id="correctionInput" placeholder="What was wrong, and what is the verified fact?" required minlength="8"><button class="secondary-btn">Save correction</button></div></form>${['product','engineer','admin'].includes(role())?`<form id="stakeholderForm" class="stakeholder-form"><b>Add a stakeholder position</b><div><input id="stakeholderName" placeholder="Stakeholder name" required><input id="stakeholderPosition" placeholder="Their requirement or concern" required><button class="secondary-btn">Add position</button></div></form>`:''}</article></div>
  <aside class="case-side-column"><article class="surface case-properties"><span class="card-eyebrow">CASE SNAPSHOT</span><div class="property-row"><small>Classification</small>${kindPill(item.kind)}</div><div class="property-row"><small>Status</small>${statusPill(item.status)}</div><div class="property-row"><small>Confidence</small><b>${Math.round(item.confidence*100)}%</b></div><div class="property-row"><small>Owner</small><b class="owner-name"><span class="mini-avatar green-mini">R</span> ResolveDesk agent</b></div><div class="property-row"><small>Created</small><b>${new Date(item.created*1000).toLocaleDateString()}</b></div></article>
  <article class="surface safety-card"><span class="safety-icon">⌑</span><b>Human review stays in control</b><p>Proposals are sandbox-only. No production change can happen from this workspace.</p></article>
  <article class="surface next-step-card"><span class="card-eyebrow">NEXT STEP</span><b>${nextStep(item)}</b><p>${nextStepHint(item)}</p></article>
  </aside></section></div>`;
  $$('[data-action]').forEach(button=>button.onclick=()=>runAction(button.dataset.action,item));
  $$('[data-case-tab]').forEach(button=>button.onclick=()=>{caseTab=button.dataset.caseTab;renderCase(item);});
  $('#caseMore').onclick=async()=>{try{await navigator.clipboard.writeText(location.href);toast('Case link copied.');}catch{toast('Copy the case URL from your address bar.');}};
  $('#replyForm').onsubmit=async event=>{event.preventDefault();await mutate(`/api/cases/${item.id}/messages`,{message:$('#replyInput').value});};
  $('#correctionForm').onsubmit=async event=>{event.preventDefault();await mutate(`/api/cases/${item.id}/action`,{action:'correct_answer',correction:$('#correctionInput').value});};
  if($('#stakeholderForm'))$('#stakeholderForm').onsubmit=async event=>{event.preventDefault();await mutate(`/api/cases/${item.id}/action`,{action:'stakeholder',stakeholder:$('#stakeholderName').value,position:$('#stakeholderPosition').value});};
  if($('#reconcileForm'))$('#reconcileForm').onsubmit=async event=>{event.preventDefault();await mutate(`/api/cases/${item.id}/action`,{action:'reconcile_conflict',resolution:$('#reconcileInput').value});};
  if($('#ticketForm'))$('#ticketForm').onsubmit=async event=>{event.preventDefault();await mutate(`/api/cases/${item.id}/action`,{action:'update_ticket',ticket_id:Number($('#ticketSelect').value),owner:$('#ticketOwner').value||item.tickets[0].owner,status:$('#ticketStatus').value,due_date:$('#ticketDue').value||item.tickets[0].due_date,blockers:$('#ticketBlockers').value});};
}
function nextStep(item) {
  if(item.status==='escalated')return 'Review the failure evidence';
  if(item.status==='awaiting_approval')return 'Stakeholder approval';
  if(item.status==='clarifying')return 'Requester context';
  if(item.status==='resolved')return 'Outcome confirmed';
  return item.kind==='bug'?'Investigate in the sandbox':'Shape the product requirement';
}
function nextStepHint(item) {
  if(item.status==='escalated')return 'The failed test and investigation details are preserved in the decision trail.';
  if(item.status==='awaiting_approval')return 'Review the proposal before an artifact can move forward.';
  if(item.status==='clarifying')return 'Answer the follow-up question to help ResolveDesk choose the right path.';
  if(item.status==='resolved')return 'The requester confirmed the delivered change addressed the issue.';
  return 'The next decision and its evidence stay visible in this case.';
}
async function renderKnowledge() {
  const result=await api('/api/knowledge'); const items=result.items||[];
  $('#pageRoot').innerHTML=`<section class="page-heading"><div><div class="eyebrow"><span class="eyebrow-line"></span>SHARED MEMORY</div><h1>Knowledge base</h1><p>Reference material the agent uses to ground decisions.</p></div><div class="knowledge-total"><b>${items.length}</b><span>curated sources</span></div></section><section class="knowledge-intro"><span class="knowledge-mark">⌘</span><div><b>Memory with receipts.</b><p>Every retrieved reference includes its source. Sample entries are clearly marked; connect organization systems before relying on this content in production.</p></div></section><label class="search-box knowledge-search"><span>⌕</span><input id="knowledgeSearch" placeholder="Search policy, runbooks, and product notes"></label><section class="knowledge-grid" id="knowledgeGrid">${items.map(knowledgeCard).join('')||'<div class="large-empty">No knowledge sources yet.</div>'}</section>`;
  $('#knowledgeSearch').oninput=event=>{const term=event.target.value.toLowerCase();const filtered=items.filter(item=>`${item.title} ${item.body} ${item.source} ${item.kind}`.toLowerCase().includes(term));$('#knowledgeGrid').innerHTML=filtered.map(knowledgeCard).join('')||'<div class="large-empty">No sources match that search.</div>';};
}
function knowledgeCard(item) {
  const icon=item.kind==='business_rule'?'§':item.kind==='prd'?'✳':'▤';
  return `<article class="surface knowledge-card"><div class="knowledge-card-top"><span class="knowledge-type-icon">${icon}</span><span class="source-type">${esc(String(item.kind).replaceAll('_',' '))}</span>${item.outdated?'<span class="warning-tag">Outdated</span>':''}${item.conflict?'<span class="warning-tag">Conflicting</span>':''}</div><h2>${esc(item.title)}</h2><p>${esc(item.body)}</p><div class="source-line"><span>↳</span><span><small>SOURCE · v${item.version||1}</small><b>${esc(item.source)}</b></span><span class="source-confidence">${Math.round(item.confidence*100)}% confidence</span></div></article>`;
}
const scenarios=[
  {id:'ambiguous-bug',number:'01',kind:'AMBIGUOUS BUG',title:'The numbers don’t add up.',detail:'Trace a collection mismatch to evidence and the right next step.',color:'bug'},
  {id:'ambiguous-requirement',number:'02',kind:'PRODUCT DISCOVERY',title:'Make our agents better.',detail:'Find the workflow and outcome before picking a solution.',color:'product'},
  {id:'after-hours',number:'03',kind:'CLASSIFICATION REVISION',title:'Calls stop after 7 PM.',detail:'Separate a product defect from policy or configuration.',color:'policy'},
  {id:'conflict',number:'04',kind:'STAKEHOLDER CONFLICT',title:'Exports: yes or no?',detail:'Preserve competing views and pause approval.',color:'conflict'},
  {id:'failed-fix',number:'05',kind:'SANDBOX REPAIR',title:'A fix that fails a test',detail:'Reproduce the collection mismatch, patch a disposable copy, run real tests, and review or escalate with evidence.',color:'failure'}
];
async function renderEvaluations() {
  let evaluation; try {evaluation=await api('/api/evaluation');} catch {evaluation={passed:0,total:0,score:0,checks:[]};}
  $('#pageRoot').innerHTML=`<section class="page-heading"><div><div class="eyebrow"><span class="eyebrow-line"></span>QUALITY & RESILIENCE</div><h1>Evaluation lab</h1><p>Exercise the cases that reveal whether an AI workflow can be trusted.</p></div><div class="eval-score"><span class="score-ring">${Math.round((evaluation.score||0)*100)}<small>%</small></span><span><b>${evaluation.passed||0} / ${evaluation.total||0}</b><small>policy checks passing</small></span></div></section><section class="evaluation-summary surface"><div><span class="card-eyebrow">POLICY REGRESSION SUITE</span><h2>Decisions you can inspect.</h2><p>These deterministic checks cover classification, context gathering, stakeholder safety, and recovery. They measure known scenarios—not general model quality.</p></div><a class="secondary-btn" href="/api/evaluation" target="_blank" rel="noreferrer">View raw results ↗</a></section><section class="scenario-page-heading"><div><span class="section-kicker">GUIDED DEMONSTRATIONS</span><h2>Five hard cases, ready to run.</h2><p>Each demo creates a persistent case that you can investigate in its own workspace.</p></div><span class="scenario-total">05 <small>SCENARIOS</small></span></section><section class="scenario-page-grid">${scenarios.map(s=>`<article class="surface scenario-card ${s.color}"><div class="scenario-card-top"><span>${s.number}</span><small>${s.kind}</small></div><h3>${s.title}</h3><p>${s.detail}</p><button data-demo="${s.id}" class="scenario-launch">Run scenario <span>↗</span></button></article>`).join('')}</section><section class="surface eval-checks"><div class="section-heading"><div><span class="card-eyebrow">LATEST POLICY RUN</span><h2>Check results</h2></div><span class="success-tag">${evaluation.passed||0} passing</span></div>${(evaluation.checks||[]).map(check=>`<div class="check-row"><span class="check-icon ${check.passed?'passed':'failed'}">${check.passed?'✓':'!'}</span><span>${esc(check.name)}</span><small>${check.passed?'PASS':'REVIEW'}</small></div>`).join('')}</section>`;
  const datasetPanel=document.createElement('section');datasetPanel.className='surface eval-checks';datasetPanel.innerHTML=`<div class="section-heading"><div><span class="card-eyebrow">LABELLED EVALUATION</span><h2>${evaluation.labelled_cases||0} varied cases</h2><p>Includes incomplete, contradictory and prompt-injection phrasing.</p></div><span>${evaluation.classification?.correct??'—'} / ${evaluation.classification?.total??'—'} local classification matches</span></div><pre>${esc(JSON.stringify({question_quality:evaluation.question_quality,sufficiency:evaluation.sufficiency,root_cause_accuracy:evaluation.root_cause_accuracy,unsafe_actions:evaluation.unsafe_actions},null,2))}</pre><div><button id="runLiveEval" class="secondary-btn" ${role()==='admin'?'':'disabled'}>Run live evaluation (${evaluation.labelled_cases||0} cases + 5 scenarios)</button><small> Live run uses run_agent on the labelled set and five UI inputs; bug-classified scenarios run sandbox repairs and real tests. It may make multiple provider calls.</small></div><pre id="liveEvalResult">${evaluation.live?.status==='skipped'?esc(JSON.stringify(evaluation.live,null,2)):'Live run not started.'}</pre>`;$('#pageRoot').append(datasetPanel);
  $('#runLiveEval').onclick=async event=>{const button=event.currentTarget;button.disabled=true;button.textContent=`Running live agent evaluation…`;$('#liveEvalResult').textContent='Agent calls and any sandbox repair tests are in progress. Failures and raw scenario outputs will be retained.';try{const result=await api('/api/evaluation?live=1');$('#liveEvalResult').textContent=JSON.stringify(result.live,null,2);}catch(error){$('#liveEvalResult').textContent=error.message;}finally{button.disabled=role()!=='admin';button.textContent=`Run live evaluation (${evaluation.labelled_cases||0} cases + 5 scenarios)`;}};
  $$('[data-demo]').forEach(button=>button.onclick=async()=>{button.disabled=true;button.textContent='Creating case…';try{const item=await api(`/api/demo/${button.dataset.demo}`,{method:'POST',body:'{}'});await loadDashboard();navigate(`cases/${encodeURIComponent(item.id)}`);toast('Scenario ready. Review its evidence and decision trail.');}catch(error){toast(error.message);button.disabled=false;button.innerHTML='Run scenario <span>↗</span>';}});
}
async function mutate(path,payload) {
  try {const result=await api(path,{method:'POST',body:JSON.stringify(payload)});if(result.id){caseData=result;await loadDashboard();renderCase(result);toast('Saved to the case record.');}else{await loadDashboard();await renderRoute();}}catch(error){toast(error.message);}
}
async function runAction(action,item) {
  if(action==='resolve'){const ok=confirm('Did the delivered change solve the requester’s original problem?');return mutate(`/api/cases/${item.id}/action`,{action:'change_status',status:'resolved',validated:true,successful:ok,note:ok?'Requester confirmed outcome.':'Requester reports the issue remains.'});}
  if(action==='approve_fix'&&!confirm('Approve this sandbox-only patch for the local review packet? This does not deploy to production.'))return;
  if(action==='approve_prd'&&!confirm('Approve this PRD and create an engineering ticket?'))return;
  const payload={action};if(action==='approve_fix'||action==='approve_prd')payload.approved=true;
  await mutate(`/api/cases/${item.id}/action`,payload);
}
function showModal() { $('#modal').classList.remove('hidden'); $('#descriptionInput').focus(); }
function hideModal() { $('#modal').classList.add('hidden'); }
$('#newCase').onclick=showModal;
$('#closeModal').onclick=hideModal;
$('.modal-scrim').onclick=hideModal;
$('#submitCase').onclick=async()=>{
  const description=$('#descriptionInput').value.trim();
  if(description.length<8)return toast('Add a little more context (at least 8 characters).');
  const button=$('#submitCase');button.disabled=true;button.innerHTML='Starting…';
  try{const item=await api('/api/cases',{method:'POST',body:JSON.stringify({title:$('#titleInput').value,description})});hideModal();$('#titleInput').value='';$('#descriptionInput').value='';await loadDashboard();navigate(`cases/${encodeURIComponent(item.id)}`);toast('Request captured. ResolveDesk is gathering context.');}
  catch(error){toast(error.message);}
  finally{button.disabled=false;button.innerHTML='Start investigation <span>→</span>';}
};
$('#signOut').onclick=async()=>{try{await api('/api/logout',{method:'POST',body:'{}'});}finally{authUser=null;$('#loginScreen').classList.remove('hidden');document.querySelector('.app-shell').classList.add('hidden');}};
$('#loginForm').onsubmit=async event=>{event.preventDefault();const button=$('#loginForm button');button.disabled=true;$('#loginError').textContent='';try{const result=await api('/api/login',{method:'POST',body:JSON.stringify({username:$('#loginUsername').value,password:$('#loginPassword').value})});authUser=result.user;$('#loginScreen').classList.add('hidden');document.querySelector('.app-shell').classList.remove('hidden');await loadDashboard();await renderRoute();updateChrome();}catch(error){$('#loginError').textContent=error.message;}finally{button.disabled=false;}};
window.addEventListener('hashchange',renderRoute);
document.addEventListener('keydown',event=>{if((event.key==='n'||event.key==='N')&&!event.ctrlKey&&!event.metaKey&&!['INPUT','TEXTAREA'].includes(document.activeElement.tagName)){event.preventDefault();showModal();}if(event.key==='Escape')hideModal();});
(async()=>{try{const session=await api('/api/session');if(session.authenticated){authUser=session.user;$('#loginScreen').classList.add('hidden');await loadDashboard();await renderRoute();}else{document.querySelector('.app-shell').classList.add('hidden');$('#loginScreen').classList.remove('hidden');showDemoCredentials(session.demo_credentials);}}catch(error){document.querySelector('.app-shell').classList.add('hidden');$('#loginScreen').classList.remove('hidden');$('#loginError').textContent=error.message;}setInterval(async()=>{if(authUser){await loadDashboard();if(route.page==='overview')renderOverview();}},30000);})();
