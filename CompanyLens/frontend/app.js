/* CompanyLens: UI powered by asynchronous Fetch requests to FastAPI. */
const API_BASE = '/api';
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g,
  char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));

const perPage = 9;
let page = 1, ready = false, searchTimer, toastTimer;
let selected = new Set(), suggestions = [], suggestionIndex = -1, recoveryActions = [];
let searchController, suggestionController, dialogController;

const money = n => '₹' + Number(n).toLocaleString('en-IN');
const date = s => new Date(s + 'T00:00:00Z').toLocaleDateString('en-IN',
  {day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});

async function fetchJSON(path, params = {}, signal) {
  const url = new URL(API_BASE + path, window.location.origin);
  for (const [key, value] of Object.entries(params)) {
    if (value === null || value === undefined) continue;
    if (Array.isArray(value)) value.forEach(item => url.searchParams.append(key, item));
    else url.searchParams.set(key, value);
  }
  const controller = new AbortController();
  const cancel = () => controller.abort();
  if (signal?.aborted) cancel();
  else signal?.addEventListener('abort', cancel, {once:true});
  let timedOut = false;
  const timeout = setTimeout(() => {timedOut = true; controller.abort();}, 10000);

  try {
    const response = await fetch(url, {
      method: 'GET',
      headers: {'Accept':'application/json'},
      signal: controller.signal,
      cache: 'no-store'
    });
    if (!response.ok) {
      let message = 'Request failed (HTTP ' + response.status + ').';
      try {
        const body = await response.json();
        if (typeof body.detail === 'string') message = body.detail;
        else if (typeof body.detail?.message === 'string') message = body.detail.message;
      } catch { /* Keep the status-based message. */ }
      throw new Error(message);
    }
    return await response.json();
  } catch (error) {
    if (timedOut && !signal?.aborted) throw new Error('The server took too long to respond.');
    if (error instanceof TypeError) throw new Error('Cannot reach CompanyLens. Check your connection and try again.');
    throw error;
  } finally {
    clearTimeout(timeout);
    signal?.removeEventListener('abort', cancel);
  }
}

const statusHTML = s => '<span class="status '+esc(s.toLowerCase().replaceAll(' ','-'))+'">'+esc(s)+'</span>';
const idButton = id => '<button class="copy" data-copy="'+esc(id)+'" aria-label="Copy company number" title="Copy company number">▣</button>';

function matchLabel(match) {
  const former = match.match_type === 'old_name';
  if (match.method === 'exact_number') return 'Exact company number';
  if (match.method === 'exact_name') return former ? 'Exact former name' : 'Exact name';
  if (match.method === 'prefix') return former ? 'Former name · Prefix match' : 'Prefix match';
  if (match.method === 'fuzzy') return (former ? 'Former name · Similar name' : 'Similar name') + ' · ' + match.score + '% similarity';
  return '';
}

function card(match) {
  const r=match.record, id=r.company_number, label=matchLabel(match);
  return '<article class="company"><div class="company-top"><span class="company-icon">'+esc(r.name.split(' ').slice(0,2).map(x=>x[0]).join(''))+'</span>'+statusHTML(r.status)+'</div><div><h3>'+esc(r.name)+'</h3><div class="company-number">'+esc(id)+idButton(id)+'</div>'+
  (label ? '<span class="match">'+esc(label)+'</span>' : '')+
  '<div class="old">'+(r.old_name?'Formerly: <b>'+esc(r.old_name)+'</b>':'Former name not recorded')+'</div></div><div class="company-data"><div><small>State</small><strong>'+esc(r.state)+'</strong></div><div><small>Incorporated</small><strong>'+date(r.incorporated)+'</strong></div><div><small>Paid-up capital</small><strong>'+money(r.paid_up_capital_inr)+'</strong></div></div><div class="actions"><label class="compare-check"><input type="checkbox" data-compare="'+esc(id)+'" '+(selected.has(id)?'checked':'')+'> Compare</label><button class="outline" data-detail="'+esc(id)+'">View details</button></div></article>';
}

function renderPagination(pages) {
  if (pages <= 1) {$('pagination').innerHTML='';return;}
  const nums = [...new Set([1,Math.max(1,page-1),page,Math.min(pages,page+1),pages])].sort((a,b)=>a-b);
  $('pagination').innerHTML = '<button class="page" data-page="'+(page-1)+'" '+(page===1?'disabled':'')+'>Previous</button>'+
    nums.map((n,i)=>(i&&n-nums[i-1]>1?'<span>…</span>':'')+'<button class="page '+(n===page?'current':'')+'" data-page="'+n+'" '+(n===page?'aria-current="page"':'')+'>'+n+'</button>').join('')+
    '<button class="page" data-page="'+(page+1)+'" '+(page===pages?'disabled':'')+'>Next</button>';
}

