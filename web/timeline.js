const timeRoles={occurred:'已发生',planned:'计划 / 提议',deadline:'文件约定期限',document_date:'文件日期',followup:'跟进安排',unresolved:'性质待核实'};
const timeDates={explicit:'原文明确日期',relative:'相对期限待核算',calculated:'自然日计算',manual:'人工指定',unknown:'日期待补充'};
const timeStatuses={pending:'待审核',confirmed:'已确认',uncertain:'不确定',excluded:'已排除',completed:'已完成'};
const timeState={items:[],matterId:null,editing:null,action:null,preview:null,navigation:0};
const timeBase=(id=state.matter.id)=>`/api/matters/${id}/timeline`;
async function refreshTimeline() {
  if (!state.matter) return;
  const id=state.matter.id,data=await api(timeBase(id));
  if (state.matter?.id!==id) return;
  if(timeState.matterId!==id){$('timeline-kind').value='';$('timeline-status').value='active';timeState.navigation++;}
  Object.assign(timeState,data,{matterId:id}); renderTimeline();
}
function renderTimeline(){
  const kind=$('timeline-kind').value,status=$('timeline-status').value;
  const filtered=timeState.items.filter(i=>(!kind||i.current.kind===kind)&&(status==='all'||(status==='active'?!['excluded','completed'].includes(i.status):i.status===status)));
  $('timeline-summary').textContent=`${timeState.items.length} 条安排 · ${timeState.items.filter(i=>i.eligible).length} 条可导出。建议来自日期与待确认问题；先在“事实审核”提取，再生成建议。`;
  let lastDate=null;
  $('timeline-list').innerHTML=filtered.length?filtered.map(i=>{
    const d=i.current,date=d.date_value||'日期待补充';
    const heading=lastDate!==date?`<h3 class="timeline-date-heading">${escapeHTML(date)}</h3>`:'';lastDate=date;
    return `${heading}<article class="timeline-card"><div class="fact-card-top"><span class="kind-pill">${d.kind==='task'?'待办':'事件'}</span><span class="kind-pill">${timeRoles[d.date_role]}</span><span class="review-status ${i.status}">${timeStatuses[i.status]}</span></div>
      <h3>${escapeHTML(d.title)}</h3><p class="timeline-help">${timeDates[d.date_kind]}${d.date_text?' · 原文：'+escapeHTML(d.date_text):''}${d.owner?' · 负责人：'+escapeHTML(d.owner):''}</p>
      ${d.description?`<p class="timeline-description">${escapeHTML(d.description)}</p>`:''}<p class="timeline-help">日期依据：${escapeHTML(d.date_basis||'尚未填写')}</p>
      ${d.date_kind==='calculated'?`<p class="timeline-help">${escapeHTML(d.base_date||'缺少起算日')} + ${d.offset_days??'缺少天数'} 个自然日</p>`:''}
      ${i.evidence.map((e,n)=>`<button class="citation-button" data-time-source="${i.id}" data-time-evidence="${n}"><span>${escapeHTML(e.document_name)} · ${escapeHTML(e.locator)} ↗</span><q>${escapeHTML(e.quote)}</q></button>`).join('')}
      ${i.fact_id?`<button class="text-button" data-time-fact="${i.fact_id}">审核来源信息（${statusNames[i.fact_status]||'不可用'}）↗</button>`:'<p class="timeline-help">人工录入 · 无关联文件事实</p>'}
      ${!i.source_valid?'<p class="qa-warning">来源内容或原文已变化。请更新来源，再核对安排；现在不能导出。</p>':''}
      <p class="timeline-eligibility ${i.eligible?'ready':''}">${i.eligible?'✓ 已确认，可进入导出预览':escapeHTML(i.export_reasons.join('；'))}</p>
      ${i.review_note?`<p class="review-note">审核备注：${escapeHTML(i.review_note)}</p>`:''}
      <div class="timeline-actions"><button class="small-button" data-time-edit="${i.id}">修改</button>
        ${!['excluded','completed','confirmed'].includes(i.status)?`<button class="small-button" data-time-action="confirm" data-time-id="${i.id}">确认安排</button>`:''}
        ${i.status==='confirmed'&&d.kind==='task'?`<button class="small-button" data-time-action="completed" data-time-id="${i.id}">标记完成</button>`:''}
        ${i.fact_id&&!i.source_valid?`<button class="text-button" data-time-action="refresh" data-time-id="${i.id}">更新来源</button>`:''}
        ${['excluded','completed'].includes(i.status)?`<button class="text-button" data-time-action="pending" data-time-id="${i.id}">恢复待审核</button>`:`<button class="text-button" data-time-action="uncertain" data-time-id="${i.id}">标为不确定</button><button class="text-button" data-time-action="excluded" data-time-id="${i.id}">排除</button>`}
        <button class="text-button" data-time-history="${i.id}">记录</button></div></article>`;
  }).join(''):'<div class="fact-empty"><h3>把日期放回语境，把跟进变成安排。</h3><p>在事实审核中提取日期与待确认问题，然后生成建议；也可手动添加。筛选后无结果时请调整条件。</p></div>';
  document.querySelectorAll('[data-time-edit]').forEach(b=>b.addEventListener('click',()=>openTimeline(b.dataset.timeEdit)));
  document.querySelectorAll('[data-time-action]').forEach(b=>b.addEventListener('click',()=>openTimeAction(b.dataset.timeId,b.dataset.timeAction)));
  document.querySelectorAll('[data-time-source]').forEach(b=>b.addEventListener('click',()=>locateTimeSource(b.dataset.timeSource,Number(b.dataset.timeEvidence)).catch(e=>toast(e.message))));
  document.querySelectorAll('[data-time-fact]').forEach(b=>b.addEventListener('click',()=>{if(!state.busy)openFact(b.dataset.timeFact);}));
  document.querySelectorAll('[data-time-history]').forEach(b=>b.addEventListener('click',()=>timeHistory(b.dataset.timeHistory).catch(e=>toast(e.message))));
}
async function locateTimeSource(id,index){
  const item=timeState.items.find(i=>i.id===id);if(!item)return;
  const matterId=state.matter.id,navigation=++timeState.navigation,e=item.evidence[index];
  await selectDocument(e.document_id);
  if(state.matter?.id!==matterId||state.doc?.id!==e.document_id||timeState.navigation!==navigation)return;
  // Recheck current dependencies when the user follows a saved citation.
  await refreshTimeline();
  if(state.matter?.id!==matterId||state.doc?.id!==e.document_id||timeState.navigation!==navigation)return;
  const fresh=timeState.items.find(i=>i.id===id);
  state.citation={...e,stale:!fresh?.source_valid};state.page=e.page_number||1;state.view='text';renderReader();
  $('text-view').querySelector('mark')?.scrollIntoView({block:'nearest'});
  if(window.innerWidth<781)document.querySelector('.reader-panel').scrollIntoView({block:'start'});
}
function updateTimeDateFields(){
  const kind=$('time-date-kind').value;
  $('time-calculation').hidden=kind!=='calculated';
  $('time-date-label').hidden=['relative','unknown','calculated'].includes(kind);
}
function openTimeline(id=null){
  if(state.busy)return;
  const item=timeState.items.find(i=>i.id===id),d=item?.current||{kind:'task',date_role:'followup',date_kind:'unknown'};
  timeState.editing={item,matterId:state.matter.id};$('timeline-form').reset();$('timeline-form-error').textContent='';
  $('timeline-dialog-title').textContent=item?'编辑安排':'手动补充安排';
  const fields={'time-kind':'kind','time-title':'title','time-description':'description','time-owner':'owner','time-date':'date_value','time-date-text':'date_text','time-date-kind':'date_kind','time-date-role':'date_role','time-basis':'date_basis','time-base-date':'base_date','time-offset':'offset_days'};
  for(const [control,key]of Object.entries(fields))$(control).value=d[key]??'';
  $('time-source-label').hidden=!!item;
  $('time-source').innerHTML='<option value="">不关联 · 人工记录</option>'+reviewState.facts.filter(f=>f.status!=='excluded').map(f=>`<option value="${f.id}">${escapeHTML(f.current.label+'：'+f.current.value.slice(0,75))} · ${statusNames[f.status]}</option>`).join('');
  updateTimeDateFields();$('timeline-dialog').showModal();
}
$('timeline-form').addEventListener('submit',async event=>{
  event.preventDefault();const {item,matterId}=timeState.editing,button=event.submitter;button.disabled=true;
  try{
    if(state.matter?.id!==matterId)throw new Error('事项已切换，请重新打开编辑。');
    const kind=$('time-date-kind').value;
    const data={kind:$('time-kind').value,title:$('time-title').value,description:$('time-description').value,owner:$('time-owner').value,date_text:$('time-date-text').value,
      date_value:['explicit','manual'].includes(kind)?$('time-date').value||null:null,date_kind:kind,date_role:$('time-date-role').value,date_basis:$('time-basis').value,
      base_date:kind==='calculated'?$('time-base-date').value||null:null,offset_days:kind==='calculated'&&$('time-offset').value!==''?Number($('time-offset').value):null};
    if(item)await post(`${timeBase(matterId)}/${item.id}`,{...data,version:item.version});
    else await post(timeBase(matterId),{...data,source_fact_id:$('time-source').value||null});
    $('timeline-dialog').close();await refreshTimeline();toast('已保存为待审核；尚未进入日程。');
  }catch(e){$('timeline-form-error').textContent=e.message;}finally{button.disabled=false;}
});
function openTimeAction(id,action){
  if(state.busy)return;const item=timeState.items.find(i=>i.id===id);if(!item)return;
  timeState.action={item,action,matterId:state.matter.id};
  const names={confirm:'确认这条安排',completed:'标记待办已完成',uncertain:'标为不确定',excluded:'排除这条建议',pending:'恢复为待审核',refresh:'更新来源并重新审核'};
  $('time-action-title').textContent=names[action];$('time-action-note').value='';$('time-action-error').textContent='';
  $('time-action-note').required=['confirm','uncertain'].includes(action);
  $('time-action-detail').textContent=`${item.current.title}\n日期：${item.current.date_value||'未确定（不会导出）'}\n性质：${timeRoles[item.current.date_role]}\n依据：${item.current.date_basis||'未填写'}`;
  $('time-action-help').textContent=action==='confirm'?'确认表示你已核对这条安排的日期、性质与依据。有关联来源时，需先在“审核来源信息”中确认事实。':action==='refresh'?'系统建议会按最新来源重新生成标题与日期，原有修改保留在历史记录中；人工安排仅更新来源并退回待审核。':action==='completed'?'完成后不再进入新的日程导出；已导入外部日历的旧提醒需自行处理。':'本操作保留历史记录。恢复、修改后需要重新确认才能导出。';
  $('time-action-submit').textContent=action==='confirm'?'我已核对，确认安排':'保存';$('timeline-action-dialog').showModal();
}
$('timeline-action-form').addEventListener('submit',async event=>{
  event.preventDefault();const {item,action,matterId}=timeState.action,button=event.submitter;button.disabled=true;
  try{
    if(state.matter?.id!==matterId)throw new Error('事项已切换，请重新操作。');
    const route=['confirm','refresh'].includes(action)?action:'state';
    const data={version:item.version,note:$('time-action-note').value};if(route==='state')data.status=action;
    await post(`${timeBase(matterId)}/${item.id}/${route}`,data);$('timeline-action-dialog').close();await refreshTimeline();toast('安排状态已保存。');
  }catch(e){$('time-action-error').textContent=e.message;}finally{button.disabled=false;}
});
async function openCalendar(){
  if(state.busy)return;const matterId=state.matter.id;
  const preview=await api(`${timeBase(matterId)}/export-preview`);if(state.matter?.id!==matterId)return;
  timeState.preview={...preview,matterId};$('calendar-error').textContent='';
  $('calendar-preview').innerHTML=preview.included.length?preview.included.map(i=>`<label class="calendar-choice"><input type="checkbox" data-calendar-id="${i.id}" checked><span><strong>${escapeHTML(i.current.date_value)} · ${i.current.kind==='task'?'待办':timeRoles[i.current.date_role]}</strong><br>${escapeHTML(i.current.title)}<small>${escapeHTML(i.current.date_basis)}</small></span></label>`).join(''):'<p class="qa-warning">没有可导出的记录。请先确认来源和安排，并补齐日期、日期性质与依据。</p>';
  $('calendar-excluded-title').textContent=`未纳入 ${preview.excluded.length} 条 · 查看原因`;
  $('calendar-excluded').innerHTML=preview.excluded.map(i=>`<p><strong>${escapeHTML(i.current.title)}</strong><br>${escapeHTML(i.export_reasons.join('；'))}</p>`).join('');
  $('calendar-download').disabled=!preview.included.length;$('calendar-dialog').showModal();
}
$('calendar-download').addEventListener('click',async()=>{
  const preview=timeState.preview,button=$('calendar-download');button.disabled=true;$('calendar-error').textContent='';
  try{
    if(state.matter?.id!==preview.matterId)throw new Error('事项已切换，请重新预览。');
    const ids=[...document.querySelectorAll('[data-calendar-id]:checked')].map(b=>b.dataset.calendarId);
    if(!ids.length)throw new Error('请至少选择一条已确认安排。');
    const response=await fetch(`${timeBase(preview.matterId)}/export`,{method:'POST',headers:{'X-MatterLoom':'1','Content-Type':'application/json'},body:JSON.stringify({token:preview.token,ids})});
    if(!response.ok){const data=await response.json();throw new Error(data.error||'导出未完成');}
    const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download=`MatterLoom-${preview.matterId.slice(0,8)}.ics`;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast(`已导出 ${ids.length} 条已确认安排。`);
  }catch(e){$('calendar-error').textContent=e.message;}finally{button.disabled=!preview.included.length;}
});
async function timeHistory(id){
  const matterId=state.matter.id,data=await api(`${timeBase(matterId)}/${id}/history`);if(state.matter?.id!==matterId)return;
  const actions={proposed:'生成建议',manual_add:'手动补充',edit:'修改并退回待审核',confirm:'确认安排',state:'更新状态',refresh:'更新来源',source_changed:'来源变化，撤销确认'};
  const describe=i=>i?`${i.current.title}\n${i.current.date_value||'无日期'} · ${timeRoles[i.current.date_role]} · ${timeStatuses[i.status]}\n依据：${i.current.date_basis}\n备注：${i.review_note}`:'尚无记录';
  $('timeline-history').innerHTML=data.history.map(h=>`<article class="history-entry"><strong>${actions[h.action]} · 版本 ${h.after.version}</strong><small>${escapeHTML(new Date(h.created_at).toLocaleString())}</small><p>${escapeHTML(describe(h.after))}</p><details><summary>修改前</summary><pre>${escapeHTML(describe(h.before))}</pre></details></article>`).join('');$('timeline-history-dialog').showModal();
}
$('timeline-propose').addEventListener('click',async()=>{if(state.busy)return;busy(true);try{const result=await post(`${timeBase()}/propose`,{});await refreshTimeline();toast(`新增 ${result.added} 条建议，保留 ${result.skipped} 条已有记录。均需审核。`);}catch(e){toast(e.message);}finally{busy(false);}});
$('timeline-tab').addEventListener('click',()=>setWorkspace('timeline'));
$('timeline-add').addEventListener('click',()=>openTimeline());
$('timeline-export').addEventListener('click',()=>openCalendar().catch(e=>toast(e.message)));
['timeline-kind','timeline-status'].forEach(id=>$(id).addEventListener('change',renderTimeline));
$('time-date-kind').addEventListener('change',updateTimeDateFields);
for(const [button,dialog]of [['timeline-cancel','timeline-dialog'],['time-action-cancel','timeline-action-dialog'],['calendar-close','calendar-dialog'],['timeline-history-close','timeline-history-dialog']])$(button).addEventListener('click',()=>$(dialog).close());
