/* Product-level FDA approval series. Null means not yet verified, not zero. */
(() => {
  const mount = document.getElementById('fda-annual-chart');
  if (!mount) return;
  const NS = 'http://www.w3.org/2000/svg';
  const node = (tag, attrs = {}) => { const n = document.createElementNS(NS, tag); for (const [key, value] of Object.entries(attrs)) n.setAttribute(key, String(value)); return n; };
  const addText = (svg, x, y, text, cls, anchor = 'start') => { const el = node('text', {x, y, class: cls, 'text-anchor': anchor}); el.textContent = text; svg.append(el); };
  fetch('/data/generated/fda-2026-annual.json', {cache: 'no-store'})
    .then(response => { if (!response.ok) throw new Error(`HTTP ${response.status}`); return response.json(); })
    .then(data => {
      const rows = data.years || [];
      if (rows.length !== 12 || rows.some((r, i) => r.year !== 2015 + i)) throw new Error('Invalid FDA annual data');
      const width = 850, height = 330, left = 45, right = 12, top = 25, bottom = 70;
      const cder = r => r.cder_official_count ?? r.cder_count;
      const cber = r => r.cber_count ?? (r.cber_documented_count || null);
      const max = Math.max(10, ...rows.map(r => (cder(r) ?? 0) + (cber(r) ?? 0)));
      const ceiling = Math.ceil(max / 10) * 10, plot = height - top - bottom, step = (width-left-right)/rows.length;
      const svg = node('svg', {viewBox:`0 0 ${width} ${height}`, role:'group', 'aria-label':'FDA novel drug and selected cell and gene therapy product approvals by year, 2015 to 2026. Select a year for product details. Missing values are not shown as zero.'});
      const productDetail=document.createElement('div');productDetail.className='fda-product-detail';productDetail.hidden=true;
      function selectYear(row) {
        productDetail.replaceChildren();productDetail.hidden=false;
        const title=document.createElement('h3');title.textContent=`FDA products in ${row.year}`;productDetail.append(title);
        const note=document.createElement('p');note.className='fda-annual-note';
        note.textContent=`FDA reports ${cder(row) ?? 'an unverified number of'} CDER novel drugs. The table shows only product records reviewed for this project so far. CBER review is ${row.cber_coverage}; an incomplete year may have additional products.`;productDetail.append(note);
        if (row.cder_count_source_url) {const source=document.createElement('a');source.href=row.cder_count_source_url;source.textContent='FDA source for the annual CDER count';source.target='_blank';source.rel='noopener noreferrer';productDetail.append(source);}
        const products=(data.products||[]).filter(p=>p.approval_date.startsWith(String(row.year)));
        if (!products.length) {const message=document.createElement('p');message.textContent='No reviewed product records are available for this year yet.';productDetail.append(message);return;}
        const table=document.createElement('table');table.className='fda-annual-table';
        const head=document.createElement('thead');head.innerHTML='<tr><th>Product</th><th>Active ingredient</th><th>FDA center</th><th>Approval date</th><th>FDA-approved use at approval</th><th>FDA source</th></tr>';table.append(head);
        const body=document.createElement('tbody');
        products.forEach(p=>{const tr=document.createElement('tr');[p.product_name,p.active_ingredient,p.center,p.approval_date,p.indication].forEach(value=>{const td=document.createElement('td');td.textContent=value||'Not recorded';tr.append(td);});
          const td=document.createElement('td');try{const u=new URL(p.source_url);if(u.protocol==='https:'&&(u.hostname==='fda.gov'||u.hostname.endsWith('.fda.gov'))){const a=document.createElement('a');a.href=u.href;a.textContent='FDA source';a.target='_blank';a.rel='noopener noreferrer';td.append(a);}}catch{}tr.append(td);body.append(tr);});
        table.append(body);const wrap=document.createElement('div');wrap.className='fda-table-wrap';wrap.append(table);productDetail.append(wrap);
      }
      for (let tick=0; tick<=ceiling; tick+=10) {
        const y=top+plot-(tick/ceiling)*plot;
        svg.append(node('line',{x1:left,y1:y,x2:width-right,y2:y,stroke:'#dce8e9','stroke-width':1}));
        addText(svg,left-8,y+4,tick,'fda-axis','end');
      }
      rows.forEach((row,i) => {
        const x=left+i*step+step*.19, bar=step*.62;
        const group=node('g',{role:'button',tabindex:'0',class:'fda-year','aria-label':`${row.year}: CDER ${cder(row)??'not verified'}, CBER ${row.cber_count??'not fully reviewed'}. Select for FDA product records.`});
        group.addEventListener('click',()=>selectYear(row));group.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();selectYear(row);}});
        group.append(node('rect',{x:x-4,y:top,width:bar+8,height:plot+27,fill:'transparent'}));
        let baseline=top+plot;
        for (const [value,cls] of [[cder(row),'fda-cder'],[cber(row),row.cber_count==null?'fda-cber-partial':'fda-cber']]) {
          if (value === null || value === undefined) continue;
          const h=value/ceiling*plot; baseline-=h;
          group.append(node('rect',{x,y:baseline,width:bar,height:h,class:cls}));
        }
        const total=row.cber_count != null && cder(row) != null ? cder(row)+row.cber_count : null;
        if (total !== null && total !== undefined) addText(group,x+bar/2,baseline-7,total,'fda-count','middle');
        else if (cder(row) !== null && cder(row) !== undefined) addText(group,x+bar/2,baseline-7,cber(row) ? `≥${cder(row)+cber(row)}` : `${cder(row)}+?`,'fda-count','middle');
        else addText(group,x+bar/2,top+plot-8,'?','fda-unknown','middle');
        addText(group,x+bar/2,top+plot+20,row.year,'fda-axis','middle');svg.append(group);
      });
      mount.replaceChildren(svg);
      const table=document.createElement('table');table.className='fda-annual-table';
      const head=document.createElement('thead');head.innerHTML='<tr><th>Year</th><th>CDER novel drugs</th><th>CBER cell / gene therapies</th><th>Total</th></tr>';table.append(head);
      const body=document.createElement('tbody');
      for (const row of rows) {
        const tr=document.createElement('tr');
        const cberLabel=row.cber_count != null ? row.cber_count : row.cber_documented_count ? `At least ${row.cber_documented_count}; review incomplete` : 'Not yet verified';
        const total=row.cber_count != null && cder(row) != null ? cder(row)+row.cber_count : null;
        for (const value of [row.year,cder(row),cberLabel,total]) { const td=document.createElement('td');td.textContent=value==null?'Not yet verified':value;tr.append(td); }
        body.append(tr);
      }
      table.append(body);const details=document.createElement('details');const summary=document.createElement('summary');summary.textContent='See the annual counts';details.append(summary,table);
      const note=document.createElement('p');note.className='fda-annual-note';note.textContent=`FDA annual CDER counts and product evidence accessed through ${data.as_of}. “+?” means CBER review is incomplete, not zero. “≥” includes documented CBER products but the CBER total remains incomplete. Select a year to see reviewed product records; those lists may be incomplete. 2026 is year to date.`;mount.append(details,note,productDetail);
    }).catch(() => { mount.textContent='FDA annual data could not be loaded. Please try again later.'; });
})();
