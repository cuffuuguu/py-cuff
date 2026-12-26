'use strict';

let pythonPreview, pythonRequest=0;
async function showPythonUsage(id){
 const request=++pythonRequest;
 pythonPreview=null;
 openDlg(modal,'Python 使用情況',blank('正在核對環境路徑…'));
 const r=await api('preview',{action:'python-remove',id});
 if(request!==pythonRequest||!modal.open||!$('#modal .blank'))return;
 pythonPreview=r;
 const group=(title,rows)=>`<h3>${title} · ${rows.length}</h3>`+rows.map(x=>
   typeof x==='string'?`<p class="wrap">${esc(x)}</p>`:
   `<div class="line"><div class="grow"><b>${esc(x.name||x.reason)}　${esc(x.via||'')}</b>${dim(x.path)}
   ${x.project?dim(x.project):''}</div>${ib('copy','複製路徑','copy',x.path)}</div>`).join('');
 const alerts=[...r.warnings,...r.blocked].map(s=>`<p class="warn wrap">${icon('warn',16)} ${esc(s)}</p>`).join('');
 const allow=!r.blocked.length&&!!r.cmd;
 openDlg(modal,'Python 使用情況',`<div class="flex"><b>Python ${esc(r.version)}</b><span class="badge soft">${esc(r.manager)}</span></div>
   ${pathRow('Python 執行檔',r.exe)}
   <p class="note">僅涵蓋已索引與已知位置。移除前請重新掃描專案。${r.scan?'　'+fmt(r.scan):''}</p>
   ${group('依賴環境',r.environments)}${group('已連結專案',r.projects)}
   ${r.uncertain.length?group('待確認',r.uncertain):''}${r.pins.length?group('版本檔提示',r.pins):''}
   ${alerts}
   ${allow?`<details><summary>檢視指令</summary><pre>${esc(r.cmd)}</pre></details>
    <p class="note">會先保存版本快照，再由原生工具解除安裝。快照不包含程式檔。</p>
    ${field('輸入完整的 Python 執行檔路徑確認',input('confirmPython',r.exe))}`:''}`,
   btn('close','關閉')+(allow?btn('removePython','解除安裝 Python','trash',id,'danger'):''));
 if(allow){
  const button=modal.querySelector('[data-act="removePython"]');
  button.disabled=true;
  $('#confirmPython').oninput=e=>{button.disabled=e.target.value.trim()!==r.exe};
 }
}
async function removePython(id){
 const r=pythonPreview;
 if(!r||id!==r.id||r.blocked.length||$('#confirmPython').value.trim()!==r.exe)return;
 const j=await api('run',{id,action:'python-remove',token:r.token,confirmation:r.exe});
 pythonPreview=null;
 drawer.close();jobView(j);
}

let releaseInfo, releaseTimer, releaseRequest=0, updatingApp=false;
async function refreshReleases(options={}){
 if(updatingApp)return;
 const request=++releaseRequest;
 clearTimeout(releaseTimer);
 const info=await api('updates',options);
 if(request!==releaseRequest)return;
 releaseInfo=info;
 drawReleases();
 if(info.checking)releaseTimer=setTimeout(()=>refreshReleases().catch(fail),1500);
}
function drawReleases(){
 const area=$('#releases'),r=releaseInfo;
 if(!r){area.innerHTML='';return}
 const app=r.rows.find(x=>x.name==='app');
 const canUpdate=app?.status==='new'&&!r.checking;
 const notice=canUpdate?`<div class="line appUpdate"><div class="grow"><b>py-cuff ${esc(app.latest)}</b>
 <small>保留設定、專案連結與環境快照</small></div>
 <a href="https://github.com/cuffuuguu/py-cuff/releases/latest" target="_blank" rel="noreferrer">發行說明</a>
 ${btn('selfUpdate','立即更新','down',app.latest,'primary')}</div>`:'';
 if(page!=='cuda'){
  const others=r.available.filter(x=>x!=='py-cuff');
  area.innerHTML=notice+(page==='home'&&others.length?
   `<div class="line"><div class="grow"><b>有新版本</b>　${esc(others.join(' · '))}</div>${btn('page','檢視','arrow','cuda')}</div>`:'');
  return;
 }
 const labels={new:'有新版本',current:'已是最新版',ahead:'本機版本較新',unavailable:'查詢失敗',absent:'尚未安裝',pending:'尚未檢查'};
 const rows=r.rows.map(x=>`<div class="line"><div class="grow"><b>${esc(x.label)}</b><small>${x.checked?fmt(x.checked):'—'}</small></div>
  <span>${esc(x.installed||'—')} → ${esc(x.latest||'—')}</span>
  <span class="badge ${x.status==='new'?'soft':x.status==='unavailable'?'failed':'muted'}">${labels[x.status]}</span></div>`).join('');
 area.innerHTML=notice+`<div class="line"><div class="grow"><b>檢查更新</b><small>已安裝 → 上游穩定版</small></div>
 ${btn('updateAuto',r.auto?'自動檢查：開':'自動檢查：關','','',r.auto?'soft':'')}
 ${r.checking?'<span>正在檢查更新</span>':btn('updateNow','立即檢查','reload')}</div>
 ${rows}<div class="releaseNote">自動檢查不會安裝更新。</div>`;
}

