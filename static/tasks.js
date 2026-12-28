// Task batches keep their outputs separate until explicitly applied to the queue.
labels.tasks='تسک‌های محلی';
const taskLabels={title:'عنوان',description:'توضیحات',short_description:'توضیحات کوتاه',slug:'نامک',
 seo_title:'عنوان سئو',seo_description:'توضیحات سئو',tags:'برچسب‌ها',regular_price:'قیمت',
 categories:'دسته‌ها',download_url:'لینک و دکمه دانلود',site_details:'توضیحات تکمیلی قالب سایت'};
let taskCache=[],taskMeta=null,taskStop=false,activeTaskResult=null;
async function loadTasks(){
 taskMeta=await api('/api/tasks',undefined,'GET');taskCache=taskMeta.tasks;drawTasks();
}
function drawTasks(){
 $('#taskList').innerHTML=taskCache.length?taskCache.map(t=>{
  const done=Object.keys(t.results||{}).length;
  return '<div class="task-card"><div class="task-card-head"><strong>'+esc(t.name)+'</strong><span class="badge">'+fa(done)+' از '+fa(t.item_ids.length)+'</span></div>'+
   '<small dir="ltr" class="task-path">'+esc(t.output_dir)+'</small><div class="toolbar">'+
   '<button class="primary task-run" data-id="'+t.id+'">اجرای محلی</button>'+
   (done?'<button class="secondary task-apply" data-id="'+t.id+'">انتقال خروجی‌ها به صف</button>':'')+
   '<button class="secondary task-delete" data-id="'+t.id+'">حذف تسک</button>'+
   '</div><div class="task-results">'+Object.entries(t.results||{}).map(([id,result])=>
    '<button class="secondary task-result" data-task="'+t.id+'" data-id="'+id+'">پیش‌نمایش · '+esc(result.name||result.folder.split(/[\\/]/).pop())+'</button>').join('')+'</div></div>';
 }).join(''):'<div class="empty">هنوز تسکی ساخته نشده است. ابتدا تصاویر را در صف انتخاب کنید.</div>';
 $$('.task-run').forEach(b=>b.onclick=()=>runTask(b.dataset.id));
 $$('.task-apply').forEach(b=>b.onclick=()=>applyTask(b.dataset.id));
 $$('.task-delete').forEach(b=>b.onclick=()=>{
  if(confirm('تسک از برنامه حذف شود؟ فایل‌های خروجی و محصولات صف باقی می‌مانند.'))
   run(async()=>{await api('/api/tasks/'+b.dataset.id,undefined,'DELETE');await loadTasks();toast('تسک حذف شد.');});
 });
 $$('.task-result').forEach(b=>b.onclick=()=>{
  const task=taskCache.find(t=>t.id===b.dataset.task),result=task.results[b.dataset.id];
  activeTaskResult={task:task.id,id:b.dataset.id};
  $('#taskFolder').textContent=result.folder;$('#taskJson').textContent=JSON.stringify(result.product,null,2);$('#taskPreview').showModal();
  $('#openTaskPreview').href=appUrl('/tasks/'+task.id+'/preview/'+b.dataset.id);
  $('#attachTaskImage').hidden=!task.manual_names?.[b.dataset.id] || !!task.attached_items?.[b.dataset.id];
 });
}
async function openTaskForm(){
 await loadTasks();
 const f=$('#taskForm');f.reset();f.elements.output_dir.value=taskMeta.default_dir;
 f.elements.site_style.checked=!!state.configured.wp;
 $('#taskSelected').textContent=fa(selected.size)+' تصویر انتخاب شده؛ نام‌های دستی هم قابل افزودن‌اند.';
 $('#taskProductNames').innerHTML=[...selected].map(id=>{
  const it=state.items.find(i=>i.id===id);
  return it?'<label>نام محصول برای '+esc(it.filename)+'<input data-product-name="'+esc(id)+'" value="'+esc(it.title||it.filename.replace(/\.[^.]+$/,''))+'"></label>':'';
 }).join('');
 $('#taskFields').innerHTML=taskMeta.fields.map(k=>{
  const label=taskLabels[k]||(k.startsWith('extra:')?(fieldLabels[k.slice(6)]||k.slice(6)):k);
  return '<label class="check"><input type="checkbox" class="task-field" value="'+esc(k)+'" '+(k.startsWith('extra:')||(k==='site_details'&&!f.elements.site_style.checked)?'':'checked')+'> '+esc(label)+'</label>';
 }).join('');
 $('#taskDialog').showModal();
 updateTaskStyle();
}
function updateTaskStyle(){
 const field=$('.task-field[value="site_details"]'), enabled=$('#taskForm [name=site_style]').checked;
 if(field){field.disabled=!enabled;if(!enabled)field.checked=false;}
}
$('#taskForm [name=site_style]').onchange=updateTaskStyle;
$('#createTaskFromQueue').onclick=()=>run(openTaskForm);
$('#newTask').onclick=()=>run(openTaskForm);
$('.nav[data-view=tasks]').addEventListener('click',()=>run(loadTasks));
$('#closeTask').onclick=()=>$('#taskDialog').close();
$('#closeTaskPreview').onclick=()=>$('#taskPreview').close();
$('#attachTaskImage').onclick=()=>$('#taskImageInput').click();
$('#taskImageInput').onchange=e=>{
 const file=e.target.files[0];e.target.value='';if(!file||!activeTaskResult)return;
 const {task,id}=activeTaskResult;
 run(async()=>{
  const fd=new FormData();fd.append('file',file);
  await api('/api/tasks/'+task+'/attach/'+id,fd);await loadTasks();
  $('#attachTaskImage').hidden=true;await reload();toast('تصویر پیوست شد. اکنون خروجی را به صف منتقل کنید.');
 });
};
$('#taskForm').onsubmit=e=>{e.preventDefault();run(async()=>{
 const values=formValues(e.target);values.item_ids=[...selected];values.fields=$$('.task-field:checked').map(el=>el.value);
 values.manual_names=values.manual_names.split(/\r?\n/).map(s=>s.trim()).filter(Boolean);
 values.product_names=Object.fromEntries($$('[data-product-name]').map(el=>[el.dataset.productName,el.value.trim()]));
 await api('/api/tasks',values);$('#taskDialog').close();view('tasks');await loadTasks();toast('تسک ذخیره شد.');
});};
$('#stopTask').onclick=()=>{taskStop=true;$('#taskProgressText').textContent='پس از تصویر فعلی متوقف می‌شود.';};
function runTask(id){
 if(!confirm('این تسک اجرا شود؟ تولید متن می‌تواند هزینه OpenAI داشته باشد و خروجی محلی قبلی همین تسک جایگزین می‌شود.'))return;
 run(async()=>{
  const task=taskCache.find(t=>t.id===id);if(!task)return;
  taskStop=false;$('#taskProgress').classList.remove('hidden');let done=0,errors=[];
  try{
   for(const [index,image] of task.item_ids.entries()){
    if(taskStop)break;
    $('#taskProgressText').textContent=fa(index+1)+' از '+fa(task.item_ids.length);
    try{await api('/api/tasks/'+id+'/run/'+image,{});done++;}catch(e){errors.push(e.message);}
   }
  }finally{$('#taskProgress').classList.add('hidden');await loadTasks();}
  toast(fa(done)+' موفق، '+fa(errors.length)+' ناموفق'+(errors.length?' · '+errors[0]:'')+(taskStop?' · متوقف شد':''),!!errors.length);
 });
}
function applyTask(id){
 if(!confirm('خروجی‌های این تسک جایگزین اطلاعات محلی محصولات در صف شوند؟'))return;
 run(async()=>{
  const task=taskCache.find(t=>t.id===id);let ok=0,errors=[];
  for(const image of Object.keys(task.results||{})){
   try{await api('/api/tasks/'+id+'/apply/'+image,{});ok++;}catch(e){errors.push(e.message);}
  }
  await reload();toast(fa(ok)+' منتقل شد'+(errors.length?' · '+errors[0]:''),!!errors.length);
 });
}