function renderRecovery(response) {
  const recovery=response.recovery;
  recoveryActions=recovery?.suggestions || [];
  const actionable=new Set(['clear_state','clear_status','clear_filters','try_query','browse_all','check_identifier','check_spelling','search_by_name']);
  $('results').innerHTML='<div class="empty"><div class="empty-symbol">⌕</div><h3>No matching companies</h3><p>'+esc(recovery?.message || 'No records match your search.')+'</p>'+
    recoveryActions.map((action,i)=>actionable.has(action.action)
      ? '<button class="outline" data-recovery="'+i+'">'+esc(action.label)+(action.confidence==='low'?' · '+esc(action.score)+'% similarity':'')+'</button>'
      : '<p>'+esc(action.label)+'</p>').join('')+
    '<button class="outline" data-browse="1">Browse all companies</button></div>';
  $('pagination').innerHTML='';
}

function showError(error, retry) {
  $('resultsMeta').textContent='Unable to load results';
  $('results').innerHTML='<div class="empty"><div class="empty-symbol">!</div><h3>Connection problem</h3><p>'+esc(error.message || 'Unexpected error. Please try again.')+'</p><button class="outline" data-retry="'+retry+'">Retry</button></div>';
  $('pagination').innerHTML='';
}

async function render() {
  clearTimeout(searchTimer);
  if (!ready) return;
  searchController?.abort();
  const controller = new AbortController();
  searchController = controller;
  const q=$('query').value.trim(), state=$('state').value, status=$('status').value, sort=$('sort').value;
  $('clearQuery').hidden=!q;
  $('resultsTitle').textContent=q?'Search results':'Company directory';
  $('resultsMeta').textContent='Searching company records…';
  $('results').setAttribute('aria-busy','true');
  $('notice').hidden=true;
  recoveryActions=[];
  try {
    const response=await fetchJSON('/search',{q,state,status,sort,page,page_size:perPage},controller.signal);
    if (controller.signal.aborted || searchController!==controller) return;
    page=response.page;
    const total=response.total, results=response.results, start=(page-1)*response.page_size;
    $('resultsMeta').textContent=total+' '+(total===1?'company':'companies')+' found'+(total?' · Showing '+(start+1)+'–'+(start+results.length):'')+(q?' for “'+q+'”':'');
    if (total) {
      $('results').innerHTML=results.map(card).join('');
      renderPagination(response.total_pages);
      const best=results[0];
      if(q&&sort==='relevance'&&page===1&&best?.method==='fuzzy') {
        $('notice').hidden=false;
        $('notice').className='notice';
        $('notice').innerHTML='Showing similar names for <b>'+esc(q)+'</b>. Did you mean <button class="text-btn" data-query="'+esc(best.matched_name)+'">'+esc(best.matched_name)+'?</button> Similarity is not proof of identity.';
      }
    } else renderRecovery(response);
    updateTray();
  } catch(error) {
    if (!controller.signal.aborted && searchController===controller) showError(error,'search');
  } finally {
    if (searchController===controller) $('results').setAttribute('aria-busy','false');
  }
}

function closeSuggestions() {
  suggestionController?.abort();
  suggestions=[];
  suggestionIndex=-1;
  $('suggestions').hidden=true;
  $('query').setAttribute('aria-expanded','false');
  $('query').removeAttribute('aria-activedescendant');
}

async function showSuggestions() {
  closeSuggestions();
  const q=$('query').value.trim();
  if(!ready || !q || document.activeElement!==$('query'))return;
  const controller=new AbortController();
  suggestionController=controller;
  try {
    const data=await fetchJSON('/autocomplete',{q,limit:6},controller.signal);
    if(controller.signal.aborted||suggestionController!==controller||$('query').value.trim()!==q||document.activeElement!==$('query'))return;
    suggestions=data.suggestions;
    $('suggestions').innerHTML=suggestions.map((s,i)=>'<button type="button" role="option" id="suggestion-'+i+'" aria-selected="false" data-suggest="'+i+'">'+esc(s.name)+'<small>'+esc(s.method==='fuzzy'?'Similar name · '+s.score+'% similarity':s.company_count+' '+(s.company_count===1?'company':'companies'))+'</small></button>').join('');
    $('suggestions').hidden=!suggestions.length;
    $('query').setAttribute('aria-expanded',String(!!suggestions.length));
  } catch(error) {
    if(!controller.signal.aborted&&suggestionController===controller) closeSuggestions();
  }
}