async function installRelease(version){
 if(updatingApp)return;
 updatingApp=true;
 clearTimeout(releaseTimer);
 try{
  openDlg(modal,'更新 py-cuff',blank('正在下載並驗證 GitHub Release…'));
  const result=await api('self-update',{version});
  if(result.state==='current'){
   updatingApp=false;modal.close();await refreshReleases({refresh:true});return;
  }
  openDlg(modal,'更新 py-cuff',blank('正在重新啟動，完成後將自動載入新版。'));
  for(let i=0;i<120;i++){
   await new Promise(resolve=>setTimeout(resolve,1000));
   try{
    const reply=await fetch('/version',{cache:'no-store'});
    if(!reply.ok)continue;
    const next=await reply.json();
    if(next.updating)continue;
    if(next.version===version){location.reload();return}
    break;
   }catch{/* The local server is being replaced. */}
  }
  throw Error('未能確認新版啟動。請關閉其他 py-cuff 視窗後重新開啟。');
 }catch(e){updatingApp=false;openDlg(modal,'更新 py-cuff',blank(e.message));}
}

// Only metadata is read until the user explicitly requests a byte comparison or build.
let sources=null, backend='', localCache=false, comparison, auditToken='',lastAudit;
const runtimeText=r=>['Python '+(r.python||'—'),r.torch?'torch '+r.torch:'',r.backend||'',r.cuda?'CUDA '+r.cuda:''].filter(Boolean).join(' · ');
const runtimes=()=>union.runtimes.filter(r=>!sources||sources.includes(r.id));
function labPanel(){
 const all=union.runtimes, rows=runtimes(), cuda=[...new Set(all.map(r=>r.backend).filter(t=>/^cu\d+$/.test(t)))].sort();
 const tags=['','auto','cpu',...cuda,'custom'];
 const flags=[...new Set(rows.map(r=>r.backend).filter(Boolean))];
 const chosen=tags.includes(backend)?backend:'custom';
 return `<section class="lab"><div class="labhead"><div><div class="caps">AI / PYTHON</div>
 <h2>研究環境整合</h2></div>${btn('scope','選擇來源','layers','','soft')}</div>
 <div class="facts"><b>${rows.length} <small>來源環境</small></b><b>${Object.keys(union.items).length} <small>候選套件</small></b><b>${rows.filter(r=>r.torch).length} <small>PyTorch</small></b></div>
 <div class="pills">${flags.map(t=>`<span>${esc(t)}　× ${rows.filter(r=>r.backend===t).length}</span>`).join('')}</div>
 ${flags.length>1?'<p>來源包含不同的 PyTorch 後端。請先選擇建置目標，原專案會保留至確認切換。</p>':''}
 </section><div class="pair">
 ${field('PyTorch 來源',`<select id="torchChoice">${options(tags.map(k=>[k,({'':'沿用 uv 設定',auto:'auto · 依驅動選擇',cpu:'CPU',custom:'自訂 CUDA'})[k]||k]),chosen)}</select>`)}
 ${field('uv 快取與安裝位置',`<select id="cacheChoice">${options([['home','使用者目錄 · uv 預設快取'],['local','工具目錄 · 同磁碟快取']],localCache?'local':'home')}</select>`)}
 </div>
 <div id="customBackend" ${chosen==='custom'?'':'hidden'}>${field('CUDA',input('cuTag','cu128',chosen==='custom'?backend:''))}</div>
 <p class="note">選擇工具目錄可將共用環境和 uv 快取放在同一磁碟。硬連結失敗時 uv 可能複製檔案。PyTorch 後端與系統 Toolkit 分開設定。</p>`;
}
function scopePicker(){
 openDlg(modal,'選擇來源',`<div class="bar">${btn('pick','全部','','all')+btn('pick','僅 PyTorch','','torch')+btn('pick','清除選擇','','none')}</div>
 <p class="note">勾選要整合的來源。未選取的環境仍保留在電腦，僅影響此次建置清單。</p>`+
 union.runtimes.map(r=>`<label class="line source"><input type="checkbox" name="src" value="${r.id}" ${!sources||sources.includes(r.id)?'checked':''}><div class="grow"><b>${esc(env(r.id).name)}</b><span>${esc(runtimeText(r))}</span>${dim(env(r.id).path)}${r.lock?dim(r.lock):''}</div></label>`).join(''),ok('applyScope','套用來源'));
}
function snapshotStats(r){
 const kinds=[['added','新增'],['removed','未包含'],['changed','版本或來源不同']];
 return `<div class="note wrap">${esc(runtimeText(r.old))}<br>→ ${esc(runtimeText(r.new))}</div>
 ${r.warnings.length?`<p class="warn">${esc(r.warnings.join(' · '))}</p>`:''}
 <div class="pills">${kinds.map(([k,l])=>`<span>${l} ${r.changes.filter(c=>c.kind===k).length}</span>`).join('')}</div>
 <div class="diff">${r.changes.map(c=>`<div class="line"><b>${c.ai?'◆ ':''}${esc(c.name)}</b><div class="grow wrap">${esc(c.before||'—')} → ${esc(c.after||'—')}</div></div>`).join('')||blank('套件版本與來源相同')}</div>`;
}
async function compareView(source,target,project=null,reuse=false){
 comparison={source,target,project,reuse};
 const r=await api('compare',{...source,target});
 const review=project?`<p class="wrap">${esc(project.path)} → ${esc(env(target).path)}</p><p class="note">只更改專案連結。請先檢查 Python 版本、CUDA 後端與套件差異，切換後請實測。</p>`:
 field('比較目標',`<select id="compareTarget">${options(S.envs.map(e=>[e.id,e.name+' · '+e.version+'　'+e.path]),target)}</select>`);
 openDlg(modal,'環境差異',review+snapshotStats(r),project?ok('commitLink',reuse?'沿用此環境':'確認切換'):btn('close','關閉'));
}
async function reuseView(id){
 const result=await api('reuse',{id});
 openDlg(modal,'尋找可沿用環境','<p class="note">比對相同 Python 主次版本、PyTorch 後端及套件版本。只列出涵蓋來源套件的虛擬環境，仍須實測專案。</p>'+
 (result.map(r=>`<div class="line"><div class="grow"><b>${esc(env(r.id).name)}</b>${dim(env(r.id).path)}${r.match} 個套件 · 額外 ${r.extra}</div>${btn('chooseReuse','比較','arrow',r.id)}</div>`).join('')||blank('沒有找到符合條件的現有環境。')));
}
async function cleanPreview(){
 const report=await api('retirePreview');
 openDlg(modal,'清理預演','<p class="note">只檢查資格，不變更任何檔案。清理前還會重新驗證。</p>'+report.map(r=>`<div class="line"><div class="grow"><b>${esc(env(r.id).name)}</b>${dim(env(r.id).path)}<div class="wrap">${esc(r.reason||'可進一步檢查')}</div>${r.target?dim('→ '+r.target):''}</div>${!r.reason?btn('reviewRetire','檢視','arrow',r.id):''}</div>`).join(''));
}
function duplicatePage(){
 const rows=groups.filter(g=>(filter!=='ai'||g.ai)&&hit(g.name,g.version,...g.copies.map(c=>env(c.id)?.name))).sort((a,b)=>Number(b.ai)-Number(a.ai));
 return `<h3>同名同版本 · ${rows.length} 組<small>AI / Scientific</small></h3><p class="note">同版本可能有不同編譯內容。先量測，再選擇是否逐檔驗證。硬連結不計入重複候選。</p>`+
 (lastAudit?btn('auditProgress',lastAudit.name+' · '+(lastAudit.running?'執行中':'檢視結果'),'history','','stretch line'):'')+
 rows.map(g=>`<button class="line stretch" data-act="measure" data-val="${groups.indexOf(g)}">${toolIcon(g.ai?'drive':'box')}<div class="grow"><b>${esc(g.name)}　${esc(g.version)}</b>${dim(g.copies.map(c=>env(c.id)?.name).join(' · '))}</div>${g.ai?'<small class="soft badge">AI / Sci</small>':''}<span>${g.copies.length} 個環境</span>${icon('arrow')}</button>`).join('')||blank('找不到套件');
}
function auditView(g,report,index){
 const verified=report.verified!==null;
 openDlg(modal,g.name+' '+g.version,
 `<div class="facts report"><b>${size(report.logical)}<small>清單大小</small></b><b>${size(report.shared)}<small>已共用</small></b><b>${verified?size(report.verified):'—'}<small>已驗證重複</small></b></div>`+
 report.rows.map(x=>`<div class="line"><div class="grow"><b>${esc(env(x.id)?.name)}　Python ${esc(env(x.id)?.version)}</b>${dim(env(x.id)?.path)}<p>${size(x.size)}　含硬連結 ${size(x.linked)}　略過 ${x.skipped} 項</p></div>${env(x.id)?btn('inspectCopy','檢視環境','arrow',x.id):''}</div>`).join('')+
 '<p class="note">已共用只統計清單間相同檔案識別碼。驗證只讀取相對位置及大小相同的獨立檔案，使用 SHA-256 比對內容。數字為邏輯大小，不等於可釋放空間。</p>',
 btn('close','關閉')+(verified?'':btn('verify','驗證內容','check',index,'primary')));
}
function progressView(){
 const job=lastAudit;
 if(job.error)return openDlg(modal,job.name,blank(job.error));
 if(!job.running)return auditView(job,job.result);
 openDlg(modal,job.name+' · SHA-256',`<div id="checking">${job.done} / ${job.total||'…'}</div><progress max="${job.total||1}" value="${job.done}"></progress><p class="note">只讀比對，可關閉視窗繼續瀏覽。</p>`,btn('auditStop','停止')+btn('close','關閉'));
}
async function watchAudit(){
 const result=await api('auditStatus');
 if(result.token!==auditToken)return;
 lastAudit=result;
 if(modal.open&&$('#checking'))progressView();
 if(result.running)setTimeout(()=>watchAudit().catch(fail),1100);
 else if(page==='dupes')render();
}
document.addEventListener('change',e=>{
 const el=e.target;
 if(el.id==='torchChoice'){
  $('#customBackend').hidden=el.value!=='custom';
  backend=el.value==='custom'?$('#cuTag').value.trim():el.value;
 }
 if(el.id==='cacheChoice')localCache=el.value==='local';
 if(el.id==='compareTarget')compareView(comparison.source,el.value).catch(fail);
});
document.addEventListener('input',e=>{if(e.target.id==='cuTag')backend=e.target.value.trim()});
function doctorPage(data){
 const issues=data.issues.filter(r=>hit(r.name,r.message,r.path));
 const variables=data.variables.filter(r=>hit(r.name,r.process,r.user,r.machine));
 return `<h3>環境變數檢查<small>待檢查 · ${issues.length}</small></h3>
 <div class="panel">
 <p class="note">依目前程序的絕對 PATH 目錄判斷。開啟新終端機後，結果可能不同。未執行搜尋到的程式。</p>
 ${pathRow('py-cuff Python',data.launcher)}
 ${Object.entries(data.commands).filter(([k,paths])=>hit(k,...paths)).map(([k,paths])=>
   pathRow(k,paths[0])+(paths.length>1?`<details><summary>其他位置 · ${paths.length-1}</summary>${paths.slice(1).map(p=>pathRow(k,p)).join('')}</details>`:'')).join('')}
 <details ${issues.length?'open':''}><summary>待檢查 · ${issues.length}</summary>
 ${issues.map(r=>`<div class="line"><div class="grow"><b>${esc(r.name)}</b><span class="warn">${esc(r.message)}</span>${dim(r.path)}</div></div>`).join('')}</details>
 <h3>目前程序 / 使用者 / 系統</h3>
 ${variables.map(r=>`<details open><summary>${esc(r.name)}</summary>${['process','user','machine'].map((k,i)=>
  `<div class="line"><small>${['目前程序','使用者','系統'][i]}</small><div class="grow wrap">${esc(r[k]||'—')}</div>${r[k]?ib('copy','複製','copy',r[k]):''}</div>`).join('')}</details>`).join('')}
 <details><summary>${S.windows?'Windows':'Linux'} PATH</summary>${(S.windows?['user','machine']:['process']).map((k,i)=>`<h3>${S.windows?(i?'系統':'使用者'):'目前程序'}</h3><pre>${esc(data.pathScopes[k].split(S.windows?';':':').join('\n'))}</pre>`).join('')}</details>
 </div>`;
}
