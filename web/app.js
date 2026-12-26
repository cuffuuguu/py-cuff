'use strict';
const $ = s => document.querySelector(s);
const esc = x => String(x ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
 grid:'M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z',
 file:'M6 2h8l5 5v15H5V2z M14 2v6h5M9 12h6m-6 4h5',
 route:'M5 9v8m14-10v7a4 4 0 0 1-4 4h-4m3-3-3 3 3 3 M8 6a3 3 0 1 0-6 0 3 3 0 1 0 6 0M22 5a3 3 0 1 0-6 0 3 3 0 1 0 6 0M8 19a3 3 0 1 0-6 0 3 3 0 1 0 6 0',
 box:'m12 2 9 5v10l-9 5-9-5V7z M3 7l9 5 9-5m-9 5v10M7.5 4.5l9 5',
 history:'M3 4v6h6M3 10a9 9 0 1 1 1 7M12 7v5l3 2',
 plus:'M5 12h14m-7-7v14', scan:'M3 9V4h5m8 0h5v5M3 15v5h5m8 0h5v-5M2 12h20',
 search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5 5',
 arrow:'m9 6 6 6-6 6', copy:'M9 9h12v12H9zM15 5V3H3v12h2',
 folder:'M2 6a2 2 0 0 1 2-2h5l3 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2zM3 10h18',
 pc:'M2 4h20v13H2z M12 17v4m-5 0h10', x:'m6 6 12 12M6 18 18 6',
 layers:'m12 3 10 5-10 5L2 8zM2 12l10 5 10-5M2 16l10 5 10-5',
 pin:'m15 3 6 6-4 1-4 5-1 4-7-7 4-1 5-4zM8 16l-5 5',
 reload:'M20 4v6h-6M4 20v-6h6M20 10a8 8 0 0 0-15-2M4 14a8 8 0 0 0 15 2',
 edit:'m14 5 5 5M3 21l5-1L21 7l-4-4L4 16z', down:'M12 3v12m-5-5 5 5 5-5M3 16v5h18v-5',
 warn:'M12 3 2 21h20z M12 9v5m0 3v.1', terminal:'m5 6 6 6-6 6m8 0h7',
 trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 check:'m4 12 5 5L20 6', up:'M12 20V4m-6 6 6-6 6 6',
 uv:'M3 5v9a5 5 0 0 0 10 0V5m-5 0 5 14h3l5-14', conda:'M20 9a8.5 8.5 0 1 1-5-5l-2 5a3.5 3.5 0 1 0 3 3h5',
 system:'M5 10V6q0-3 5-3h4q3 0 3 3v5H7q-4 0-4 5M19 14v4q0 3-5 3h-4q-3 0-3-3v-5h10q4 0 4-5M9 6h.1M15 18h.1',
 drive:'M3 14 6 4h12l3 10v6H3zM3 14h18m-4 3h.1'
};
const icon = (k,size=18)=>`<svg aria-hidden="true" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[k]||paths.box}"/></svg>`;
const pages={home:['grid','專案與環境'],shared:['layers','共用超集合'],records:['history','環境快照'],files:['file','設定檔'],path:['route','路徑管理'],cuda:['drive','CUDA 管理'],dupes:['box','重複套件'],jobs:['history','操作紀錄']};
const labels={ai:'AI / Sci',all:'全部',venv:'venv',conda:'Conda',system:'Python',uv:'uv',project:'其他專案',issues:'待檢查',pip:'pip',user:'pip · 使用者'};
const btn=(act,label,ico='',value='',cls='')=>`<button class="${cls}" data-act="${act}" data-val="${esc(value)}">${ico?icon(ico,17):''}${esc(label)}</button>`;
const ib=(act,title,ico,value='')=>`<button class="ib" data-act="${act}" data-val="${esc(value)}" title="${esc(title)}" aria-label="${esc(title)}">${icon(ico,17)}</button>`;
const badge=k=>`<span class="badge ${k}">${labels[k]||esc(k)}</span>`;
const toolIcon=k=>`<span class="tile ${k}">${icon(k==='venv'?'layers':k==='project'?'folder':k,22)}</span>`;
const dim=x=>`<div class="dim clip" title="${esc(x)}">${esc(x)}</div>`;
const sep=()=>S.windows?'\\':'/';
const parent=p=>p.slice(0,p.lastIndexOf(sep()))||p, base=p=>p.split(sep()).pop();
const fmt=t=>new Date(t*1000).toLocaleString('zh-TW',{hour12:false,month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
const size=n=>n>=1073741824?(n/1073741824).toFixed(2)+' GiB':n>=1048576?(n/1048576).toFixed(1)+' MiB':(n/1024).toFixed(1)+' KiB';
const drawer=$('#drawer'),modal=$('#modal');
let retirement,union,records=[],activeRecord,sharedPython,rules='',doctor,changeLog=[];
let S,page='home',filter='all',q='',selected,pkgs=[],groups=[],jobs=[],gpu,pending,lastJob,scanActive=false,timer;
const env=id=>S.envs.find(e=>e.id===id);
const hit=(...a)=>a.join(' ').toLowerCase().includes(q.toLowerCase().trim());
const blank=t=>`<div class="blank">${esc(t)}</div>`;
const rowActions=p=>ib('copy','複製路徑','copy',p)+ib('folder','開啟資料夾','folder',p);
function toast(msg){
 const t=$('#toast');t.textContent=msg;t.classList.add('show');clearTimeout(timer);timer=setTimeout(()=>t.classList.remove('show'),3800);
}
async function api(name,data={}){
 const res=await fetch('/api/'+name,{method:'POST',headers:{'Content-Type':'application/json','X-py-cuff':$('meta[name=py-cuff]').content},body:JSON.stringify(data)});
 const result=await res.json();if(!res.ok)throw Error(result.error);return result;
}
let dictionary,english=false;
function translateTree(root){
 if(!english||!dictionary||!root)return;
 const tr=text=>text.replace(dictionary.pattern,s=>dictionary.words[s]);
 const visit=node=>{
  if(node.nodeType===3){
   const s=node.nodeValue;
   if(!/[\u4e00-\u9fff]/.test(s)||node.parentElement?.closest('pre,kbd,textarea,.identity b')||/^[A-Z]:\\/i.test(s))return;
   const idx=s.search(/[a-z]:\\/i);
   const next=idx<0?tr(s):tr(s.slice(0,idx))+s.slice(idx);
   if(next!==s)node.nodeValue=next;
  }else if(node.nodeType===1){
   for(const attr of ['title','placeholder','aria-label']){
    const s=node.getAttribute(attr);if(s&&!s.includes('\\'))node.setAttribute(attr,tr(s));
   }
   for(const n of node.childNodes)visit(n);
  }
 };
 visit(root);
}
new MutationObserver(changes=>{
 for(const change of changes)for(const child of change.addedNodes)translateTree(child);
}).observe(document.body,{childList:true,subtree:true});
function chrome(){
 document.documentElement.lang=english?'en':'zh-Hant';
 document.title=english?'py-cuff · Python workspace':'py-cuff · Python 工作區';
 drawReleases();
 $('nav').innerHTML=Object.entries(pages).map(([k,[i,l]])=>btn('page',l,i,k,page===k?'active':'')).join('');
 let pinned=S.pins.map(env).filter(Boolean);
 $('#pins').innerHTML=`<h4>${icon('pin',15)} 已釘選</h4>`+(pinned.length?pinned.map(e=>btn('details',e.name,e.tool==='venv'?'layers':e.tool,e.id)).join(''):'<p>在環境中點選圖釘<br>即可快速開啟</p>');
 $('#host').innerHTML=icon('pc',21)+`<div><b>${esc(S.host)}</b><small><i></i>本機連線</small></div>`;
 const buttons={home:btn('scan','掃描環境','scan')+btn('create','建立環境','plus')+btn('profile','連結專案','route','','primary'),records:'',shared:'',cuda:btn('terminal','選擇環境與 Toolkit','terminal','','primary'),
 files:btn('scan','掃描資料夾','scan'),path:(S.windows?btn('variables','Windows 環境變數','edit'):'')+btn('tools','指定工具路徑','route','','primary'),
 dupes:btn('cleanPreview','清理預演','check')+btn('recheck','重新比對','reload'),jobs:''};
 $('header').innerHTML=`<h1>${pages[page][1]}</h1>${btn('language',english?'繁中':'EN','','','language')}${ib('refresh','重新讀取已知位置','reload')}${buttons[page]}`;
 const counts=S.envs.length, bad=S.envs.filter(e=>e.issue).length;
 $('#hero').innerHTML=page==='home'?`<div class="hero"><div class="eyebrow"><i></i>本機索引 <span>·</span> ${S.last?fmt(S.last)+' 更新':'掃描本機磁碟'}</div><div class="stats">`+
 [[counts,'Python 環境','layers','home'],[S.configs.length,'設定檔','file','files'],[new Set(S.envs.map(e=>e.version).filter(Boolean)).size,'Python 版本','box','versions'],[bad,'待檢查','warn','issues']].map(([n,l,i,k])=>`<button data-act="stat" data-val="${k}"><strong>${n}</strong><span>${icon(i,16)}${l}</span></button>`).join('')+'</div></div>':'';
 const tabs={home:['all','uv','venv','conda','system','project'],files:['all','專案','環境','全域'],path:['all','Python 相關','異常'],records:[],shared:[],cuda:[],dupes:['all','ai'],jobs:[]}[page];
 if(page==='home'&&filter==='issues')tabs.push('issues');
 const placeholder={home:'搜尋名稱、版本或路徑',files:'搜尋檔名或路徑',path:'搜尋路徑或指令',records:'搜尋快照',shared:'搜尋專案',cuda:'搜尋環境或 GPU 套件',dupes:'搜尋套件',jobs:'搜尋操作紀錄'};
 $('#toolbar').innerHTML=`<div class="tabs">`+tabs.map(k=>btn('filter',labels[k]||k,'',k,k===filter?'chosen':'')).join('')+`</div><label class="search">${icon('search',17)}<input id="query" type="search" placeholder="${placeholder[page]}" value="${esc(q)}"><kbd>/</kbd></label>`;
}
function fileRow(f){
 return `<div class="line">${toolIcon('file')}<div class="grow"><b>${esc(f.name)}</b>${dim(f.path)}</div><span class="muted">${f.scope||''}</span>${ib('copy','複製檔案路徑','copy',f.path)}${ib('folder','開啟所在資料夾','folder',parent(f.path))}${ib('edit','用記事本編輯','edit',f.path)}</div>`;
}
function home(){
 const projects=S.unlinked.map(p=>({name:base(p),path:p,tool:'project',files:S.configs.filter(f=>parent(f.path)===p).map(f=>f.path)}));
 let rows=(filter==='project'?projects:S.envs).filter(e=>(filter==='all'||filter===e.tool||filter==='issues'&&e.issue)&&hit(e.name,e.path,e.version,e.tool,...e.files));
 if(!rows.length)return blank('找不到符合條件的項目。可改用「掃描環境」加入資料夾。');
 return `<div class="grid headings"><span>名稱與路徑</span><span>類型</span><span>Python 版本</span><span>設定檔</span><span>快速操作</span></div>`+rows.map(e=>{
 const files=e.files.map(base), primary=files.find(f=>f==='pyproject.toml')||files.find(f=>f==='requirements.txt')||files[0];
 return `<div class="grid item" data-act="${e.id?'details':'project'}" data-val="${esc(e.id||e.path)}" tabindex="0">
 <div class="identity">${toolIcon(e.tool)}<div class="grow"><b>${esc(e.name)} ${S.pins.includes(e.id)?icon('pin',14):''}</b>${dim(e.path)}</div></div>
 <div>${badge(e.tool)}</div><div class="version">${esc(e.version||'—')}${e.issue?`<span class="warn" title="${esc(e.issue)}">${icon('warn',16)}待檢查</span>`:''}</div>
 <div class="files">${primary?`<span class="clip" title="${esc(files.join('、'))}">${esc(primary)}</span>${files.length>1?'<small>+'+(files.length-1)+'</small>':''}`:'—'}</div>
 <div class="actions">${rowActions(e.path)}${e.kind==='system'?ib('pythonUsage','查看依賴與解除安裝','route',e.id):icon('arrow',17)}</div></div>`;
 }).join('');
}
function pathRow(l,p){
 return `<div class="line"><div class="grow"><b>${esc(l)}</b>${dim(p||'未找到')}</div>${p?ib('copy','複製','copy',p)+ib('folder','開啟所在資料夾','folder',(/\.exe$/i.test(p)||(!S.windows&&/\/(?:python[\d.]*|pip[\d.]*|uvx?|conda|nvcc|py-cuff)$/.test(p)))?parent(p):p):''}</div>`;
}
function render(){
 let html='';
 if(page==='home')html=profileRows()+home();
 if(page==='cuda')html=gpuPage();
 if(page==='shared'&&union)html=sharedPage();
 if(page==='records')html=historyPage();
 if(page==='files'){
  const files=S.configs.filter(f=>(filter==='all'||filter===f.scope)&&hit(f.path)).sort((a,b)=>b.modified-a.modified);
  html=`<h3>設定檔 · ${files.length}<small>依修改時間排序　／　使用記事本編輯</small></h3>`+files.map(fileRow).join('');
 }
 if(page==='path'){
  const rows=S.paths.filter(p=>(filter==='all'||filter==='異常'&&(p.duplicate||p.issue)||filter==='Python 相關'&&p.commands.length)&&hit(p.path,...p.commands));
  html=(doctor?doctorPage(doctor):'')+'<h3>工具執行檔<small>本工具實際使用的位置</small></h3>'+Object.entries(S.resolved).map(([k,p])=>pathRow(k+(S.windows?'.exe':''),p)).join('')+
   '<h3>PATH 搜尋順序<small>啟動時的快照，修改後請重開 py-cuff</small></h3>'+rows.map(p=>`<div class="line"><small>#${p.order}</small><div class="grow"><div class="wrap">${esc(p.path)}</div><span class="muted">${esc(p.commands.join('　'))}</span></div><span class="warn">${p.duplicate?'重複 ':''}${p.issue}</span>${rowActions(p.path)}</div>`).join('');
 }
 if(page==='dupes')html=duplicatePage();
 if(page==='jobs')html=jobs.filter(j=>hit(j.name,j.cmd,j.path)).map(j=>`<button class="line stretch" data-act="job" data-val="${j.id}"><div class="grow"><b>${esc(j.name)}　${fmt(j.time)}</b>${dim(j.path)}</div>${jobState(j)}${icon('arrow')}</button>`).join('')||blank('本次工作階段尚無符合的操作紀錄。');
 if(page==='jobs')html=changeHistory()+'<h3>本次工作階段</h3>'+html;
 $('#list').innerHTML=html;
}
function changeHistory(){
 const rows=changeLog.filter(e=>hit(e.project,e.action,e.label,...e.files,...e.packages.map(p=>p.name)));
 const version=(value,shared)=>esc(value||'—')+(shared?' <small>已共用</small>':'');
 return '<h3>環境變更紀錄<small>最近 50 筆 · 跨專案</small></h3>'+rows.map(e=>{
  const title=e.action==='external'?'其他時段觀察到的變更':esc(e.action);
  const details=e.packages.map(p=>'<div class="line"><b class="grow">'+esc(p.name)+'</b>'+
   version(p.before,p.from_shared)+' → '+version(p.after,p.to_shared)+'</div>').join('');
  return '<details class="change-row"><summary class="wrap"><b>'+esc(base(e.project))+' · '+title+'</b> '+
   esc(e.label)+' · '+fmt(e.time)+' · '+e.packages.length+' 個套件'+
   (e.exit_code?' <span class="warn">exit '+esc(String(e.exit_code))+'</span>':'')+
   '</summary><div class="grow">'+dim(e.project)+details+e.files.map(f=>dim('* '+f)).join('')+'</div></details>';
 }).join('');
}
async function go(next,keep=false){
 page=next;if(!keep){filter='all';q='';window.scrollTo(0,0)}
 chrome();$('#list').innerHTML=blank('正在讀取…');
 if(next==='records')records=await api('records');
 if(next==='shared'){
  if(sources?.some(id=>!env(id)))sources=null;
  union=await api('union',{selected:sources});
 }
 if(next==='cuda')gpu=await api('gpu');
 if(next==='path')doctor=await api('doctor');
 if(next==='dupes'){
  groups=await api('duplicates');
  const last=await api('auditStatus');
  if(last.token){lastAudit=last;auditToken=last.token;if(last.running)watchAudit().catch(fail)}
 }
 if(next==='jobs')[jobs,changeLog]=await Promise.all([api('jobs'),api('changes')]);
 if(page===next)render();
}

function profileRows(){
 if(!['all','project'].includes(filter))return '';
 return (S.profiles||[]).filter(p=>hit(p.path,env(p.id)?.name,p.toolkit)).map(p=>`<div class="line linked">${toolIcon('folder')}<div class="grow"><b>${esc(base(p.path))}　·　${esc(env(p.id)?.name||'環境已失效')}　${p.toolkit?'CUDA '+esc(base(p.toolkit)):''}</b>${dim(p.path)}</div>${btn('launch','開啟終端機','terminal',p.path,'soft')+ib('profile','編輯連結','edit',p.path)+ib('unlink','解除連結','x',p.path)}</div>`).join('');
}
function gpuPage(){
 const r=gpu.release, saved=S.aiRuntime?.path===r.path?S.aiRuntime:null;
 return `<div class="lab"><div class="caps">${S.windows?'WINDOWS x64':'LINUX'} / NVIDIA</div>
 <h2>Python ${esc(r.python)} · PyTorch ${esc(r.torch)} + ${esc(r.backend)}</h2>
 <p>CUDA Toolkit ${esc(r.cuda)} ${saved?' · '+esc(saved.gpu)+' · '+(S.shared===saved.id?'新專案預設環境':'已登錄'):''}</p>
 <div class="bar">${btn('runtime-install','並存安裝 GPU 環境','plus','','soft')}${saved?btn('runtime-check','驗證 GPU 環境','check')+btn('details','檢視環境','arrow',saved.id):''}</div></div>`+
 '<h3>顯示卡與驅動程式</h3>'+(gpu.gpus.map(([n,d,t,u,l,c])=>`<div class="gpu"><b>${esc(n)}</b><p>驅動 ${esc(d)}　·　驅動回報 CUDA ${esc(gpu.driverCuda||'—')}</p><p>VRAM　${esc(u)} / ${esc(t)} MiB　　使用率 ${esc(l)}%　　溫度 ${esc(c)} °C</p></div>`).join('')||blank('無法取得 NVIDIA 顯示卡狀態。'))+
 '<h3>CUDA Toolkit<small>依編譯器位置與 CUDA_PATH 辨識</small></h3>'+gpu.kits.map(k=>`<div class="line">${toolIcon('drive')}<div class="grow"><b>${esc(k.name)}　${k.active?'PATH 優先 ':''}${k.default?'CUDA_PATH ':''}${!k.compiler?'未找到 nvcc':''}</b>${dim(k.path)}</div>${rowActions(k.path)}${k.compiler?ib('kit','搭配環境開啟終端機','terminal',k.path):''}</div>`).join('')+
 Object.entries(gpu.variables).filter(([k])=>k==='CUDA_HOME'||k==='CUDA_PATH').map(([k,p])=>pathRow(k,p)).join('')+
 '<h3>環境內的 GPU 套件<small>只讀取版本資訊，尚未測試 GPU 執行能力</small></h3>'+
 gpu.libraries.filter(r=>hit(env(r.id)?.name,...r.libs.map(l=>l.name+l.version))).map(r=>`<button class="line stretch" data-act="details" data-val="${r.id}"><div class="grow"><b>${esc(env(r.id)?.name)} · Python ${esc(r.runtime.python)}　${r.runtime.backend==='cpu'?'torch CPU':r.torchCuda?'PyTorch CUDA '+esc(r.torchCuda):''}</b>${dim(env(r.id)?.path)}<div class="wrap">${esc(r.libs.map(l=>l.name+' '+l.version).join('　'))}</div></div>${icon('arrow')}</button>`).join('');
}
function openDlg(d,title,content,footer=''){
 d.innerHTML=`<div class="dialogTitle"><h2>${esc(title)}</h2>${ib('close','關閉','x')}</div><div class="inside">${content}</div>${footer?`<footer>${footer}</footer>`:''}`;
 if(!d.open)d.showModal();d.scrollTop=0;
}
const field=(l,body)=>`<label class="field">${l}${body}</label>`;
const input=(id,ph='',v='')=>`<input id="${id}" placeholder="${esc(ph)}" value="${esc(v)}">`;
const folderInput=(v,ph)=>`<div class="flex">${input('folder',ph,v)}${ib('browse','選擇資料夾','folder')}</div>`;
const options=(items,sel)=>items.map(([v,t])=>`<option value="${esc(v)}" ${v===sel?'selected':''}>${esc(t)}</option>`).join('');
const ok=(act,text='確定',v='')=>btn('close','取消')+btn(act,text,'',v,'primary');
const envSelect=(id,nullable=false)=>field('Python 環境',`<select id="eid">${nullable?'<option value="">沿用目前 PATH</option>':''}${options(S.envs.filter(e=>!e.issue).map(e=>[e.id,e.name+' · '+e.version+'　'+e.path]),id)}</select>`);
async function setup(action,value){
 const profile=action==='profile', p=S.profiles?.find(x=>x.path===value);
 const data=await api('gpu');
 openDlg(modal,profile?'連結現有環境':'開啟終端機',
 (profile?field('專案資料夾',folderInput(p?.path||(!env(value)?value:''),'選擇已存在的專案目錄')):'')+
 envSelect(p?.id||value,!profile)+field('CUDA Toolkit',`<select id="kit"><option value="">沿用目前 PATH</option>${options(data.kits.filter(k=>k.compiler).map(k=>[k.path,k.path]),p?.toolkit||value)}</select>`)+
 `<p class="note">${profile?'每個專案保留一組連結。共用同一環境的專案也會共用套件變更。既有連結會被更新，不改專案檔案。':'僅在新 CMD 視窗設定 PATH 與環境變數，不執行啟用腳本。請選擇信任的環境。'}</p>`,ok(profile?'saveProfile':'openTerminal',profile?'儲存連結':'開啟 CMD'));
}
function details(id){
 selected=env(id);const e=selected;
 if(!e)return toast('環境已變更，請重新整理。');
 const pins=S.pins.includes(id), profiles=(S.profiles||[]).filter(p=>p.id===id);
 openDlg(drawer,e.name,`<div class="flex">${badge(e.tool)}<b>Python ${esc(e.version||'—')}</b><div class="grow"></div>${btn('pin',pins?'已釘選':'釘選','pin',id,pins?'soft':'')}</div>
 ${e.issue?`<p class="warn">${esc(e.issue)}</p>`:''}
 <div class="bar">${btn('terminal','終端機','terminal',id,'primary')+btn('profile','連結專案','route',id)+btn('packages','套件管理','box',id)}</div>
 ${e.kind==='system'?btn('pythonUsage','查看依賴與解除安裝','route',id,'soft'):''}
 <h3>路徑</h3>${pathRow('Python 執行檔',e.exe)+pathRow('環境目錄',e.path)}${e.project!==e.path?pathRow('專案目錄',e.project):''}
 ${profiles.map(p=>pathRow('已連結專案',p.path)).join('')}
 <h3>設定檔 · ${e.files.length}</h3>${e.files.map(p=>fileRow({name:base(p),path:p})).join('')||blank('此目錄沒有辨識到設定檔。')}
 ${e.uvProject?'<h3>uv 專案</h3><div class="bar">'+btn('sync','依鎖定檔同步','reload')+btn('add','加入依賴','plus')+btn('drop','移除依賴','trash')+'</div>':''}
 <h3>環境工具</h3><div class="bar">${btn('check','檢查相依性','check')+btn('export','匯出依賴','down')+btn('snapshot','儲存快照','history')+btn('compare','比較環境','layers',id)+(e.kind==='venv'?btn('reuse','尋找可沿用環境','route',id):'')+(e.kind==='venv'&&e.id!==S.shared?btn('retire','清理舊環境','trash'):'')}</div>`);
}
async function showPkgs(id){
 selected=env(id);pkgs=await api('packages',{id});
 openDlg(drawer,selected.name+' · 套件管理',`<div class="bar">${btn('details','環境資訊','layers',id)+btn('install','安裝套件','plus','','primary')}${!pkgs.some(p=>p.name==='pip')&&selected.tool!=='uv'?btn('bootstrap','安裝 pip'):''}</div>
 ${dim(selected.path)}${selected.uvProject?'<p class="note">此處只改環境。要修改 pyproject.toml，請回「環境資訊」操作專案依賴。</p>':''}
 <div class="field">${input('pkgQuery','搜尋 '+pkgs.length+' 個套件')}</div><div id="pkgs"></div>`);
 $('#pkgQuery').oninput=packageRows;packageRows();
}
function packageRows(){
 const search=$('#pkgQuery').value.toLowerCase();
 $('#pkgs').innerHTML=pkgs.map((p,i)=>p.name.toLowerCase().includes(search)?`<div class="line"><div class="grow"><b>${esc(p.name)}</b>${dim(p.version)}</div>${badge(p.source==='pip'&&selected.tool==='uv'?'uv':p.source)}${ib('upgrade','更新','up',i)+ib('remove','移除','trash',i)}</div>`:'').join('')||blank('找不到套件');
}
async function preview(data){
 const e=env(data.id), {cmd}=await api('preview',data);
 pending={...data,cmd};
 const affected=(S.profiles||[]).filter(p=>p.id===e.id);
 const project=['sync','add','drop'].includes(data.action);
 openDlg(modal,'確認操作',`<b>${esc(e.name)} · Python ${esc(e.version)}</b><p class="wrap">${esc(e.path)}</p>
 <pre>${esc(cmd)}</pre>
 ${affected.length?`<p class="warn wrap">已連結專案　${esc(affected.map(p=>p.path).join('、'))}</p>`:''}
 <p class="note">${project?'此操作會同步專案環境，可能移除額外套件或更新 pyproject.toml 與 uv.lock。':e.kind==='system'||e.base?'這是主環境或獨立 Python，變更可能影響其他程式。':'只在信任這個環境與套件來源時執行。'}</p>`,ok('execute','執行指令'));
}
const jobState=j=>`<span class="badge ${j.state}">${({running:'執行中',done:'已完成',failed:'失敗'})[j.state]}</span>`;
function jobView(j){
 lastJob=j.id;
 openDlg(modal,j.name,jobState(j)+`<p class="wrap">${esc(j.path)}</p><pre>${esc(j.cmd)}</pre><pre id="log">${esc(j.log||'等待指令輸出…')}</pre>`,
 (j.download!==undefined?btn('download','下載 '+j.filename,'down','','primary'):'')+btn('close','關閉'));
 const log=$('#log');log.scrollTop=log.scrollHeight;
}
async function measure(index){
 const g=groups[index];openDlg(modal,g.name+' '+g.version,blank('正在量測套件清單內的檔案…'));
 const r=await api('audit',g);
 if(modal.open&&$('#modal .blank'))auditView(g,r,index);
}

async function action(a,v,el){
 switch(a){
 case 'updateNow':return refreshReleases({refresh:true});
 case 'selfUpdate':return installRelease(v);
 case 'pythonUsage':return showPythonUsage(v);
 case 'removePython':return removePython(v);
 case 'updateAuto':return refreshReleases({auto:!releaseInfo.auto});
 case 'language':
  english=(await api('language',{lang:english?'zh':'en'}))==='en';
  chrome();render();return;
 case 'plan':return planShared();
 case 'runtime-check':
 case 'runtime-install':{
  const install=a==='runtime-install',p=await api('preview',{action:a});
  pending={action:a,cmd:p.cmd};
  openDlg(modal,install?'並存安裝 GPU 環境':'驗證 GPU 環境',
   `<b>Python ${esc(p.python)} · torch ${esc(p.torch)}+${esc(p.backend)}</b>
    <p class="wrap">${esc(p.path)}</p><p class="wrap">${esc(p.toolkit)}</p>
    <p class="note">驗證會在 GPU 上執行矩陣乘法、反向傳播與卷積，再檢查 nvcc。</p>`+
    (install?'<p class="note">安裝會下載數 GB。工具鏈與 PyTorch 執行階段分開安裝，不更動系統驅動與舊專案連結。</p><label class="field"><input type="checkbox" id="runtimeDefault"> 作為新專案預設環境</label>':'')+
    `<pre id="runtimeCommand">${esc(p.cmd)}</pre>`,ok('execute','執行指令'));
  if(install)$('#runtimeDefault').onchange=e=>{
   pending.default=e.target.checked;pending.cmd=p.cmd+(pending.default?' --default':'');
   $('#runtimeCommand').textContent=pending.cmd;
  };
  return;
 }
 case 'switch':{
  const p=projectChoices().find(p=>p.path===v);
  return compareView({id:p.id},S.shared,p);
 }
 case 'commitLink':{
  const {project,target,reuse}=comparison;
  S=await api(reuse?'profile':'useShared',{...project,id:reuse?target:project.id,reviewed:true});
  modal.close();drawer.close();await go('home');return toast('已儲存快照並更新連結');
 }
 case 'reuse':return reuseView(v);
 case 'chooseReuse':{
  const toolkit=S.profiles?.find(p=>p.path===selected.project)?.toolkit||'';
  return compareView({id:selected.id},v,{path:selected.project,id:selected.id,toolkit},true);
 }
 case 'compare':return compareView({id:v},S.envs.find(e=>e.id!==v&&e.kind===env(v).kind)?.id||v);
 case 'compareRecord':return compareView({key:v},env(activeRecord.id)?.id||S.envs[0].id);
 case 'scope':return scopePicker();
 case 'pick':
  for(const box of modal.querySelectorAll('[name=src]')){
   box.checked=v==='all'||v==='torch'&&!!union.runtimes.find(r=>r.id===box.value)?.torch;
  }return;
 case 'applyScope':{
  const ids=Array.from(modal.querySelectorAll('[name=src]:checked'),box=>box.value);
  if(!ids.length)throw Error('請選擇來源環境。');
  sources=ids.length===S.envs.length?null:ids;modal.close();return go('shared',true);
 }
 case 'cleanPreview':return cleanPreview();
 case 'reviewRetire':selected=env(v);return action('retire',v);
 case 'inspectCopy':modal.close();return details(v);
 case 'verify':{
  const g=groups[Number(v)];
  lastAudit=await api('verify',{name:g.name,version:g.version});
  auditToken=lastAudit.token;render();progressView();return watchAudit();
 }
 case 'auditProgress':return progressView();
 case 'auditStop':await api('auditStop',{token:auditToken});return;
 case 'snapshot':await api('snapshot',{id:selected.id});drawer.close();return go('records');
 case 'record':return recordView(v);
 case 'restore':S=await api('restore',{key:v});drawer.close();return go('home');
 case 'saveRecord':{
  const link=document.createElement('a');link.href=URL.createObjectURL(new Blob([JSON.stringify(activeRecord,null,2)],{type:'application/json'}));link.download='py-cuff-'+activeRecord.key+'.json';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);return;
 }
 case 'retire':{
  const row=(await api('retirePreview')).find(r=>r.id===selected.id);
  if(!row||row.reason)throw Error(row?.reason||'環境已失效');
  return retireView(row);
 }
 case 'retireNow':S=await api('retire',{id:retirement.id,token:retirement.token,confirmation:$('#confirmPath').value,tested:$('#tested').checked});modal.close();drawer.close();return go('home');
 case 'page':return go(v);
 case 'stat':
  if(v==='versions'){filter='system';chrome();render();return}
  if(v==='issues'){filter='issues';chrome();render();return}
  return go(v);
 case 'refresh':S=await api('refresh');return go(page,true);
 case 'filter':filter=v;chrome();render();return;
 case 'recheck':return go('dupes',true);
 case 'details':return details(v);
 case 'packages':return showPkgs(v);
 case 'project':
  openDlg(drawer,base(v),pathRow('專案目錄',v)+`<div class="bar">${btn('profile','連結現有環境','route',v,'primary')+btn('create','建立環境','plus',v)}</div>`+S.configs.filter(f=>parent(f.path)===v).map(fileRow).join(''));return;
 case 'pin':S=await api('pin',{id:v});chrome();render();return details(v);
 case 'close':el.closest('dialog').close();return;
 case 'copy':await navigator.clipboard.writeText(v);return toast('已複製路徑');
 case 'folder':case 'edit':case 'variables':await api(a,{path:v});return;
 case 'browse':{
  const path=await api('browse');if(path)$('#folder').value=path+(document.querySelector('#kind')?sep()+'.venv':'');return;
 }
 case 'scan':
  openDlg(modal,'掃描環境與設定檔',field('掃描範圍',folderInput('','留空掃描所有本機固定磁碟'))+
  `<p class="note">預設順序　${esc(S.drives.join('　'))}<br>包含隱藏的虛擬環境。略過連結、套件目錄與無法存取的資料夾。可在掃描期間繼續瀏覽。</p>`,ok('startScan','開始掃描'));return;
 case 'startScan':await api('scan',{path:$('#folder').value});modal.close();scanActive=true;return poll();
 case 'stop':await api('stop');return;
 case 'tools':
  openDlg(modal,'工具執行檔', ['uv','conda'].map(k=>field(k+(S.windows?'.exe':''),input(k,S.resolved[k]||'未找到',S.tools[k]))).join('')+'<p class="note">只影響 py-cuff。留空使用自動偵測的位置。</p>',ok('saveTools','儲存'));return;
 case 'saveTools':S=await api('tools',{uv:$('#uv').value,conda:$('#conda').value});modal.close();return go(page,true);
 case 'profile':case 'kit':case 'terminal':return setup(a,v);
 case 'saveProfile':S=await api('profile',{path:$('#folder').value,id:$('#eid').value,toolkit:$('#kit').value});modal.close();drawer.close();return go('home');
 case 'openTerminal':await api('terminal',{id:$('#eid').value,toolkit:$('#kit').value});modal.close();return;
 case 'launch':{
  const p=S.profiles.find(x=>x.path===v);await api('terminal',{...p,project:v});return;
 }
 case 'unlink':openDlg(modal,'解除專案連結',`<p class="wrap">${esc(v)}</p><p>保留專案檔案與 Python 環境。</p>`,ok('confirmUnlink','解除連結',v));return;
 case 'confirmUnlink':S=await api('unlink',{path:v});modal.close();return go('home');
 case 'measure':return measure(v);
 case 'create':
  openDlg(modal,'建立環境',field('建立方式','<select id="kind"><option value="uv">uv venv</option><option value="venv">Python venv</option><option value="conda">Conda</option></select>')+
  field('新環境的完整路徑',folderInput(v?v+sep()+'.venv':'','選擇專案目錄，預設使用 .venv'))+
  envSelect(S.envs.find(e=>e.name==='Python310')?.id||S.envs.find(e=>e.current)?.id)+field('Conda Python 版本',input('ver','3.12','3.12')),ok('createPreview','預覽指令'));
  $('#kind').onchange=()=>{$('#eid').parentElement.hidden=$('#kind').value==='conda';$('#ver').parentElement.hidden=$('#kind').value!=='conda'};
  if(!S.resolved.uv)$('#kind').value='venv';$('#kind').onchange();return;
 case 'createPreview':return preview({action:'create',kind:$('#kind').value,target:$('#folder').value.trim(),id:$('#eid').value,version:$('#ver').value});
 case 'add':case 'drop':case 'install':
  openDlg(modal,({add:'加入專案依賴',drop:'移除專案依賴',install:'安裝套件'})[a],
  field('套件名稱',input('name','例如 numpy'))+(a==='install'?field('版本（選填）',input('ver','留空由套件管理器選擇'))+
   (selected.kind==='conda'?field('使用工具','<select id="source"><option value="conda">Conda</option><option value="pip">pip</option></select>'):''):''),ok('pkgPreview','預覽指令',a));return;
 case 'pkgPreview':return preview({action:v,id:selected.id,name:$('#name').value.trim(),source:$('#source')?.value||'pip',version:$('#ver')?.value||''});
 case 'upgrade':case 'remove':return preview({action:a,id:selected.id,name:pkgs[v].name,source:pkgs[v].source});
 case 'sync':case 'export':case 'check':case 'bootstrap':return preview({action:a,id:selected.id});
 case 'execute':{
  const j=await api('run',pending);drawer.close();jobView(j);return;
 }
 case 'job':jobView(jobs.find(j=>j.id===v));return;
 case 'download':{
  const j=(await api('jobs')).find(j=>j.id===lastJob), link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([j.download],{type:'text/plain'}));link.download=j.filename;link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);return;
 }
 }
}
async function poll(){
 const r=await api('status'),s=r.scan,j=r.latest;
 if(s.active){
  scanActive=true;$('#scan').innerHTML=`<div class="line"><div class="grow">已掃描 ${s.folders.toLocaleString()} 個目錄 · 找到 ${s.found} 個候選位置${dim(s.path)}</div>${btn('stop','停止')}</div>`;
 }else if(scanActive){
  scanActive=false;$('#scan').innerHTML='';
  toast(s.error||`${s.cancelled?'掃描停止':'掃描完成'}，無法讀取 ${s.errors||0} 個目錄`);
 }
 if(j&&lastJob===j.id&&modal.open&&$('#log')&&$('#modal .running'))jobView(j);
 if(j&&j.state!=='running'&&page==='jobs'&&jobs[0]?.state==='running')await go(page,true);
 if(r.revision!==S.revision){S=await api('state');await go(page,true)}
}
function fail(e){
 const d=modal.open?modal:drawer.open?drawer:null;
 if(d){
  d.querySelector('.error')?.remove();const p=document.createElement('p');p.className='error';p.textContent=e.message;d.querySelector('.inside').append(p);p.scrollIntoView({block:'nearest'});
 }else toast(e.message);
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-act]');if(!b)return;
 action(b.dataset.act,b.dataset.val,b).catch(fail);
});
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&e.target.classList.contains('item'))e.target.click();
 if(e.key==='/'&&!drawer.open&&!modal.open&&e.target.tagName!=='INPUT'){e.preventDefault();$('#query').focus()}
});
document.addEventListener('input',e=>{if(e.target.id==='rules')rules=e.target.value;if(e.target.id==='basePy')sharedPython=e.target.value;if(e.target.id==='query'){q=e.target.value;render()}});
async function start(){
 S=await api('state');english=S.lang==='en';
 const words=S.translations;
 dictionary={words,pattern:new RegExp(Object.keys(words).sort((a,b)=>b.length-a.length).map(k=>k.replace(/[.*+?^$()|[\]\\]/g,'\\$&')).join('|'),'g')};
 backend=S.sharedSettings?.backend||'';localCache=!!S.sharedSettings?.local;
 sources=S.sharedSettings?.selected||null;sharedPython=S.sharedSettings?.python;
 await go('home');
 refreshReleases().catch(fail);
 setInterval(()=>refreshReleases().catch(fail), 3600000);
 async function tick(){
  try{if(!updatingApp)await poll()}catch(e){if(!updatingApp)toast('連線中斷，請確認 py-cuff 仍在執行。')}
  setTimeout(tick,scanActive||$('#modal .running')||page==='jobs'?1200:6500);
 }
 tick();
}