function setQuery(q) {
  clearTimeout(searchTimer);
  $('query').value=q;
  page=1;
  closeSuggestions();
  render();
}

function resetFilters() {
  $('state').value='';
  $('status').value='';
  page=1;
  render();
}

function applyRecovery(index) {
  const action=recoveryActions[index];
  if(!action)return;
  if(Object.hasOwn(action,'state'))$('state').value=action.state??'';
  if(Object.hasOwn(action,'status'))$('status').value=action.status??'';
  if(Object.hasOwn(action,'query'))return setQuery(action.query);
  if(['clear_state','clear_status','clear_filters'].includes(action.action)){
    page=1;render();return;
  }
  $('query').focus();
  $('query').select();
}

function toast(text) {
  $('toast').textContent=text;
  $('toast').hidden=false;
  clearTimeout(toastTimer);
  toastTimer=setTimeout(()=>$('toast').hidden=true,2600);
}

function updateTray() {
  $('compareTray').hidden=selected.size===0;
  $('compareLabel').textContent=selected.size+' selected';
  $('navCount').textContent=selected.size;
  $('openCompare').disabled=selected.size<2;
}

function showDialog(html) {
  $('dialogBody').innerHTML='<div class="modal">'+html+'</div>';
  if(!$('detailDialog').open)$('detailDialog').showModal();
}
const closeButton='<button class="icon-btn" aria-label="Close dialog" data-close="1">×</button>';

async function dialogRequest(title,path,params,renderContent) {
  dialogController?.abort();
  const controller=new AbortController();
  dialogController=controller;
  showDialog('<div class="modal-head"><h2>'+esc(title)+'</h2>'+closeButton+'</div><p role="status">Loading…</p>');
  try{
    const data=await fetchJSON(path,params,controller.signal);
    if(controller.signal.aborted||dialogController!==controller||!$('detailDialog').open)return;
    showDialog(renderContent(data));
  }catch(error){
    if(!controller.signal.aborted&&dialogController===controller&&$('detailDialog').open)
      showDialog('<div class="modal-head"><h2>'+esc(title)+'</h2>'+closeButton+'</div><p>'+esc(error.message)+'</p>');
  }
}

function detail(id) {
  return dialogRequest('Company details','/company/'+encodeURIComponent(id),{},r=>
    '<div class="modal-head"><div><h2>'+esc(r.name)+'</h2><p>'+esc(id)+' '+idButton(id)+'</p></div>'+closeButton+'</div><div class="detail-grid">'+
    [['Company status',statusHTML(r.status)],['State',esc(r.state)],['Incorporated',date(r.incorporated)],['Paid-up capital',money(r.paid_up_capital_inr)],['Historical name',esc(r.old_name||'Not recorded')],['Company number',esc(id)]]
    .map(([k,v])=>'<div><small>'+k+'</small><strong>'+v+'</strong></div>').join('')+
    '</div><p><label class="compare-check"><input type="checkbox" data-compare="'+esc(id)+'" '+(selected.has(id)?'checked':'')+'> Add to comparison</label></p>');
}

