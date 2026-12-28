const paths = {
 grid:'<rect x="3" y="3" width="7" height="7" rx="2"/><rect x="14" y="3" width="7" height="7" rx="2"/><rect x="3" y="14" width="7" height="7" rx="2"/><rect x="14" y="14" width="7" height="7" rx="2"/>',
 layers:'<path d="m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
 sliders:'<path d="M4 6h9m4 0h3M4 12h3m4 0h9M4 18h11m4 0h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
 folder:'<path d="M3 7a2 2 0 0 1 2-2h5l2 3h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
 plug:'<path d="m8 3 3 4m3-6 3 4M7 9l8-6 3 4-8 6a5 5 0 0 1-7-1m7 1-4 5m-2 1 2-1"/>',
 settings:'<circle cx="12" cy="12" r="3"/><path d="m9 3 1-1h4l1 3 3 1 3 1 1 4-2 2v3l-2 3-3-1-2 2h-4l-1-3-3-1-3-1-1-4 2-2V6l2-3Z" transform="translate(1 1) scale(.92)"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 upload:'<path d="M12 16V4m-5 5 5-5 5 5M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3"/>',
 spark:'<path d="m12 2 2.6 7.4L22 12l-7.4 2.6L12 22l-2.6-7.4L2 12l7.4-2.6L12 2Z"/>',
 image:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="16" cy="8" r="2"/><path d="m3 17 5-6 5 5 3-3 5 5"/>',
 package:'<path d="m12 3 9 5v9l-9 5-9-5V8l9-5Zm-9 5 9 5 9-5m-9 5v9M7 5l9 5"/>',
 refresh:'<path d="M20 7v5h-5M4 17v-5h5m-4-3a8 8 0 0 1 14-3l1 6M4 12l1 6a8 8 0 0 0 14-3"/>'
};
document.querySelectorAll('[data-icon]').forEach(el => {el.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true">'+(paths[el.dataset.icon]||'')+'</svg>';});
const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];
const appUrl = path => (window.GRAVITY_BASE || '') + path;
const fa = n => Number(n).toLocaleString('fa-IR');
const esc = s => String(s ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let state = {settings:{},items:[],configured:{}}, selected = new Set(), editing = null, busy = false, toastTimer;
const labels = {home:'داشبورد',queue:'صف محصولات',fields:'فیلدهای ووکامرس',cloning:'تکثیر محصولات',files:'مرورگر هاست',connections:'اتصال‌ها',diagnostics:'تست اتصال‌ها',settings:'تنظیمات پردازش'};
const fieldLabels = {name:'نام محصول',description:'توضیحات',short_description:'توضیحات کوتاه',slug:'نامک',regular_price:'قیمت',sale_price:'قیمت فروش ویژه',categories:'دسته‌ها',tags:'برچسب‌ها',images:'تصاویر',attributes:'ویژگی‌ها',downloadable:'قابل دانلود',downloads:'فایل‌های دانلود',virtual:'مجازی',weight:'وزن',dimensions:'ابعاد',sku:'شناسه کالا',status:'وضعیت',type:'نوع محصول',meta_data:'فراداده',manage_stock:'مدیریت موجودی',stock_quantity:'تعداد موجودی',stock_status:'وضعیت موجودی',shipping_class:'کلاس حمل‌ونقل',tax_status:'وضعیت مالیات',featured:'ویژه',catalog_visibility:'نمایش در کاتالوگ'};
const core = new Set(['name','description','short_description','slug','regular_price','categories','tags','images','downloadable','downloads','status','type','meta_data']);
function toast(msg,bad=false){const t=$('#toast');t.textContent=msg;t.className='show'+(bad?' bad':'');clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.className='',4200);}
async function api(url, data, method='POST'){
 const opts={method}; if(data instanceof FormData) opts.body=data;
 else if(data!==undefined){opts.headers={'Content-Type':'application/json'};opts.body=JSON.stringify(data);}
 const r=await fetch(appUrl(url),opts); let out; try{out=await r.json();}catch{throw Error('پاسخ برنامه قابل خواندن نیست.');}
 if(!r.ok) throw Error(out.error||'عملیات انجام نشد.'); return out;
}
async function run(fn){if(busy){toast('عملیات قبلی هنوز در حال اجراست.');return;}busy=true;document.body.style.cursor='progress';try{await fn();}catch(e){toast(e.message,true);}finally{busy=false;document.body.style.cursor='';}}
function view(name){$$('.view').forEach(el=>el.classList.toggle('hidden',el.id!==name));$$('.nav').forEach(el=>el.classList.toggle('active',el.dataset.view===name));$('#crumb').textContent=labels[name];if(name==='queue')renderQueue();if(name==='fields')renderFields();if(name==='cloning')fillCloneSettings();window.scrollTo(0,0);}
$$('.nav').forEach(b=>b.onclick=()=>view(b.dataset.view));
async function reload(){state=await api('/api/state',undefined,'GET');selected=new Set([...selected].filter(id=>state.items.some(i=>i.id===id)));renderQueue();fillForms();renderFields();renderConnections();}
function renderConnections(){
 const names={wp:'ووکامرس',media:'رسانه وردپرس',ai:'OpenAI',ftp:'هاست'};
 $('#connectionChips').innerHTML=Object.entries(names).map(([k,n])=>'<span class="connection-chip '+(state.configured[k]?'ready':'')+'"><i></i>'+n+'</span>').join('');
}
$('#openConnections').onclick=()=>view('connections');
function fillForms(){
 const s=state.settings;
 for(const form of [$('#connectionForm'),$('#settingsForm')]){
  for(const el of form.elements){if(!el.name)continue;if(el.type==='checkbox')el.checked=s[el.name]===undefined?true:!!s[el.name];else if(s[el.name]!==undefined)el.value=s[el.name];}
 }
 $('#stampState').textContent=s.watermark_png?'واترمارک PNG فعال':'واترمارک متنی فعال';updateOutputs();
}
function updateOutputs(){$$('#settingsForm input[type=range]').forEach(el=>el.nextElementSibling.textContent=fa(el.value));}
$('#settingsForm').addEventListener('input',updateOutputs);
function formValues(form){const obj={};for(const el of form.elements){if(!el.name)continue;obj[el.name]=el.type==='checkbox'?el.checked:el.value;}return obj;}
for(const form of [$('#connectionForm'),$('#settingsForm')])form.onsubmit=e=>{e.preventDefault();run(async()=>{state=await api('/api/settings',formValues(form));fillForms();toast('تنظیمات ذخیره شد.');});};
$('#stampFile').onchange=e=>{if(!e.target.files[0])return;const f=new FormData();f.append('file',e.target.files[0]);run(async()=>{state=await api('/api/watermark',f);fillForms();toast('واترمارک PNG ذخیره شد.');});};
$('#clearStamp').onclick=()=>run(async()=>{state=await api('/api/settings',{watermark_png:''});fillForms();toast('واترمارک متنی فعال شد.');});
const fileInput=$('#fileInput');
$$('[data-upload]').forEach(b=>b.onclick=e=>{e.stopPropagation();fileInput.click();});
const drop=$('#dropzone');drop.onclick=()=>fileInput.click();drop.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();fileInput.click();}};
for(const ev of ['dragenter','dragover'])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.add('drag');});
for(const ev of ['dragleave','drop'])drop.addEventListener(ev,e=>{e.preventDefault();drop.classList.remove('drag');});
drop.addEventListener('drop',e=>uploadFiles([...e.dataTransfer.files]));
fileInput.onchange=()=>{uploadFiles([...fileInput.files]);fileInput.value='';};
function uploadFiles(files){if(!files.length)return;run(async()=>{
 let count=0,failed=[];
 for(let i=0;i<files.length;i+=5){
  const fd=new FormData();files.slice(i,i+5).forEach(f=>fd.append('files',f));
  const r=await api('/api/upload',fd);count+=r.items.length;
  for(const it of r.items){
   if(state.settings.auto_clone && state.configured.wp){
    try{
     toast('تکثیر محصول برای '+it.filename);
     await api('/api/items/'+it.id+'/clone',{});
     if(state.configured.ai)await api('/api/items/'+it.id+'/generate',{});
    }catch(e){failed.push(it.filename+' · '+e.message);}
   }
  }
  toast('ورود تصاویر: '+fa(count)+' از '+fa(files.length));
 }
 await reload();view('queue');
 toast(failed.length?fa(failed.length)+' مورد نیازمند بررسی · '+failed[0]:fa(count)+' تصویر به صف اضافه شد.',!!failed.length);
});}
const statusNames={new:'جدید',review:'آماده بازبینی',published:'پیش‌نویس وردپرس'};
function renderQueue(){
 $('#navCount').textContent=fa(state.items.length);
 const q=($('#search').value||'').toLowerCase();
 const rows=state.items.filter(i=>(i.title+' '+i.filename).toLowerCase().includes(q));
 $('#queueList').innerHTML=rows.length?rows.map(i=>'<div class="queue-row"><input type="checkbox" class="pick" data-id="'+i.id+'" '+(selected.has(i.id)?'checked':'')+'><img class="thumb" src="'+appUrl('/files/'+esc(i.webp||i.original))+'" alt=""><div class="row-info"><strong>'+esc(i.title)+'</strong><small dir="auto">'+esc(i.filename)+'</small></div><span class="badge">'+esc(statusNames[i.status]||i.status)+'</span><button class="secondary edit" data-id="'+i.id+'">بازبینی</button><button class="secondary remove" data-id="'+i.id+'" aria-label="حذف">×</button></div>').join(''):'<div class="empty">محصولی در صف نیست. تصاویر را اضافه کنید.</div>';
 $$('.queue-row').forEach((row,index)=>{
  const it=rows[index];
  if(it.status==='published' && it.template_missing?.length){
   const note=document.createElement('small');note.className='subtle';
   note.textContent=fa(it.template_missing.length)+' فیلد تکمیل‌نشده';
   row.querySelector('.row-info').appendChild(note);
  }
  if(it.remote_status==='trash' && it.clone_id){
   const restore=document.createElement('button');restore.className='secondary';restore.textContent='بازیابی پیش‌نویس';
   restore.onclick=()=>{
    if(!confirm('نسخه '+it.clone_id+' از زباله‌دان وردپرس به پیش‌نویس برگردد؟'))return;
    run(async()=>{await api('/api/items/'+it.id+'/restore-draft',{});await reload();toast('پیش‌نویس بازیابی شد.');});
   };
   row.insertBefore(restore,row.querySelector('.remove'));
  }
  if(!it.clone_ready && (!it.product_id || it.clone_id)){
   const button=document.createElement('button');button.className='secondary';button.textContent=it.clone_id?'ادامه تکثیر':'تکثیر';
   button.onclick=()=>run(async()=>{
    try{
     await api('/api/items/'+it.id+'/clone',{});
     if(state.configured.ai)await api('/api/items/'+it.id+'/generate',{});
     toast('پیش‌نویس آماده شد.');
    }finally{await reload();}
   });
   row.insertBefore(button,row.querySelector('.remove'));
  }
  if(it.clone_id && it.product_id===it.clone_id && it.wp_site){
   const a=document.createElement('a');a.className='secondary preview-link';a.href=appUrl('/preview/'+it.id);a.target='_blank';a.rel='noopener';a.textContent='پیش‌نمایش ذخیره‌شده';row.insertBefore(a,row.querySelector('.remove'));
   const w=document.createElement('a');w.className='secondary preview-link';w.href=it.wp_site.replace(/\/$/,'')+'/wp-admin/post.php?post='+encodeURIComponent(it.clone_id)+'&action=edit';w.target='_blank';w.rel='noopener';w.textContent='ویرایش در وردپرس';row.insertBefore(w,row.querySelector('.remove'));
  }
 });
 $$('.pick').forEach(el=>el.onchange=()=>{el.checked?selected.add(el.dataset.id):selected.delete(el.dataset.id);countSelected();});
 $$('.edit').forEach(el=>el.onclick=()=>openEditor(el.dataset.id));
 $$('.remove').forEach(el=>el.onclick=()=>{if(confirm('این تصویر و اطلاعات محلی آن حذف شود؟'))run(async()=>{await api('/api/items/'+el.dataset.id,undefined,'DELETE');await reload();toast('از صف حذف شد.');});});
 countSelected();
}
function countSelected(){$('#selectedCount').textContent=fa(selected.size)+' انتخاب شده';}
$('#search').oninput=renderQueue;
$('#selectAll').onclick=()=>{if(selected.size===state.items.length)selected.clear();else state.items.forEach(i=>selected.add(i.id));renderQueue();};
const actionNames={generate:'تولید محتوا',render:'ساخت WebP',transfer:'ارسال ZIP',publish:'ساخت پیش‌نویس'};
$$('[data-bulk]').forEach(b=>b.onclick=()=>{
 const action=b.dataset.bulk;if(!selected.size){toast('ابتدا محصولات را انتخاب کنید.');return;}
 if(['transfer','publish'].includes(action)&&!confirm(actionNames[action]+' برای '+fa(selected.size)+' محصول انجام شود؟'))return;
 run(async()=>{let ok=0,failed=[];for(const id of [...selected]){try{await api('/api/items/'+id+'/'+action,{});ok++;toast(actionNames[action]+' · '+fa(ok)+' از '+fa(selected.size));}catch(e){failed.push(e.message);}}await reload();toast(fa(ok)+' موفق، '+fa(failed.length)+' ناموفق'+(failed.length?' · '+failed[0]:''),!!failed.length);});
});
let stopRequested=false;
$('#stopBatch').onclick=()=>{stopRequested=true;$('#batchMessage').textContent='پس از پایان محصول فعلی متوقف می‌شود.';};
$('#fullBatch').onclick=()=>{
 if(!selected.size){toast('ابتدا محصولات را انتخاب کنید.');return;}
 if(!Object.values(state.configured).every(Boolean)){toast('اتصال‌های ووکامرس، رسانه، OpenAI و هاست را تنظیم کنید.',true);return;}
 if(!confirm('برای محصولات انتخاب‌شده محتوا تولید شود، ZIP به هاست برود و پیش‌نویس در ووکامرس ساخته شود؟'))return;
 run(async()=>{
  stopRequested=false;$('#batchProgress').classList.remove('hidden');let done=0,failed=[];
  try{
   const ids=[...selected];for(const id of ids){
    if(stopRequested)break;
    let it=state.items.find(i=>i.id===id);if(!it||it.status==='published'){done++;continue;}
    try{
     for(const action of ['generate','render','transfer','publish']){
      if(action==='generate'&&it.generated&&it.template_plan?.generation_revision===4)continue;
      if(action==='transfer'&&it.transferred)continue;
      $('#batchMessage').textContent=fa(done+1)+' از '+fa(ids.length)+' · '+actionNames[action]+' · '+it.filename;
      it=await api('/api/items/'+id+'/'+action,{});
     }
    }catch(e){failed.push(it.filename+' · '+e.message);}
    done++;
   }
  }finally{$('#batchProgress').classList.add('hidden');await reload();}
  const incomplete=[...selected].filter(id=>state.items.find(i=>i.id===id&&i.status==='published'&&i.template_missing?.length)).length;
  toast(fa(done-failed.length)+' پردازش شد، '+fa(failed.length)+' ناموفق'+(incomplete?' · '+fa(incomplete)+' پیش‌نویس دارای فیلد تکمیل‌نشده':'')+(stopRequested?' · متوقف شد':'')+(failed.length?' · '+failed[0]:''),!!failed.length);
 });
};
function openEditor(id){
 editing=id;const it=state.items.find(i=>i.id===id);if(!it)return;
 $('#editPublishStatus').textContent='';$('#editPublishStatus').className='check-detail';
 const linked=!!(it.clone_id && it.product_id===it.clone_id);
 $('#editPublish').textContent=linked?'به‌روزرسانی پیش‌نویس وردپرس':'ارسال به وردپرس به‌عنوان پیش‌نویس';
 $('#pullDraft').hidden=!linked;
 $('#replaceImageBox').hidden=!linked;
 $('#matchedExamples').textContent=it.clone_reference?'الگوی تکثیرشده: '+it.clone_reference.name+' · شناسه پیش‌نویس '+(it.clone_id||''):'هنوز محصولی تکثیر نشده است.';
 const f=$('#editForm');for(const el of f.elements){if(!el.name)continue;let v=it[el.name];if(el.type==='checkbox'){el.checked=!!v;continue;}if(['extra','product_meta','template_values'].includes(el.name))v=JSON.stringify(v||{},null,2);else if(Array.isArray(v))v=v.join(el.name==='download_urls'?'\n':', ');el.value=v??'';}
 $('#siteDetailsHtml').value=(it.product_meta||{}).faraz_more_details||'';
 $('#siteDetailsBox').hidden=!(it.template_plan?.meta_keys||[]).includes('faraz_more_details');
 $('#externalUrlBox').hidden=$('#externalButtonBox').hidden=it.template_plan?.product_type!=='external';
 $('#editorProductType').textContent=it.template_plan?.product_type==='external'?'محصول خارجی':'محصول ساده';
 showVisual();renderEditorFields(it);renderEditorCategories(it);
 $('#editImage').src=appUrl('/files/'+(it.webp||it.original))+'?t='+Date.now();$('#editor').showModal();
 renderTemplateInputs(it);
 $('#templateLayout').textContent=it.template_plan?'فیلدهای الگو: '+it.template_plan.fields.join('، '):'';
}
function safeRich(html){
 const doc=new DOMParser().parseFromString(html||'','text/html');
 const allowed=new Set(['P','BR','B','STRONG','I','EM','UL','OL','LI','H2','H3','H4','BLOCKQUOTE','A','DIV','SPAN']);
 function clean(el){for(const node of [...el.children]){if(['SCRIPT','STYLE','IFRAME'].includes(node.tagName)){node.remove();continue;}clean(node);if(!allowed.has(node.tagName)){node.replaceWith(...node.childNodes);continue;}for(const a of [...node.attributes]){if(!(node.tagName==='A'&&a.name==='href'&&/^https?:\/\//i.test(a.value)))node.removeAttribute(a.name);}}}
 clean(doc.body);return doc.body.innerHTML;
}
function showVisual(){
 $('#visualDescription').innerHTML=safeRich($('#descriptionHtml').value);
 $('#visualDescription').classList.remove('hidden');$('#descriptionHtml').classList.add('hidden');
 $('#visualTab').classList.add('active');$('#htmlTab').classList.remove('active');
}
$('#visualDescription').oninput=()=>$('#descriptionHtml').value=safeRich($('#visualDescription').innerHTML);
$('#visualTab').onclick=showVisual;
$('#htmlTab').onclick=()=>{$('#visualDescription').classList.add('hidden');$('#descriptionHtml').classList.remove('hidden');$('#htmlTab').classList.add('active');$('#visualTab').classList.remove('active');};
function renderEditorCategories(it){
 const cats=state.settings.wp_categories||[];
 $('#editCategories').innerHTML=cats.map(c=>'<label class="check"><input type="checkbox" class="editCat" value="'+c.id+'" '+((it.categories||[]).map(Number).includes(c.id)?'checked':'')+'> '+esc(c.name)+'</label>').join('');
 $$('.editCat').forEach(el=>el.onchange=()=>{$('#editForm [name=categories]').value=$$('.editCat:checked').map(e=>e.value).join(', ');});
}
function renderEditorFields(it){
 const keys=state.settings.field_keys||[], fields=(state.settings.wp_schema||[]).filter(f=>keys.includes(f.key)&&!core.has(f.key));
 $('#extraFields').innerHTML=fields.map(f=>{
  const val=(it.extra||{})[f.key];let type=Array.isArray(f.type)?f.type[0]:f.type;let control;
  if(type==='boolean')control='<select data-extra="'+esc(f.key)+'" data-type="boolean"><option value="">انتخاب کنید</option><option value="true" '+(val===true?'selected':'')+'>بله</option><option value="false" '+(val===false?'selected':'')+'>خیر</option></select>';
  else if(type==='array'||type==='object')control='<textarea data-extra="'+esc(f.key)+'" data-type="json" dir="ltr" rows="2">'+esc(val===undefined?'':JSON.stringify(val))+'</textarea>';
  else control='<input data-extra="'+esc(f.key)+'" data-type="'+esc(type)+'" value="'+esc(val??'')+'">';
  return '<label class="title-label">'+esc(fieldLabels[f.key]||f.key)+control+'</label>';
 }).join('');
}
function editorValues(){
 const data=formValues($('#editForm'));data.tags=data.tags.split(/[,،]/).map(s=>s.trim()).filter(Boolean);data.categories=data.categories.split(/[,،]/).map(s=>Number(s.trim())).filter(n=>Number.isInteger(n)&&n>0);
 try{data.extra=JSON.parse(data.extra||'{}');if(!data.extra||Array.isArray(data.extra)||typeof data.extra!=='object')throw Error();
  data.product_meta=JSON.parse(data.product_meta||'{}');if(!data.product_meta||Array.isArray(data.product_meta)||typeof data.product_meta!=='object')throw Error();
  if(!$('#siteDetailsBox').hidden && ($('#siteDetailsHtml').value || 'faraz_more_details' in data.product_meta))
   data.product_meta.faraz_more_details=$('#siteDetailsHtml').value;
  data.template_values=JSON.parse(data.template_values||'{}');if(!data.template_values||Array.isArray(data.template_values)||typeof data.template_values!=='object')throw Error();
  for(const el of $$('[data-template-key]')){if(el.value.trim())data.template_values[el.dataset.templateKey]=el.value.trim();}
  data.download_urls=data.download_urls.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
  for(const el of $$('[data-extra]')){if(!el.value){delete data.extra[el.dataset.extra];continue;}let v=el.value;const t=el.dataset.type;if(t==='json')v=JSON.parse(v);else if(t==='boolean')v=v==='true';else if(t==='integer'||t==='number'){v=Number(v);if(!Number.isFinite(v))throw Error();}data.extra[el.dataset.extra]=v;}
 }catch{throw Error('مقدار فیلدهای تکمیلی یا JSON معتبر نیست.');}return data;
}
$('#closeEditor').onclick=()=>$('#editor').close();
$('#pullDraft').onclick=()=>{
 if(!confirm('اطلاعات محلی این محصول با آخرین نسخه ذخیره‌شده در وردپرس جایگزین شود؟'))return;
 run(async()=>{
  const result=await api('/api/items/'+editing+'/pull-draft',{});
  await reload();$('#editor').close();openEditor(result.id);toast('آخرین نسخه از وردپرس دریافت شد.');
 });
};
$('#editForm').onsubmit=e=>{e.preventDefault();run(async()=>{
 const data=editorValues();
 await api('/api/items/'+editing+'/edit',data);$('#editor').close();await reload();toast('تغییرات ذخیره شد.');
});};
$('#editPublish').onclick=()=>{
 if(!$('#editForm').reportValidity())return;
 if(!confirm('تغییرات ذخیره و محصول به‌صورت پیش‌نویس واقعی به وردپرس ارسال شود؟'))return;
 run(async()=>{
  const button=$('#editPublish'),label=button.textContent;
  button.disabled=true;button.textContent='در حال ارسال…';
  const status=$('#editPublishStatus');status.className='check-detail';status.textContent='در حال ذخیره و ارسال پیش‌نویس…';
  try{
   const data=editorValues();
   await api('/api/items/'+editing+'/edit',data);
   const result=await api('/api/items/'+editing+'/publish',{});
   $('#editor').close();await reload();view('queue');
   toast('پیش‌نویس وردپرس ذخیره و بازخوانی شد. شناسه: '+result.product_id+(result.template_missing?.length?' · '+fa(result.template_missing.length)+' فیلد تکمیل‌نشده':''));
  }catch(e){
   status.className='check-detail error';status.textContent='ارسال انجام نشد. '+e.message;
   await reload();
   throw e;
  }finally{button.disabled=false;button.textContent=label;}
 });
};
for(const [button,action] of [['#editGenerate','generate'],['#editRender','render']])$(button).onclick=()=>run(async()=>{
 if(action==='generate'&&!confirm('محتوای فعلی این محصول با خروجی جدید جایگزین شود؟'))return;
 await api('/api/items/'+editing+'/edit',editorValues());
 const it=await api('/api/items/'+editing+'/'+action,{});await reload();$('#editor').close();openEditor(it.id);toast('آماده شد.');
});
function renderFields(){
 const s=state.settings, fields=s.wp_schema||[],cats=s.wp_categories||[];
 if(!fields.length)$('#fieldPanel').innerHTML='<div class="empty">ابتدا اتصال ووکامرس را تنظیم کنید و سپس اسکن را اجرا کنید.</div>';
 if(!cats.length)$('#categoryPanel').innerHTML='<div class="empty">دسته‌ای برای نمایش دریافت نشده است.</div>';
 if(fields.length){$('#fieldPanel').innerHTML=fields.map(f=>'<label class="field-row"><input type="checkbox" class="fieldPick" value="'+esc(f.key)+'" '+(core.has(f.key)||f.required||(s.field_keys||[]).includes(f.key)?'checked':'')+' '+(core.has(f.key)||f.required?'disabled':'')+'><span><strong>'+esc(fieldLabels[f.key]||f.key)+'</strong><small class="subtle" dir="ltr"> · '+esc(f.key)+(f.required?' *':'')+'</small></span></label>').join('');}
 if(cats.length)$('#categoryPanel').innerHTML=cats.map(c=>'<label class="field-row"><input class="catPick" type="checkbox" value="'+c.id+'" '+((s.category_ids||[]).map(Number).includes(c.id)?'checked':'')+'><span>'+esc(c.name)+'</span></label>').join('');
}
$('#scanBtn').onclick=()=>run(async()=>{await api('/api/wp/scan',{});await reload();toast('فیلدهای ووکامرس دریافت شدند.');});
$('#saveFields').onclick=()=>run(async()=>{state=await api('/api/settings',{field_keys:$$('.fieldPick:checked').map(e=>e.value).filter(k=>!core.has(k)),category_ids:$$('.catPick:checked').map(e=>Number(e.value))});toast('انتخاب‌ها ذخیره شدند.');});
function ftpPath(){return $('#ftpPath').value||'/';}
function joinPath(p,n){return (p.replace(/\/$/,'')+'/'+n).replace(/\/+/g,'/');}
async function ftp(action='list',path=ftpPath(),destination){
 const r=await api('/api/ftp',{action,path,destination,directory:action==='list'?path:ftpPath()});$('#ftpPath').value=r.path;
 $('#ftpList').innerHTML=r.entries.length?r.entries.map(e=>'<div class="ftp-row"><span class="ico">'+(e.type==='dir'?'▰':'▧')+'</span><button class="ftp-name" data-type="'+esc(e.type)+'" data-name="'+esc(e.name)+'">'+esc(e.name)+'</button>'+(e.type!=='dir'?'<button class="secondary ftp-download" data-name="'+esc(e.name)+'">دانلود</button>':'')+'<button class="secondary rename" data-name="'+esc(e.name)+'">تغییر نام</button></div>').join(''):'<div class="empty">پوشه خالی است.</div>';
 $$('.ftp-name').forEach(b=>b.onclick=()=>{if(b.dataset.type!=='file')run(()=>ftp('list',joinPath(r.path,b.dataset.name)));else toast('برای دریافت فایل از دکمه دانلود استفاده کنید.');});
 $$('.ftp-download').forEach(b=>b.onclick=()=>run(async()=>{
  const res=await fetch(appUrl('/api/ftp/download'),{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({path:joinPath(r.path,b.dataset.name)})});
  if(!res.ok){const e=await res.json();throw Error(e.error||'دانلود انجام نشد.');}
  const url=URL.createObjectURL(await res.blob()),a=document.createElement('a');a.href=url;a.download=b.dataset.name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
 }));
 $$('.rename').forEach(b=>b.onclick=()=>{const name=prompt('نام جدید',b.dataset.name);if(name&&name!==b.dataset.name)run(()=>ftp('rename',joinPath(r.path,b.dataset.name),joinPath(r.path,name)));});
}
$('#ftpGo').onclick=()=>run(()=>ftp());
$('#ftpUp').onclick=()=>run(()=>ftp('list',ftpPath().replace(/\/+$/,'').replace(/\/[^/]*$/,'')||'/'));
$('#ftpMkdir').onclick=()=>{const n=prompt('نام پوشه جدید');if(n)run(()=>ftp('mkdir',joinPath(ftpPath(),n)));};
$('#ftpUpload').onclick=()=>$('#ftpFile').click();
$('#ftpFile').onchange=e=>{const f=e.target.files[0];if(!f)return;run(async()=>{const fd=new FormData();fd.append('file',f);fd.append('path',ftpPath());await api('/api/ftp/upload',fd);await ftp();toast('فایل آپلود شد.');});e.target.value='';};
const checkStages = [
 ['wordpress','ووکامرس','خواندن محصولات و ساختار API'],
 ['media','رسانه وردپرس','ورود و بررسی مجوز رسانه'],
 ['openai','OpenAI','اعتبار کلید و دسترسی به مدل'],
 ['ftp','FTP / FTPS','ورود و خواندن مسیر آپلود'],
 ['download','دامنه دانلود','پاسخ دامنه لینک دانلود'],
 ['local','پردازش تصویر و ZIP','تبدیل WebP و واترمارک و آرشیو']
];
const checkResults = {};
const activeChecks = new Map();
let checkingAll = false;
function drawChecks(){
 const names={pass:'موفق',warn:'نیازمند بررسی',error:'ناموفق',running:'در حال بررسی'};
 $('#checkList').innerHTML=checkStages.map(([id,title,desc])=>{
  const r=checkResults[id], status=r?.status||'idle';
  return '<div class="check-row"><div class="check-info"><strong>'+esc(title)+'</strong><small>'+esc(desc)+'</small>' +
    (r?.detail?'<div class="check-detail">'+esc(r.detail)+(r.milliseconds!==undefined?' · '+fa(r.milliseconds)+' ms':'')+'</div>':'')+
    '</div><span class="check-badge '+status+'">'+esc(names[status]||'آزمایش نشده')+'</span><button class="secondary check-one" data-stage="'+id+'" '+(status==='running'?'disabled':'')+'>'+(status==='running'?'در حال بررسی':'تست')+'</button></div>';
 }).join('');
 const finished=checkStages.filter(([id])=>['pass','warn','error'].includes(checkResults[id]?.status)).length;
 $('#checkSummary').textContent=activeChecks.size?'در حال بررسی '+fa(activeChecks.size)+' مرحله':'نتیجه '+fa(finished)+' از '+fa(checkStages.length)+' مرحله';
 $('#runChecks').disabled=checkingAll;
 $$('.check-one').forEach(b=>b.onclick=()=>{runCheck(b.dataset.stage);});
}
async function requestCheck(id){
 const controller=new AbortController();
 const timer=setTimeout(()=>controller.abort(),id==='ai_generate'?110000:90000);
 try{
  const res=await fetch(appUrl('/api/diagnostics/'+id),{method:'POST',signal:controller.signal});
  let data;
  try{data=await res.json();}catch{throw Error('پاسخ برنامه قابل خواندن نیست.');}
  if(!res.ok)throw Error(data.error||'آزمون انجام نشد.');
  if(!['pass','warn','error'].includes(data.status))throw Error('نتیجه آزمون معتبر نیست.');
  return data;
 }catch(e){
  if(e.name==='AbortError')throw Error('زمان انتظار آزمون پایان یافت. دوباره تلاش کنید.');
  throw e;
 }finally{clearTimeout(timer);}
}
function runCheck(id){
 if(activeChecks.has(id))return activeChecks.get(id);
 checkResults[id]={status:'running'};
 const pending=requestCheck(id).then(result=>{checkResults[id]=result;})
  .catch(e=>{checkResults[id]={status:'error',detail:e.message||'ارتباط با برنامه برقرار نشد.'};})
  .finally(()=>{activeChecks.delete(id);drawChecks();});
 activeChecks.set(id,pending);drawChecks();return pending;
}
$('#runChecks').onclick=async()=>{
 if(checkingAll)return;
 checkingAll=true;
 try{
  for(const [id] of checkStages)if(!activeChecks.has(id))delete checkResults[id];
  await Promise.all(checkStages.map(([id])=>runCheck(id)));
  toast('بررسی همه مراحل پایان یافت.');
 }finally{checkingAll=false;drawChecks();}
};
$('#testAiGenerate').onclick=async()=>{
 if(!confirm('یک درخواست کوتاه به OpenAI ارسال شود؟ ممکن است هزینه داشته باشد.'))return;
 const button=$('#testAiGenerate'),el=$('#aiGenerateResult');
 button.disabled=true;el.textContent='در حال بررسی…';el.className='check-detail';
 try{const r=await requestCheck('ai_generate');el.textContent=r.detail;el.className='check-detail '+r.status;}
 catch(e){el.textContent=e.message;el.className='check-detail error';}
 finally{button.disabled=false;}
};
drawChecks();
run(reload);
