let draftMatter = null;
let draft = null;
let draftLoad = 0;
const draftBuffers = new Map();

function draftDirty() {
  return draft && $('draft-body').value !== draft.body;
}

async function loadDraft() {
  const id = state.matter?.id;
  if (!id) return;
  const ticket = ++draftLoad;
  if (id !== draftMatter) {
    draftMatter = id;
    draft = null;
    $('draft-body').value = '';
    $('draft-command').value = '';
    $('draft-facts').replaceChildren();
    $('draft-sources').replaceChildren();
    $('draft-log').replaceChildren();
    $('draft-message').textContent = '正在读取…';
  }
  const data = await api('/api/matters/'+id+'/draft');
  if (ticket !== draftLoad || id !== state.matter?.id) return;
  const buffer = draftBuffers.get(id);
  draft = data;
  $('draft-body').value = buffer?.body ?? data.body;
  $('draft-body').disabled = !data.version;
  $('draft-export').disabled = !data.version || !!data.stale.length;
  const facts = reviewState.facts.filter(f=>f.eligible);
  $('draft-facts').innerHTML = facts.map(f=>'<label><input type="checkbox" value="'+f.id+'" checked> '+escapeHTML(f.current.value)+'</label>').join('') || '请先在事实审核中确认至少一条有有效引用的记录。';
  $('draft-pick').open = !data.version;
  $('draft-generate').textContent = data.version ? '按所选事实重新生成' : '生成事实摘要';
  $('draft-message').textContent = data.stale.length ? '引用已变化：'+data.stale.map(n=>'〔'+n+'〕').join('、')+'。请核对后更新正文或重新生成。' : data.version ? '已保存版本 '+data.version : '从已确认事实生成初稿，缺少信息的小节会标为“待补充”。';
  if (buffer) $('draft-message').textContent += ' 有尚未保存的人工修改。';
  $('draft-log').innerHTML = data.history.map(h=>'<li>版本 '+h.version+' · '+escapeHTML(h.instruction)+'</li>').join('');
  $('draft-sources').replaceChildren();
  data.sources.forEach((source,index)=>{
    source.evidence.forEach((e, n)=>{
      const b = document.createElement('button');
      b.className = 'citation-button';
      b.textContent = '〔'+(index+1)+'〕 '+e.document_name+' · '+e.locator+' — '+e.quote;
      b.addEventListener('click',()=>{
        if(data.stale.includes(index+1)) return toast('这条引用已变化，请在事实审核中核对当前版本。');
        locateFact(source.id,n).catch(err=>toast(err.message));
      });
      $('draft-sources').append(b);
    });
  });
}

$('draft-body').addEventListener('input',()=>{
  if (draftMatter && draft) {
    const old = draftBuffers.get(draftMatter);
    draftBuffers.set(draftMatter,{body:$('draft-body').value,version:old?.version ?? draft.version});
    $('draft-message').textContent = '正文已修改，请保存。';
  }
});

async function draftAction(action) {
  const id = state.matter?.id;
  if (state.busy || !draft || draftMatter !== id) return;
  const buffer = draftBuffers.get(id);
  if (action !== 'edit' && draftDirty()) return toast('请先保存手动修改。');
  const data = {version:action==='edit' && buffer ? buffer.version : draft.version};
  if (action === 'generate') {
    data.fact_ids = [...$('draft-facts').querySelectorAll('input:checked')].map(b=>b.value);
    if (!data.fact_ids.length) return toast('请选择已确认事实。');
    if (draft.version && !window.confirm('重新生成将替换当前正文。请先导出需要保留的版本。')) return;
  }
  if (action === 'edit') data.body = $('draft-body').value;
  if (action === 'revise') data.instruction = $('draft-command').value;
  const path = '/api/matters/'+id+'/draft/'+action;
  busy(true);
  $('draft-body').readOnly = true;
  try {
    if (action === 'export') {
      const res = await fetch(path,{method:'POST',headers:{'X-MatterLoom':'1','Content-Type':'application/json'},body:JSON.stringify(data)});
      if (!res.ok) throw new Error((await res.json()).error);
      const url = URL.createObjectURL(await res.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = '律脉-事实摘要-v'+draft.version+'.docx';
      link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    } else {
      await post(path,data);
      draftBuffers.delete(id);
      if (action === 'revise') $('draft-command').value = '';
      await loadDraft();
    }
  } catch (e) {
    $('draft-message').textContent = e.message;
  } finally {
    busy(false);
    $('draft-body').readOnly = false;
  }
}

$('draft-tab').addEventListener('click',()=>setWorkspace('draft'));
for (const [button,action] of [['draft-generate','generate'],['draft-save','edit'],['draft-export','export']]) {
  $(button).addEventListener('click',()=>draftAction(action));
}
$('draft-form').addEventListener('submit',event=>{event.preventDefault();draftAction('revise');});
