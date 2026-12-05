'use strict';
const $ = id => document.getElementById(id);
const state = { token: '', cars: [], selected: null, report: null, busy: false, sequence: 0, demo: false };
const labels = {
  NAME: ['名称', ''], SHORT_NAME: ['略称', ''], WIDTH: ['幅', 'm'], RADIUS: ['半径', 'm'],
  RIM_RADIUS: ['リム半径', 'm'], RATE: ['ばね定数', 'N/m'], DAMP: ['減衰係数', 'N·s/m'],
  PRESSURE_STATIC: ['初期内圧', 'psi'], PRESSURE_IDEAL: ['基準内圧', 'psi'], FZ0: ['基準荷重', 'N'],
  DX_REF: ['縦グリップ基準', ''], DY_REF: ['横グリップ基準', ''], LS_EXPX: ['縦荷重感度の指数', ''],
  LS_EXPY: ['横荷重感度の指数', ''], RELAXATION_LENGTH: ['緩和長', 'm'],
  FRICTION_LIMIT_ANGLE: ['基準限界スリップ角', 'deg'], FALLOFF_LEVEL: ['限界後グリップ係数', ''],
  FALLOFF_SPEED: ['限界後の低下係数', ''], SIDEWALL_K_MULT: ['横剛性の倍率', ''], SIDEWALL_K_MULT_X: ['縦剛性の倍率', '']
};
function node(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
function showMessage(text, kind = '') { $('message').hidden = !text; $('message').className = `message ${kind}`; $('message').textContent = text; }
function busy(value) {
  state.busy = value;
  for (const id of ['browse', 'open', 'demo', 'refresh', 'check-csp', 'preview-update', 'draft-preview', 'draft-save', 'editor-preview-btn', 'editor-commit-btn']) $(id).disabled = value;
  for (const button of $('car-list').querySelectorAll('button')) button.disabled = value;
}
async function api(path, body) {
  const response = await fetch(`/api/${path}`, {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Studio-Token': state.token}, body: JSON.stringify(body || {})});
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || '読込に失敗しました');
  return result;
}
async function action(callback) {
  if (state.busy) return;
  busy(true); showMessage('処理しています…', 'busy');
  try { await callback(); showMessage(''); } catch (error) { showMessage(error.message, 'error'); } finally { busy(false); }
}
function renderCars() {
  const query = $('search').value.toLocaleLowerCase();
  const visible = state.cars.filter(car => `${car.name} ${car.id} ${car.brand}`.toLocaleLowerCase().includes(query));
  $('car-count').textContent = state.cars.length;
  $('car-list').replaceChildren();
  for (const car of visible) {
    const button = node('button', undefined, 'car-item' + (car.id === state.selected ? ' active' : ''));
    button.append(node('strong', car.name), node('small', [car.brand, car.unpacked ? 'DATA' : 'ACD / 未展開'].filter(Boolean).join(' · ')));
    button.disabled = state.busy;
    button.addEventListener('click', () => action(() => selectCar(car.id)));
    $('car-list').append(button);
  }
  if (!visible.length) $('car-list').append(node('p', '一致する車両はありません。', 'muted inset'));
}
async function openFolder(demo) {
  const result = await api(demo ? 'demo' : 'open', {path: $('folder').value});
  state.cars = result.cars; state.demo = result.demo; state.selected = null; state.report = null;
  $('workspace').hidden = true; $('welcome').hidden = false;
  $('root-label').textContent = result.root;
  $('folder').value = demo ? '' : result.root;
  $('mode').textContent = demo ? 'DEMO / 架空の設定データ' : 'LOCAL / REVIEW BEFORE WRITE';
  renderCars();
  await selectCar(state.cars[0].id);
}
async function selectCar(id) {
  state.editorLoadedFor = null;
  if (typeof currentEditorPreview !== 'undefined') currentEditorPreview = null;
  const sequence = ++state.sequence;
  const report = await api('inspect', {id, csp_id: $('csp-id').value.trim()});
  if (sequence !== state.sequence) return;
  state.selected = id; state.report = report;
  renderCars(); renderReport(); await renderGrip();
}
function renderReport() {
  const r = state.report;
  $('welcome').hidden = true; $('workspace').hidden = false;
  $('car-id').textContent = (state.demo ? 'DEMO · ' : '') + r.car.id;
  $('car-name').textContent = r.car.name; $('car-path').textContent = r.car.path;
  $('declaration').textContent = r.declaration;
  $('version').textContent = `car.ini VERSION = ${r.version ?? '不明'}`;
  $('environment').textContent = r.environment;
  $('scope-note').textContent = `${state.demo ? 'デモの数値は機能確認用の架空データです。 ' : ''}解析対象：${r.scope}。必要CSP ID：${r.required_id ?? '指定なし / 不明'}。機能の動作確認とモデルの精度検証は含みません。`;
  $('issue-count').textContent = r.diagnostics.filter(d => d.level !== 'info').length;
  $('tyre-model').textContent = `基本モデル VERSION: ${r.tyre_version ?? '不明'}　/　熱モデル: ${r.thermal_version ?? '指定なし / 不明'}`;
  $('compound').replaceChildren();
  for (const c of r.compounds) { const option = node('option', `${c.id} · ${c.name}`); option.value = c.id; $('compound').append(option); }
  if (!r.compounds.length) $('compound').append(node('option', 'コンパウンドを読み取れません'));
  $('compound').disabled = !r.compounds.length;
  renderTyres();
  renderTyreLuts(); renderFeatures(); renderDiagnostics(); renderCategories(); renderSources(); resetDraft();
  $('draft-required').value = '';

}
function renderTyres() {
  const c = state.report.compounds.find(c => String(c.id) === $('compound').value);
  $('tyre-values').replaceChildren();
  if (!c) { const tr = node('tr'); const td = node('td', 'タイヤのパラメーターを読み取れません。診断をご確認ください。', 'empty'); td.colSpan = 3; tr.append(td); $('tyre-values').append(tr); return; }
  for (const [key, [name, unit]] of Object.entries(labels)) {
    const tr = node('tr'); const title = node('td', `${name}${unit ? ` (${unit})` : ''}`);
    title.append(node('small', key)); tr.append(title);
    for (const side of ['front', 'rear']) {
      const td = node('td', c[side][key] ?? '—', 'numeric');
      td.title = `data/tyres.ini [${c[side + '_section']}] ${key}`;
      tr.append(td);
    }
    $('tyre-values').append(tr);
  }
}
function renderFeatures() {
  $('features').replaceChildren();
  for (const f of state.report.features) {
    const row = node('div', undefined, 'feature'); row.append(node('span', `[${f.section}]`), node('span', f.key), node('b', `= ${f.value}`), node('span', `tyres.ini:${f.line}`)); $('features').append(row);
  }
  if (!state.report.features.length) $('features').append(node('p', '既知の拡張キーの明示指定を検出しませんでした。未指定の既定動作や、未対応キーの有無は別途確認が必要です。', 'muted'));
}
function renderDiagnostics() {
  $('diagnostics').replaceChildren();
  for (const d of state.report.diagnostics.filter(d => $('severity').value === 'all' || d.level === $('severity').value)) {
    const card = node('article', undefined, `diagnostic ${d.level}`); const head = node('div', undefined, 'diagnostic-head');
    head.append(node('span', {error: 'エラー', warning: '注意', info: '情報'}[d.level]), node('span', d.code));
    card.append(head, node('p', d.message), node('code', d.source ? `${d.source}${d.line ? ':' + d.line : ''}` : '環境・読込状態'));
    $('diagnostics').append(card);
  }
  if (!$('diagnostics').children.length) $('diagnostics').append(node('p', 'この表示条件に該当する項目はありません。', 'empty'));
}
function renderSources() {
  $('files').replaceChildren();
  for (const f of state.report.files) { const row = node('tr'); row.append(node('td', f.file), node('td', `${f.bytes.toLocaleString()} B / ${f.encoding}`), node('td', f.sha256, 'hash')); $('files').append(row); }
  $('source-file').replaceChildren();
  for (const [index, source] of state.report.sources.entries()) { const option = node('option', source.file); option.value = index; $('source-file').append(option); }
  renderSourceValues();
}
function renderSourceValues() {
  $('source-values').replaceChildren();
  const source = state.report.sources[Number($('source-file').value)];
  if (source) $('source-values').append(sourceCard(source));
  else $('source-values').append(node('p', '読み取れるINIがありません。', 'empty'));
}
for (const tab of document.querySelectorAll('.tab')) tab.addEventListener('click', () => {
  for (const t of document.querySelectorAll('.tab')) { const active = t === tab; t.classList.toggle('active', active); $(`tab-${t.dataset.tab}`).hidden = !active; }
  if (tab.dataset.tab === 'editor' && state.selected && state.editorLoadedFor !== state.selected) action(renderEditorTab);
});
$('search').addEventListener('input', renderCars);
$('open').addEventListener('click', () => action(() => openFolder(false)));
$('folder').addEventListener('keydown', event => { if (event.key === 'Enter') action(() => openFolder(false)); });
$('demo').addEventListener('click', () => action(() => openFolder(true)));
$('browse').addEventListener('click', () => action(async () => { const result = await api('browse'); if (result.path) { $('folder').value = result.path; await openFolder(false); } }));
$('refresh').addEventListener('click', () => state.selected && action(() => selectCar(state.selected)));
$('check-csp').addEventListener('click', () => state.selected && action(() => selectCar(state.selected)));
$('compound').addEventListener('change', () => { renderTyres(); renderTyreLuts(); action(renderGrip); });
$('tyre-lut-scope').addEventListener('change', renderTyreLuts);
$('preview-update').addEventListener('click', () => action(renderGrip));
$('draft-preview').addEventListener('click', () => state.selected && action(previewDraft));
$('draft-save').addEventListener('click', () => state.draftId && action(saveDraft));
for (const id of ['draft-required', 'draft-rays', 'draft-smoothing', 'draft-lateral', 'draft-longitudinal', 'draft-angle']) $(id).addEventListener('input', resetDraft);
$('severity').addEventListener('change', () => state.report && renderDiagnostics());
$('source-file').addEventListener('change', renderSourceValues);

// Vehicle Cloner Dialog handlers
$('clone-btn').addEventListener('click', () => {
  if (!state.selected) return;
  const car = state.report.car;
  $('clone-new-id').value = `${car.id}_tune`;
  $('clone-new-name').value = `${car.name} [Physics Studio Tune]`;
  $('clone-dialog').showModal();
});
$('clone-cancel-btn').addEventListener('click', () => $('clone-dialog').close());
$('clone-form').addEventListener('submit', event => {
  event.preventDefault();
  const newId = $('clone-new-id').value.trim();
  const newName = $('clone-new-name').value.trim();
  $('clone-dialog').close();
  action(async () => {
    const res = await api('clone-car', { id: state.selected, new_id: newId, new_name: newName });
    showMessage(res.message, 'busy');
    await openFolder(state.demo);
    await selectCar(res.cloned_id);
    showMessage(`車両 '${res.cloned_id}' に切り替えました。独立して編集・走行可能です。`);
  });
});

// Editor preview and commit handlers
$('editor-preview-btn').addEventListener('click', () => action(previewEditorChanges));
$('editor-commit-btn').addEventListener('click', () => action(commitEditorChanges));

(async () => { busy(true); try { const response = await fetch('/api/session'); if (!response.ok) throw new Error('起動情報を取得できません'); state.token = (await response.json()).token; } catch (error) { showMessage(`${error.message}。起動し直してください。`, 'error'); return; } finally { busy(false); } })();