function compare() {
  if(selected.size<2){toast('Select at least two companies to compare.');return;}
  const ids=[...selected];
  return dialogRequest('Compare companies','/compare',{numbers:ids},data=>{
    const cs=data.companies;
    const rows=[['Company number',r=>esc(r.company_number)+idButton(r.company_number)],['Status',r=>statusHTML(r.status)],['State',r=>esc(r.state)],['Incorporated',r=>date(r.incorporated)],['Paid-up capital',r=>money(r.paid_up_capital_inr)],['Former name',r=>esc(r.old_name||'Not recorded')]];
    return '<div class="modal-head"><div><h2>Compare companies</h2><p>Compare the distinguishing details of your selected records.</p></div>'+closeButton+'</div><div class="scroll-table"><table><thead><tr><th>Attribute</th>'+cs.map(r=>'<th>'+esc(r.name)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(([label,fn])=>'<tr><td>'+label+'</td>'+cs.map(r=>'<td>'+fn(r)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
  });
}

$('query').maxLength=160;
$('searchForm').addEventListener('submit',e=>{
  e.preventDefault();
  setQuery(suggestionIndex>=0&&suggestions[suggestionIndex]?suggestions[suggestionIndex].name:$('query').value);
});
$('query').addEventListener('input',()=>{
  clearTimeout(searchTimer);
  searchController?.abort();
  closeSuggestions();
  page=1;
  $('clearQuery').hidden=!$('query').value;
  $('resultsMeta').textContent='Searching company records…';
  searchTimer=setTimeout(()=>{render();showSuggestions();},220);
});
$('query').addEventListener('focus',showSuggestions);
$('query').addEventListener('keydown',e=>{
  if(e.key==='Escape'){closeSuggestions();return;}
  if(!suggestions.length||$('suggestions').hidden)return;
  if(e.key==='ArrowDown'||e.key==='ArrowUp'){
    e.preventDefault();
    suggestionIndex=suggestionIndex<0?(e.key==='ArrowDown'?0:suggestions.length-1):(suggestionIndex+(e.key==='ArrowDown'?1:-1)+suggestions.length)%suggestions.length;
    [...$('suggestions').children].forEach((x,i)=>x.setAttribute('aria-selected',String(i===suggestionIndex)));
    $('query').setAttribute('aria-activedescendant','suggestion-'+suggestionIndex);
  }
});
document.addEventListener('click',e=>{
  const b=e.target.closest('button');
  if(!e.target.closest('.search-wrap'))closeSuggestions();
  if(!b)return;
  if(b.dataset.suggest!==undefined){const s=suggestions[Number(b.dataset.suggest)];if(s)setQuery(s.name);}
  if(b.dataset.query!==undefined)setQuery(b.dataset.query);
  if(b.dataset.recovery!==undefined)applyRecovery(Number(b.dataset.recovery));
  if(b.dataset.browse){$('state').value='';$('status').value='';setQuery('');}
  if(b.dataset.retry==='search')render();
  if(b.dataset.retry==='init')initialize();
  if(b.dataset.page&&!b.disabled){page=Number(b.dataset.page);render();$('resultsTitle').scrollIntoView({behavior:'smooth',block:'start'});}
  if(b.dataset.detail)detail(b.dataset.detail);
  if(b.dataset.close)$('detailDialog').close();
  if(b.dataset.copy){
    if(navigator.clipboard)navigator.clipboard.writeText(b.dataset.copy).then(()=>toast('Company number copied')).catch(()=>toast('Unable to copy. Select the number manually.'));
    else toast('Clipboard unavailable. Select the number manually.');
  }
});
document.addEventListener('change',e=>{
  if(e.target.dataset.compare!==undefined){
    const id=e.target.dataset.compare;
    if(e.target.checked&&selected.size>=3){e.target.checked=false;toast('You can compare up to three companies.');return;}
    e.target.checked?selected.add(id):selected.delete(id);
    document.querySelectorAll('[data-compare]').forEach(x=>x.checked=selected.has(x.dataset.compare));
    updateTray();
  }
});
for(const key of ['state','status','sort'])$(key).addEventListener('change',()=>{page=1;render();});
$('reset').onclick=resetFilters;
$('clearQuery').onclick=()=>{setQuery('');$('query').focus();};
$('navSearch').onclick=()=>{$('query').focus();window.scrollTo({top:0,behavior:'smooth'});};
$('navCompare').onclick=compare;
$('openCompare').onclick=compare;
$('clearCompare').onclick=()=>{selected.clear();document.querySelectorAll('[data-compare]').forEach(x=>x.checked=false);updateTray();};
$('detailDialog').addEventListener('click',e=>{if(e.target===$('detailDialog'))$('detailDialog').close();});
$('detailDialog').addEventListener('close',()=>dialogController?.abort());

function setView(v) {
  $('results').classList.toggle('list-mode',v==='list');
  for(const [id,on] of [['gridBtn',v==='grid'],['listBtn',v==='list']]){
    $(id).classList.toggle('selected',on);
    $(id).setAttribute('aria-pressed',String(on));
  }
}
$('gridBtn').onclick=()=>setView('grid');
$('listBtn').onclick=()=>setView('list');

async function initialize() {
  $('resultsMeta').textContent='Connecting to company registry…';
  try {
    const [stats,options]=await Promise.all([fetchJSON('/stats'),fetchJSON('/filters')]);
    for(const [id,values] of [['state',options.states],['status',options.statuses]]){
      const control=$(id), previous=control.value;
      control.replaceChildren(new Option(id==='state'?'All states':'All statuses',''),...values.map(v=>new Option(v,v)));
      if(values.includes(previous))control.value=previous;
    }
    $('totalStat').textContent=stats.total;
    $('activeStat').textContent=stats.active;
    $('stateStat').textContent=stats.states;
    $('historyStat').textContent=stats.historical_names;
    ready=true;
    await render();
  } catch(error) {
    ready=false;
    showError(error,'init');
  }
}
initialize();
