'use strict';
let editorLutChanges = {};
function invalidateEditorPreview() {
  currentEditorPreview = null; $('editor-commit-btn').hidden = true;
  $('editor-diff-result').replaceChildren();
  $('editor-status-msg').textContent = '未反映の編集があります。「編集結果を反映」で差分を確認してください。';
}
function editHashes() { return Object.fromEntries(state.report.files.map(f => [f.file, f.sha256])); }
function mountQuickTuning(params, container) {
  const card=node('article',undefined,'card'); card.style.gridColumn='1 / -1';
  card.append(node('h3','かんたん特性調整'),node('p','倍率を入力欄へ適用します。車両への反映は差分確認後です。','muted'));
  const grid=node('div',undefined,'model-inputs');
  for(const [label,keys] of [['タイヤグリップ',['DX_REF','DY_REF']],['前後ばね',['SPRING_RATE']],['前後ダンパー',['DAMP_BUMP','DAMP_REBOUND','DAMP_FAST_BUMP','DAMP_FAST_REBOUND']],['空力ゲイン',['CL_GAIN','CD_GAIN']]]) {
    const box=node('label',label+' (%)'),input=node('input'),button=node('button','入力欄に適用','secondary');input.type='number';input.value=100;
    button.addEventListener('click',()=>{const factor=Number(input.value)/100;if(!Number.isFinite(factor)||factor<.1||factor>3){$('editor-status-msg').textContent='倍率は10〜300%で指定してください';return;}let count=0;
      for(const [id,p] of Object.entries(params))if(keys.includes(p.key)){const target=$('edit-'+id);if(target?.value&&Number.isFinite(Number(target.value))){target.value=String(Number((Number(target.value)*factor).toPrecision(10)));target.dispatchEvent(new Event('input',{bubbles:true}));count++;}}
      $('editor-status-msg').textContent=`${count}項目の入力を変更しました。まだ車両には反映していません。`;
    });box.append(input,button);grid.append(box);
  }card.append(grid);container.append(card);
}
async function mountLutEditor() {
  const mount=$('editor-lut-fields');mount.replaceChildren();editorLutChanges={};
  const luts=await api('editable-luts',{id:state.selected});
  for(const lut of luts){
    const card=node('details',undefined,'card');card.append(node('summary',`${lut.name} / ${lut.points.length}点`));card.append(node('p',lut.references.map(r=>`${r.source} [${r.section}] ${r.key}`).join('\n'),'curve-meta'));
    const controls=node('div',undefined,'model-inputs'),label=node('label','Y値の倍率 (%)'),factor=node('input');factor.type='number';factor.value=100;label.append(factor);
    const scale=node('button','倍率を入力に適用','secondary'),reset=node('button','このLUTを元に戻す','secondary');controls.append(label,scale,reset);card.append(controls);
    const text=node('textarea');text.rows=10;text.value=lut.text;text.spellcheck=false;text.setAttribute('aria-label',lut.name+' の点列 (X|Y)');card.append(text);const initialText=text.value;
    const status=node('p','','muted'),graph=node('div',undefined,'graph');card.append(status,graph);
    function redraw(){const points=[],errors=[];text.value.split(/\r?\n/).forEach((raw,i)=>{const line=raw.split(';')[0].split('//')[0].trim();if(!line||line.startsWith('#'))return;const a=line.split('|'),p=a.map(v=>Number(v.trim()));if(a.length!==2||a.some(v=>!v.trim())||p.some(v=>!Number.isFinite(v)))errors.push(i+1);else points.push(p);});window.StudioCharts.draw(graph,[{label:'編集中',points}],lut.x_label,lut.y_label,lut.name);status.textContent=errors.length?`不正な行: ${errors.slice(0,8).join(', ')}`:`${points.length}点 / 元の点を結ぶ表示用の補助線`;if(text.value!==initialText)editorLutChanges[lut.file]=text.value;else delete editorLutChanges[lut.file];}
    text.addEventListener('input',()=>{invalidateEditorPreview();redraw();});
    scale.addEventListener('click',()=>{const ratio=Number(factor.value)/100;if(!Number.isFinite(ratio)||ratio<=0||ratio>10){status.textContent='倍率は0より大きく1,000%以下にしてください';return;}text.value=text.value.split('\n').map(line=>line.replace(/^(\s*[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?\s*\|\s*)([+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?)/i,(_,x,y)=>x+Number((Number(y)*ratio).toPrecision(12)))).join('\n');invalidateEditorPreview();redraw();});
    reset.addEventListener('click',()=>{text.value=lut.text;invalidateEditorPreview();redraw();});card.addEventListener('toggle',()=>{if(card.open)redraw();});mount.append(card);
  }
  if(!luts.length)mount.append(node('p','編集できる2列LUTはありません。2D LUT・inline LUT・Lua等は未対応です。','muted'));
}
