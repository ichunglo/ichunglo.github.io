(()=>{
  const root=document.getElementById('unified-landscape');
  if(!root)return;
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const number=value=>Number(value||0).toLocaleString();
  const url=value=>/^https:\/\//i.test(value||'')?esc(value):'';
  const label=t=>t.gene||t.name;
  const classLabel=value=>value==='Other / unclear'?'Other target classes':value==='Protein family / complex'?'Target groups':value;
  fetch(root.dataset.source || '/data/generated/unified-drug-target-landscape-2015-2026.json').then(r=>{
    if(!r.ok)throw new Error(`HTTP ${r.status}`);return r.json();
  }).then(data=>{
    const drugs=data.drugs.filter(d=>d.website_included);
    const targetMap=new Map(data.targets.map(t=>[t.id,t]));
    const categories=[...new Set(data.targets.map(t=>t.class))].sort((a,b)=>classLabel(a).localeCompare(classLabel(b)));
    let selected='';
    root.innerHTML=`<div class="ul-summary" id="ul-summary"></div>
      <div class="ul-controls"><label>Search targets or drugs<input id="ul-search" type="search" placeholder="For example, PD-1 or osimertinib"></label>
      <label>Target class<select id="ul-class"><option value="">All target classes</option>${categories.map(c=>`<option value="${esc(c)}">${esc(classLabel(c))}</option>`).join('')}</select></label>
      <label>Show targets<select id="ul-limit"><option value="10">Top 10</option><option value="20" selected>Top 20</option><option value="50">Top 50</option><option value="99999">All targets</option></select></label></div>
      <section class="ul-card"><h2>Most investigated targets</h2><p>Distinct drugs in qualifying clinical studies, 2015–2026. FDA-approved drugs can have been approved in any year through 2026; the two counts overlap and may include different drugs.</p><div id="ul-trial-chart"></div></section>
      <section class="ul-card"><h2>Targets with the most FDA-approved drugs</h2><p>Distinct drugs in this dataset with a recorded FDA approval in any year through 2026, including approvals later withdrawn. Select a target to explore its drugs.</p><div id="ul-fda-chart"></div></section>
      <section class="ul-card"><h2>FDA approvals by year</h2><p>Drugs in this dataset with a recorded FDA approval by year. These are drug counts, not a count of every FDA-approved product. Data for 2026 are through December 29.</p><div id="ul-year-chart"></div></section>
      <section class="ul-card" id="ul-detail" aria-live="polite"><h2>Explore a target</h2><p>Select a target from either ranking to see its drugs.</p></section>`;
    const search=root.querySelector('#ul-search'), category=root.querySelector('#ul-class'), limit=root.querySelector('#ul-limit');
    const summary=root.querySelector('#ul-summary'), trial=root.querySelector('#ul-trial-chart'), fda=root.querySelector('#ul-fda-chart'), year=root.querySelector('#ul-year-chart'), detail=root.querySelector('#ul-detail');
    function matchingDrugs(){
      const query=search.value.trim().toLocaleLowerCase();
      const aliases={'pd-1':'pdcd1','pd1':'pdcd1','pd-l1':'cd274','pdl1':'cd274','her2':'erbb2'};
      const targetQuery=aliases[query]||query;
      const ids=new Set(data.targets.filter(t=>!category.value||t.class===category.value).map(t=>t.id));
      if(!query)return drugs.filter(d=>ids.has(d.target.id));
      const matchingTargets=new Set(data.targets.filter(t=>[t.gene,t.name].some(v=>String(v||'').toLocaleLowerCase().includes(targetQuery))).map(t=>t.id));
      return drugs.filter(d=>ids.has(d.target.id)&&(matchingTargets.has(d.target.id)||[d.name,d.generic,...d.brands,...(d.unified_sources?.additional_historical_alias_candidates||[]).map(x=>x.name)].some(v=>String(v||'').toLocaleLowerCase().includes(query))));
    }
    function aggregate(records){
      const groups=new Map();
      for(const d of records){
        if(!groups.has(d.target.id))groups.set(d.target.id,{target:targetMap.get(d.target.id),drugs:[],trial:0,fda:0});
        const g=groups.get(d.target.id);g.drugs.push(d);g.trial+=Number(Boolean(d.has_trial));g.fda+=Number(Boolean(d.has_fda && d.first_fda_year<=data.meta.end));
      }
      return [...groups.values()].filter(g=>g.target);
    }
    function bars(groups,kind){
      const count=g=>kind==='trial'?g.trial:g.fda;
      const sorted=groups.filter(g=>count(g)>0).sort((a,b)=>count(b)-count(a)||label(a.target).localeCompare(label(b.target))).slice(0,Number(limit.value));
      const max=Math.max(1,...sorted.map(count));
      if(!sorted.length)return '<p class="ul-empty">No matching records.</p>';
      return `<div class="ul-bar-list">${sorted.map(g=>{const value=count(g),ratio=value/max,shade=Math.round(82-ratio*48);return `<button type="button" class="ul-bar" data-target="${esc(g.target.id)}" aria-label="${esc(label(g.target))}: ${value} ${kind==='trial'?'drugs in studies':'drugs with FDA approval'}"><span class="ul-target">${esc(label(g.target))}</span><span class="ul-track"><span class="ul-fill" style="width:${(100*ratio).toFixed(1)}%;background:hsl(199 65% ${shade}%)"></span></span><strong>${number(value)}</strong>${kind==='trial'?`<small>FDA approved, any year: ${number(g.fda)}</small>`:''}</button>`}).join('')}</div>`;
    }
    function renderYears(records){
      const counts=Array.from({length:12},(_,i)=>({year:2015+i,count:0}));
      for(const d of records){if(d.has_fda_window&&d.first_fda_year>=2015&&d.first_fda_year<=2026)counts[d.first_fda_year-2015].count++}
      const max=Math.max(1,...counts.map(x=>x.count));
      return `<div class="ul-year-scroll"><div class="ul-years" role="img" aria-label="${esc(counts.map(x=>`${x.year}: ${x.count}`).join(', '))}">${counts.map(x=>`<div class="ul-year"><strong>${number(x.count)}</strong><span class="ul-year-track"><span style="height:${(100*x.count/max).toFixed(1)}%"></span></span><small>${x.year}</small></div>`).join('')}</div></div>`;
    }
    function render(){
      const records=matchingDrugs(),groups=aggregate(records);
      summary.innerHTML=`<div><strong>${number(records.length)}</strong><span>drugs</span></div><div><strong>${number(groups.length)}</strong><span>targets or target groups</span></div><div><strong>${number(records.filter(d=>d.has_trial).length)}</strong><span>drugs in studies</span></div><div><strong>${number(records.filter(d=>d.has_fda && d.first_fda_year<=data.meta.end).length)}</strong><span>FDA-approved drugs (any year)</span></div>`;
      trial.innerHTML=bars(groups,'trial'); fda.innerHTML=bars(groups,'fda');year.innerHTML=renderYears(records);
      if(selected)show(selected,records);
    }
    function show(id,records){
      const target=targetMap.get(id);if(!target)return;
      const matches=records.filter(d=>d.target.id===id).sort((a,b)=>a.name.localeCompare(b.name));
      if(!matches.length){selected='';detail.innerHTML='<h2>Explore a target</h2><p>Select a target from either ranking to see its drugs.</p>';return}
      selected=id;
      // Explicitly documented group members only; do not infer membership from a
      // substring or count a group drug a second time in an individual ranking.
      const related=target.gene?drugs.filter(d=>{
        if(d.target.id===id || !d.target.id.startsWith('group:'))return false;
        const e=d.target_evidence||{};
        const genes=String(e.member_genes||e.member_names||'').split('|').map(x=>x.trim().toUpperCase());
        return genes.includes(target.gene.toUpperCase()) || (e.member_target_ids||[]).includes(id);
      }).sort((a,b)=>a.target.name.localeCompare(b.target.name)||a.name.localeCompare(b.name)):[];
      const relatedHtml=related.length?`<section class="ul-related"><h3>Drugs in target groups that include ${esc(target.gene)}</h3><p>These drugs have more than one source-supported target. They are shown separately and are not included in this individual-target count. This list covers the full dataset regardless of the current filters.</p><ul>${related.map(d=>{const link=url(d.target_evidence?.source_url);return `<li><strong>${esc(d.name)}</strong> — ${esc(d.target.name)}${link?` · <a href="${link}" target="_blank" rel="noopener">Target evidence</a>`:''}</li>`}).join('')}</ul></section>`:'';
      detail.innerHTML=`<h2>${esc(label(target))}</h2><p>${esc(target.name)} · ${esc(classLabel(target.class))} · ${number(matches.length)} drugs</p><div class="ul-table-wrap"><table><thead><tr><th>Drug</th><th>Qualifying study</th><th>FDA approval</th><th>FDA indication or evidence</th></tr></thead><tbody>${matches.map(d=>{
        const ind=d.fda_verified_indication||d.fda_reported_indication||d.fda_catalog_indications?.[0];const trialLink=d.trial_evidence[0]?.url;const fdaLink=d.fda_window_evidence[0]?.url||(d.has_fda?d.fda_evidence[0]?.url:'');
        const labelLink=ind?.label_url||ind?.url;
        const additionalUrl=url(d.fda_evidence[0]?.additional_source_url);
        const indication=(ind?`${esc(ind.name)}${ind.date?`<br><small>Indication record: ${esc(ind.date)}</small>`:''}${ind.population?`<br><small>${esc(ind.population)}</small>`:''}${url(labelLink)?`<br><a href="${url(labelLink)}" target="_blank" rel="noopener">FDA label</a>`:url(ind.source_url)?`<br><a href="${url(ind.source_url)}" target="_blank" rel="noopener">FDA approval source</a>`:''}`:(url(fdaLink)?`<a href="${url(fdaLink)}" target="_blank" rel="noopener">FDA record</a>`:'Not available in this dataset'))+(additionalUrl?`<br><a href="${additionalUrl}" target="_blank" rel="noopener">Additional FDA evidence</a>`:'');
        const aliasNames=(d.unified_sources?.additional_historical_alias_candidates||[]).map(x=>x.name);
        const aliasNote=(aliasNames.length?`<br><small>Possible historical source name: ${esc([...new Set(aliasNames)].join(', '))}</small>`:'')+(d.identity_note?`<br><small>${esc(d.identity_note)}</small>`:'');
        const status=d.fda_approval_status==='withdrawn'?`<br><small>Approval withdrawn${d.fda_status_date?' '+esc(d.fda_status_date):''}</small>`:d.fda_approval_status==='withdrawal_requested'?'<br><small>Withdrawal requested; final status not verified</small>':'';
        return `<tr><td><strong>${esc(d.name)}</strong><br><small>${esc(d.generic)}</small>${aliasNote}</td><td>${d.has_trial?(url(trialLink)?`<a href="${url(trialLink)}" target="_blank" rel="noopener">Study record</a>`:'Recorded'):'Not recorded'}</td><td>${d.has_fda&&d.first_fda_year<=data.meta.end?`FDA approved (${esc(d.first_fda_year)})${status}`:'No FDA approval recorded'}</td><td>${indication}</td></tr>`;
      }).join('')}</tbody></table></div>${relatedHtml}`;
    }
    search.addEventListener('input',render);category.addEventListener('change',render);limit.addEventListener('change',render);
    root.addEventListener('click',event=>{const button=event.target.closest('[data-target]');if(button){show(button.dataset.target,matchingDrugs());detail.scrollIntoView({behavior:'smooth',block:'start'})}});
    render();
  }).catch(()=>{root.textContent='The dataset could not be loaded. Please reload the page.'});
})();
