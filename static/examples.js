// Product examples are scanned in pages so progress and cancellation remain available.
labels.examples='الگوی محصولات سایت';
let exampleProfile=null, exampleScanId=null, exampleRunning=false, exampleStop=false;
const exampleFieldNames={default_attributes:'ویژگی‌های پیش‌فرض',tax_class:'کلاس مالیات',
 sold_individually:'فروش تکی',reviews_allowed:'دیدگاه‌ها',purchase_note:'یادداشت خرید',menu_order:'ترتیب نمایش',
 backorders:'پیش‌فروش',low_stock_amount:'آستانه کمبود موجودی'};
function exampleChecks(selector, values){
 return Object.entries(values).map(([key,label])=>'<label class="field-row"><input type="checkbox" class="'+selector+'" value="'+esc(key)+'"><span>'+esc(label)+'</span></label>').join('');
}
function drawExamples(data){
 exampleProfile=data;
 const scan=data.scan, panel=$('#exampleConfigPanel'), summary=$('#exampleSummary');
 panel.hidden=!scan;
 $('#exampleCoverage').hidden=!scan;
 if(!scan){summary.className='empty';summary.textContent='هنوز اسکن انجام نشده است.';return;}
 summary.className='';
 const types=Object.entries(scan.type_counts||{}).map(([k,v])=>esc(k)+' · '+fa(v)).join(' | ');
 summary.innerHTML='<p>تعداد نمونه‌ها '+fa(scan.count)+' · محصولات ساده '+fa(scan.simple_count)+'</p>'+
  '<p class="subtle" dir="auto">'+types+'</p><p class="subtle">نمونه‌های خوانده‌شده</p><ul>'+
  (scan.sample_titles||[]).map(t=>'<li>'+esc(t)+'</li>').join('')+'</ul>'+
  (scan.simple_count?'':'<p class="check-detail error">محصول ساده‌ای پیدا نشد. برای تولید فعلی نمونه‌های نوع ساده را اسکن کنید.</p>');
 $('#exampleCoverageList').innerHTML=Object.entries(scan.field_counts||{}).sort(([a],[b])=>a.localeCompare(b))
  .map(([k,v])=>'<div class="field-row"><span>'+esc(fieldLabels[k]||exampleFieldNames[k]||k)+'</span><small>'+fa(v)+' / '+fa(scan.simple_count)+'</small></div>').join('');
 const fields=Object.fromEntries((scan.suggested_fields||[]).map(k=>[k,(fieldLabels[k]||exampleFieldNames[k]||k)+' · '+k+' ('+fa(scan.field_counts[k])+')']));
 const meta=Object.fromEntries(Object.entries(scan.meta_counts||{}).filter(([k])=>!data.default_meta_keys.includes(k) && (scan.meta_keys||[]).includes(k)).map(([k,v])=>[k,k+' ('+fa(v)+')']));
 $('#exampleFields').innerHTML=exampleChecks('exampleField',fields)||'<p class="subtle">فیلدی شناسایی نشد.</p>';
 $('#exampleMeta').innerHTML=exampleChecks('exampleMeta',meta)||'<p class="subtle">متای قابل انتخاب پیدا نشد.</p>';
 const defaults=new Set(['attributes','virtual','weight','dimensions','shipping_class','tax_status','tax_class','catalog_visibility']);
 $$('.exampleField').forEach(el=>el.checked=data.configured?data.field_keys.includes(el.value):defaults.has(el.value));
 $$('.exampleMeta').forEach(el=>el.checked=data.configured&&data.meta_keys.includes(el.value));
 $('#exampleEnabled').checked=data.configured?data.enabled:true;
 $('#examplePrice').checked=!!data.copy_price;
}
async function loadExamples(){
 try{drawExamples(await api('/api/product-examples',undefined,'GET'));}
 catch(e){$('#exampleProgress').textContent=e.message;}
}
$('.nav[data-view="examples"]').addEventListener('click',loadExamples);
$('#startExamples').onclick=async()=>{
 if(exampleRunning)return;
 const limit=Number($('#exampleLimit').value);
 if(!Number.isInteger(limit)||limit<0){toast('تعداد نمونه معتبر نیست.',true);return;}
 exampleRunning=true;exampleStop=false;exampleScanId=null;
 $('#startExamples').disabled=true;$('#cancelExamples').classList.remove('hidden');
 const progress=$('#exampleProgress');progress.textContent='در حال شروع اسکن…';
 try{
  const keys=$('#exampleMetaInput').value.split(/[,،]/).map(s=>s.trim()).filter(Boolean);
  let scan=await api('/api/product-examples/scans',{limit,status:$('#exampleStatus').value,meta_keys:keys});
  exampleScanId=scan.id;
  while(scan.status==='running'&&!exampleStop){
   scan=await api('/api/product-examples/scans/'+scan.id+'/next',{});
   progress.textContent='خوانده شد '+fa(scan.count)+' محصول';
  }
  if(exampleStop&&scan.status==='running'){
   await api('/api/product-examples/scans/'+scan.id+'/cancel',{});progress.textContent='اسکن متوقف شد.';
  }else{
   progress.textContent='اسکن پایان یافت. الگو را بررسی و ذخیره کنید.';
   await loadExamples();
  }
 }catch(e){
  if(exampleScanId){try{await api('/api/product-examples/scans/'+exampleScanId+'/cancel',{});}catch{}}
  progress.textContent='اسکن انجام نشد. '+e.message;
 }finally{
  exampleRunning=false;exampleScanId=null;$('#startExamples').disabled=false;$('#cancelExamples').classList.add('hidden');
 }
};
$('#cancelExamples').onclick=()=>{exampleStop=true;$('#exampleProgress').textContent='پس از پایان صفحه فعلی متوقف می‌شود.';};
$('#saveExamples').onclick=()=>run(async()=>{
 await api('/api/product-examples/config',{
  enabled:$('#exampleEnabled').checked,copy_price:$('#examplePrice').checked,
  field_keys:$$('.exampleField:checked').map(e=>e.value),
  meta_keys:$$('.exampleMeta:checked').map(e=>e.value)
 });
 await reload();await loadExamples();toast('الگوی محصولات ذخیره شد.');
});
$('#findExamples').onclick=async()=>{
 const output=$('#matchedExamples');output.textContent='در حال یافتن نمونه‌ها…';
 try{
  const result=await api('/api/product-examples/match/'+editing,undefined,'GET');
  output.textContent=result.matches.length?result.matches.map(p=>p.name+' · '+fa(Math.round(p.score*100))+'٪').join(' | '):'محصول ساده‌ای پیدا نشد.';
 }catch(e){output.textContent=e.message;}
};
