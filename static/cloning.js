// Select one live WooCommerce product as the duplication source.
function fillCloneSettings(){
 const s=state.settings;
 $('#autoClone').checked=s.auto_clone!==false;
 $('#cloneSourceId').value=s.clone_source_id||'';
}
$('#findCloneSources').onclick=()=>run(async()=>{
 const output=$('#cloneSourceResults');
 output.textContent='در حال دریافت محصولات…';
 try{
  const q=$('#cloneSearch').value.trim();
  const data=await api('/api/clone-sources?search='+encodeURIComponent(q),undefined,'GET');
  output.replaceChildren();
  if(!data.products.length){output.textContent='محصول مناسبی پیدا نشد.';return;}
  for(const p of data.products){
   const row=document.createElement('div'),button=document.createElement('button');
   row.className='toolbar';button.className='secondary';button.type='button';
   button.textContent='انتخاب';button.onclick=()=>{
    $('#cloneSourceId').value=p.id;
    toast('محصول الگو انتخاب شد. تنظیمات را ذخیره کنید.');
   };
   const name=document.createElement('span');name.textContent=p.name+' · '+p.id;
   row.append(name,button);output.appendChild(row);
  }
 }catch(e){output.textContent=e.message;throw e;}
});
$('#saveCloneSettings').onclick=()=>run(async()=>{
 const id=Number($('#cloneSourceId').value||0);
 if(!Number.isInteger(id)||id<0)throw Error('شناسه محصول معتبر نیست.');
 state=await api('/api/settings',{clone_source_id:id,auto_clone:$('#autoClone').checked});
 toast('تنظیمات تکثیر ذخیره شد.');
});
function renderTemplateInputs(it){
 const missing=it.template_missing||[], box=$('#missingTemplateFields');
 box.replaceChildren();
 if(!missing.length)return;
 const message=document.createElement('p');message.className='wide check-detail';
 message.textContent='این فیلدها مقدار ندارند و ثبت پیش‌نویس را متوقف نمی‌کنند، مگر اینکه الزام تکمیل را فعال کنید. در صورت داشتن اطلاعات، آن‌ها را وارد کنید.';
 box.appendChild(message);
 for(const key of new Set(missing)){
  if(['_faraz_custom_tabs_data','woodmart_wc_video_gallery','downloads','product_video_url','external_url'].includes(key))continue;
  const label=document.createElement('label'),input=document.createElement('input');
  label.textContent=key;input.dataset.templateKey=key;input.value=it.template_values?.[key]??'';
  label.appendChild(input);box.appendChild(label);
 }
}
