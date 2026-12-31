const fs=require('fs'),vm=require('vm'),assert=require('assert');
const data=JSON.parse(fs.readFileSync('data/generated/unified-drug-target-landscape-2015-2026.json','utf8'));
const handlers={};const nodes={};
for(const id of ['ul-search','ul-class','ul-limit','ul-summary','ul-trial-chart','ul-fda-chart','ul-year-chart','ul-detail'])nodes[id]={value:'',innerHTML:'',addEventListener:(type,fn)=>handlers[id+':'+type]=fn,scrollIntoView:()=>{}};
nodes['ul-limit'].value='20';
const root={dataset:{},innerHTML:'',querySelector:s=>nodes[s.slice(1)],addEventListener:(type,fn)=>handlers['root:'+type]=fn};
const context={document:{getElementById:()=>root},fetch:()=>Promise.resolve({ok:true,json:()=>Promise.resolve(data)}),console};
vm.runInNewContext(fs.readFileSync('posts/2026-10-02-drug-target-landscape/unified-dashboard.js','utf8'),context);
setTimeout(()=>{try {
 const expected=data.drugs.filter(d=>d.website_included&&d.has_fda&&d.first_fda_year<=data.meta.end).length;
 assert(nodes['ul-summary'].innerHTML.includes('>'+expected.toLocaleString()+'</strong><span>FDA-approved drugs (any year)'));
 nodes['ul-search'].value='trametinib';handlers['ul-search:input']();
 assert(nodes['ul-fda-chart'].innerHTML.includes('MAP2K1 / MAP2K2'));
 assert(nodes['ul-year-chart'].innerHTML.includes('2015: 0, 2016: 0'));
 const drug=data.drugs.find(d=>d.key==='trametinib');
 handlers['root:click']({target:{closest:()=>({dataset:{target:drug.target.id}})}});
 assert(nodes['ul-detail'].innerHTML.includes('FDA approved (2013)'));
 console.log('Dashboard: older approval counted; annual chart excludes 2013; drug detail shows 2013.');
}catch(e){console.error(e);process.exitCode=1}},0);