function sharedPage(){
 const active=env(S.shared);
 const candidates=S.envs.filter(e=>e.kind!=='venv'&&!e.issue).sort((a,b)=>b.version.localeCompare(a.version,'en',{numeric:true}));
 const standard=candidates.filter(e=>!e.path.toLowerCase().includes('claude')&&(/^(python\d+|cpython-)/i.test(e.name)));
 const recommended=standard[0]||candidates[0];
 const known=Object.keys(union.items);
 return labPanel()+
 (active?`<div class="line">${toolIcon('layers')}<div class="grow"><b>Python ${esc(active.version)} · 目前共用環境</b>${dim(active.exe)}</div>${btn('details','檢視環境','arrow',active.id)}</div>`:'')+
 `<div class="panel"><p>從 ${runtimes().length} 個環境彙整出 ${known.length} 個 Python 套件。由 uv 在 Python 版本、專案需求和相依性允許的範圍內，優先選用最新版。</p>
 <details><summary>套件來源與例外</summary><p>僅安裝有相容 wheel 的套件。略過 Conda 原生元件與管理工具。直接引用網址或本機檔案的套件不會自動上網尋找同名替代品。</p>
 <p class="wrap">${esc(union.excluded.join('、')||'沒有額外排除項目')}</p></details>
 <details><summary>檢視套件名稱與已安裝版本</summary><pre>${esc(known.map(n=>n+'   '+union.items[n].join(', ')).join('\n'))}</pre></details>
 ${field('共用環境的 Python',`<select id="basePy">${options(candidates.map(e=>[e.id,e.version+'　'+e.path]),sharedPython||recommended?.id)}</select>`)}
 <details ${rules?'open':''}><summary>遇到衝突時指定版本或排除套件</summary>
 <p>每行一條，例如 numpy==1.26.4 或 -numpy。排除只取消直接要求，其他套件仍可能依賴它。</p>
 <textarea id="rules" rows="4" placeholder="預設交給 uv 解析">${esc(rules)}</textarea></details>
 ${btn('plan','預覽建立與更新','layers','','primary')}</div>
 <h3>專案切換<small>保留原環境，僅更新 py-cuff 連結</small></h3>`+
 projectChoices().filter(p=>hit(p.path,env(p.id)?.name)).map(p=>`<div class="line"><div class="grow"><b>${esc(base(p.path))} · ${p.id===S.shared?'已共用':esc(env(p.id)?.name||'路徑失效')}</b>${dim(p.path)}</div>${p.id===S.shared?btn('launch','開啟終端機','terminal',p.path):active?btn('switch','切換至超集合','route',p.path):''}</div>`).join('');
}
function projectChoices(){
 const projects=(S.profiles||[]).slice();
 for(const e of S.envs)if(e.kind==='venv'&&e.path!==e.project&&!projects.some(p=>p.path===e.project))projects.push({path:e.project,id:e.id,toolkit:''});
 return projects;
}
async function planShared(){
 sharedPython=$('#basePy').value;rules=$('#rules').value;
 const data={id:sharedPython,action:'shared',rules,selected:sources,backend,local:localCache};
 const p=await api('preview',data);
 pending={...data,tag:p.tag,cmd:p.cmd,specs:p.specs};
 openDlg(modal,'確認建立共用超集合',`<div class="pills"><span>${p.count} 個套件</span><span>${esc(p.backend||"uv")} · hardlink</span></div>${dim(p.target)}<p>確認後由 uv 向套件來源查詢名稱並下載套件，可能佔用大量磁碟空間。請先核對私人套件名稱及來源。</p>
 <p class="note">新版只供新專案預設使用。既有專案需另按「切換至超集合」，原環境會保留。</p>
 <details><summary>專案版本限制 · ${p.constraints.length}</summary><pre>${esc(p.constraints.join('\n')||'無')}</pre></details>
 <details ${p.issues.length?'open':''}><summary>需保留個別設定 · ${p.issues.length}</summary>${p.issues.map(x=>`<p class="wrap">${esc(x.path)}　${esc(x.reasons.join('、'))}</p>`).join('')}</details>
 <details><summary>核對套件清單</summary><pre>${esc(p.specs)}</pre></details>
 <details><summary>檢視指令</summary><pre>${esc(p.cmd)}</pre></details>`,ok('execute','建立並檢查'));
}
function historyPage(){
 return '<h3>環境快照<small>僅保存版本清單與連結，不含套件檔案</small></h3>'+records.filter(r=>hit(r.name,r.path,r.version,r.reason,r.exe)).map(r=>`<button class="line stretch" data-act="record" data-val="${r.key}">${toolIcon('history')}<div class="grow"><b>${esc(r.name)}　·　${esc(r.reason)}</b>${dim(r.path)}</div><small>${r.count} 個套件　${fmt(r.time)}</small>${icon('arrow')}</button>`).join('');
}
async function recordView(key){
 const r=await api('record',{key});activeRecord=r;
 openDlg(drawer,r.name+' · '+r.reason,pathRow('專案',r.path)+pathRow('原始 Python '+r.version,r.exe)+(r.replacement?pathRow('保留的環境',r.replacement):'')+(r.toolkit?pathRow('CUDA Toolkit',r.toolkit):'')+
 '<p class="note">切回只還原專案連結，套件內容須以原環境現況為準。環境已移除時只可下載清單。</p>'+
 '<div class="bar">'+btn('saveRecord','下載 JSON','down')+btn('compareRecord','比較環境','layers',key)+(env(r.id)&&r.path!==env(r.id).path?btn('restore','切回原環境','history',key):'')+'</div>'+
 `<pre>${esc(r.packages.map(p=>p.name+'=='+p.version+'  ['+p.source+']').join('\n'))}</pre>`);
}
function retireView(row){
 retirement=row;
 openDlg(modal,'移至資源回收筒',`<b>保留的環境</b><p class="wrap">${esc(row.target)}</p>
 <h3>要回收的環境 · ${row.count} 個套件</h3>${pathRow('原環境路徑',selected.path)}
 <p class="note">回收前會保存並核對原環境的版本清單。整個舊目錄都會移走，快照無法還原檔案。請先完成測試並關閉使用舊環境的程式。</p>
 <label><input type="checkbox" id="tested"> 我已改用保留的環境完成測試並備份資料</label>
 ${field('輸入要回收的環境完整路徑',input('confirmPath'))}`,ok('retireNow','移至資源回收筒'));
}

document.addEventListener('DOMContentLoaded',()=>start().catch(fail));
