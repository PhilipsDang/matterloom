const qaState = {answers:[], coverage:{}, config:{}, selected:null, matterId:null, navigation:0};
const qaLabels = {evidence_only:'原文线索 · 尚未综合',supported:'模型回答 · 待核对',partial:'部分可答 · 仍缺依据',insufficient:'依据不足 · 无法确认',error:'回答未通过校验'};
const feedbackLabels = {unrated:'未评价',useful:'有帮助',answer_error:'回答有误',retrieval_error:'找错 / 漏找原文',should_abstain:'应当拒绝猜测'};
function updateQAMode() {
  const glm = $('qa-mode').value === 'glm';
  $('qa-consent-label').hidden = !glm;
  $('qa-submit').textContent = glm ? '检索并回答 →' : '查找依据 →';
  $('qa-mode-description').textContent = glm ? (qaState.config.glm_configured ? `使用 ${qaState.config.model}。回答附逐字引用；引用真实不等于推论正确，请核对原文。` : '尚未配置 GLM。请按英文 README 配置并重启，或先使用本地检索。') : '本地返回原文片段，不生成综合结论或计算金额。无需密钥，材料留在本机。';
}
async function refreshQA() {
  if (!state.matter) return;
  const id = state.matter.id, data = await api(`/api/matters/${id}/qa`);
  if (state.matter?.id !== id) return;
  if (qaState.matterId !== id) { qaState.selected = null; $('qa-question').value = ''; $('qa-consent').checked = false; qaState.navigation++; }
  Object.assign(qaState, data, {matterId:id});
  if (!data.answers.some(a=>a.id===qaState.selected)) qaState.selected = data.answers[0]?.id || null;
  const c = data.coverage;
  $('qa-coverage').textContent = `可检索 ${c.searchable_documents} / ${c.documents} 份文件。${c.unavailable.length?' 无可用文字：'+c.unavailable.map(d=>d.document_name).join('、')+'。':''}${c.partial_documents.length?' 部分文件解析不完整，请核对原件；检索不到不代表不存在。':''}`;
  $('qa-history').innerHTML = data.answers.length ? data.answers.map(a=>`<option value="${a.id}">${escapeHTML(a.question.slice(0,65))} · ${escapeHTML(new Date(a.created_at).toLocaleString())}</option>`).join('') : '<option value="">尚无记录</option>';
  $('qa-history').value = qaState.selected || '';
  renderQA(); updateQAMode();
}
function selectedQA() { return qaState.answers.find(a=>a.id===qaState.selected); }
function qaSourceButton(source, index, type='claim') {
  return `<button type="button" class="citation-button" data-qa-source="${index}" data-source-type="${type}"><span>${escapeHTML(source.document_name)} · ${escapeHTML(source.locator)} ↗${source.context_only?' · 表格上下文':''}</span><q>${escapeHTML(source.quote || source.text)}</q>${source.method==='ocr'?'<small>OCR 文字，请核对原件</small>':''}</button>`;
}
function renderQA() {
  const answer = selectedQA(); qaState.navigation++;
  if (!answer) { $('qa-answer').innerHTML = '<div class="fact-empty"><h3>让每个回答，都能回到原文。</h3><p>先提出一个具体问题，再点击引用对照右侧原文。遇到错误，可以保留评价和说明。</p></div>'; return; }
  const p = answer.payload; let citationIndex = 0;
  $('qa-answer').innerHTML = `<article class="qa-result"><div class="fact-card-top"><span class="kind-pill">${qaLabels[p.status] || '待核对'}</span><span class="qa-help">${answer.mode==='local'?'本地检索':escapeHTML(p.returned_model || p.requested_model || 'GLM')}</span></div>
    <h3>${escapeHTML(answer.question)}</h3>
    ${!answer.sources_current?'<p class="qa-warning">材料已变化。这是旧问答快照，请重新提问；旧引用不会当作当前原文高亮。</p>':''}
    ${p.error?`<p class="error">${escapeHTML(p.error)}</p>`:''}
    ${p.claims.map(c=>`<div class="qa-claim">${p.status==='evidence_only'?'':`<p>${escapeHTML(c.text)}</p>`}${c.citations.map(s=>qaSourceButton(s,citationIndex++)).join('')}</div>`).join('')}
    ${p.missing_information.length?`<div class="qa-warning"><strong>仍需核对</strong><ul>${p.missing_information.map(s=>`<li>${escapeHTML(s)}</li>`).join('')}</ul></div>`:''}
    <details class="qa-sources"><summary>本次检索片段（${p.retrieval.sources.length}）</summary><p class="qa-help">包含表格上下文；相关性排序不代表事实可信程度。</p>${p.retrieval.sources.map((s,i)=>qaSourceButton(s,i,'retrieval')).join('')}</details>
    <form id="qa-feedback-form" class="qa-feedback"><label for="qa-feedback-label">这次结果如何？</label><select id="qa-feedback-label">${Object.entries(feedbackLabels).map(([k,v])=>`<option value="${k}">${v}</option>`).join('')}</select><label for="qa-feedback-note">错误或改进记录</label><textarea id="qa-feedback-note" maxlength="1600" rows="2" placeholder="例如：漏掉第二笔付款；把单方主张当作已确认事实。"></textarea><div class="qa-feedback-actions"><button type="submit" class="small-button">保存评价</button><button type="button" id="qa-export" class="text-button">导出本次记录 ↓</button></div><p id="qa-feedback-status" class="qa-help" role="status"></p></form></article>`;
  $('qa-feedback-label').value = answer.feedback.label; $('qa-feedback-note').value = answer.feedback.note;
  document.querySelectorAll('[data-qa-source]').forEach(b=>b.addEventListener('click',()=>locateQASource(Number(b.dataset.qaSource),b.dataset.sourceType).catch(e=>toast(e.message))));
  $('qa-feedback-form').addEventListener('submit', saveQAFeedback);
  $('qa-export').addEventListener('click',()=>{
    const url = URL.createObjectURL(new Blob([JSON.stringify(answer,null,2)+'\n'],{type:'application/json;charset=utf-8'}));
    const link=document.createElement('a'); link.href=url; link.download=`matterloom-qa-${answer.id}.json`; link.click(); setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
}
async function locateQASource(index,type) {
  const answer=selectedQA(); if (!answer) return;
  const source=type==='retrieval'?answer.payload.retrieval.sources[index]:answer.payload.claims.flatMap(c=>c.citations)[index];
  const matterId=state.matter.id, navigation=++qaState.navigation;
  await selectDocument(source.document_id);
  if (state.matter?.id!==matterId || state.doc?.id!==source.document_id || selectedQA()?.id!==answer.id || qaState.navigation!==navigation) return;
  state.citation={...source,quote:source.quote || source.text,stale:!answer.sources_current}; state.page=source.page_number || 1; state.view='text';
  renderReader(); $('text-view').querySelector('mark')?.scrollIntoView({block:'nearest'});
  if (window.innerWidth<781) document.querySelector('.reader-panel').scrollIntoView({block:'start'});
}
async function saveQAFeedback(event) {
  event.preventDefault(); if (state.busy) return;
  const answer=selectedQA(), button=event.submitter, matterId=state.matter.id; button.disabled=true;
  try {
    const result=await post(`/api/matters/${matterId}/qa/${answer.id}/feedback`,{version:answer.version,label:$('qa-feedback-label').value,note:$('qa-feedback-note').value});
    Object.assign(answer,result);
    if (state.matter?.id===matterId && selectedQA()?.id===answer.id) $('qa-feedback-status').textContent='评价已保存，可导出这次问题、回答、引用和错误记录。';
  } catch(e) { toast(e.message); } finally { button.disabled=false; }
}
$('qa-form').addEventListener('submit',async event=>{
  event.preventDefault(); if (state.busy || !state.matter) return;
  const mode=$('qa-mode').value, matterId=state.matter.id;
  if (mode==='glm' && !qaState.config.glm_configured) return toast('请先配置 GLM，或使用本地检索。');
  if (mode==='glm' && !$('qa-consent').checked) return toast('请先勾选本次发送许可，或使用本地检索。');
  const request={question:$('qa-question').value.trim(),mode,allow_external:mode==='glm' && $('qa-consent').checked};
  busy(true); $('qa-consent').checked=false; $('qa-progress').hidden=false;
  try {
    const data=await post(`/api/matters/${matterId}/qa`,request);
    if (state.matter?.id!==matterId) return;
    qaState.selected=data.answer.id; await refreshQA();
  } catch(e) { toast(e.message); } finally { busy(false); $('qa-progress').hidden=true; }
});
$('qa-tab').addEventListener('click',()=>setWorkspace('qa'));
$('qa-mode').addEventListener('change',()=>{ $('qa-consent').checked=false; updateQAMode(); });
$('qa-history').addEventListener('change',()=>{ qaState.selected=$('qa-history').value; state.citation=null; renderReader(); renderQA(); });
