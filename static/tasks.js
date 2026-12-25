// Task batches keep their outputs separate until explicitly applied to the queue.
labels.tasks='تسک‌های محلی';
const taskLabels={title:'عنوان',description:'توضیحات',short_description:'توضیحات کوتاه',slug:'نامک',
 seo_title:'عنوان سئو',seo_description:'توضیحات سئو',tags:'برچسب‌ها',regular_price:'قیمت',
 categories:'دسته‌ها',download_url:'لینک و دکمه دانلود'};
let taskCache=[],taskMeta=null,taskStop=false;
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
   '</div><div class="task-results">'+Object.entries(t.results||{}).map(([id,result])=>
    '<button class="secondary task-result" data-task="'+t.id+'" data-id="'+id+'">'+esc(result.folder.split(/[\\/]/).pop())+'</button>').join('')+'</div></div>';
 }).join(''):'<div class="empty">هنوز تسکی ساخته نشده است. ابتدا تصاویر را در صف انتخاب کنید.</div>';
 $$('.task-run').forEach(b=>b.onclick=()=>runTask(b.dataset.id));
 $$('.task-apply').forEach(b=>b.onclick=()=>applyTask(b.dataset.id));
 $$('.task-result').forEach(b=>b.onclick=()=>{
  const result=taskCache.find(t=>t.id===b.dataset.task).results[b.dataset.id];
  $('#taskFolder').textContent=result.folder;$('#taskJson').textContent=JSON.stringify(result.product,null,2);$('#taskPreview').showModal();
 });
}
async function openTaskForm(){
 if(!selected.size){view('queue');toast('ابتدا تصاویر را در صف انتخاب کنید.');return;}
 await loadTasks();
 const f=$('#taskForm');f.reset();f.elements.output_dir.value=taskMeta.default_dir;
 $('#taskSelected').textContent=fa(selected.size)+' تصویر انتخاب شده';
 $('#taskFields').innerHTML=taskMeta.fields.map(k=>{
  const label=taskLabels[k]||(k.startsWith('extra:')?(fieldLabels[k.slice(6)]||k.slice(6)):k);
  return '<label class="check"><input type="checkbox" class="task-field" value="'+esc(k)+'" '+(k.startsWith('extra:')?'':'checked')+'> '+esc(label)+'</label>';
 }).join('');
 $('#taskDialog').showModal();
}
$('#createTaskFromQueue').onclick=()=>run(openTaskForm);
$('#newTask').onclick=()=>run(openTaskForm);
$('.nav[data-view=tasks]').addEventListener('click',()=>run(loadTasks));
$('#closeTask').onclick=()=>$('#taskDialog').close();
$('#closeTaskPreview').onclick=()=>$('#taskPreview').close();
$('#taskForm').onsubmit=e=>{e.preventDefault();run(async()=>{
 const values=formValues(e.target);values.item_ids=[...selected];values.fields=$$('.task-field:checked').map(el=>el.value);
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
