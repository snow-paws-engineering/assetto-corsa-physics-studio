'use strict';
function graphCard(title,badge,series,x,y,note) {
  const card=node('article',undefined,'card chart-card'), head=node('div',undefined,'card-heading'), graph=node('div',undefined,'graph');
  head.append(node('h3',title),node('span',badge,'pill')); card.append(head,graph);
  window.StudioCharts.draw(graph,series,x,y,title);
  if(note) card.append(node('p',note,'curve-meta'));
  return card;
}
function matchingCurves(category,compoundId=null) {
  const result=[];
  for(const curve of state.report.curves) {
    const references=curve.references.filter(ref=>{
      if(ref.category!==category)return false;
      if(category!=='tyres'||compoundId===null)return true;
      const match=/^(?:THERMAL_)?(?:FRONT|REAR)(?:_(\d+))?$/.exec(ref.section);
      return !match||Number(match[1]||0)===compoundId;
    });
    if(references.length)result.push({curve,references});
  }
  return result;
}
function renderLuts(container,category,compoundId=null) {
  container.replaceChildren();
  for(const {curve,references} of matchingCurves(category,compoundId)) {
    const groups=new Map();
    for(const ref of references) { const key=ref.x_label+ref.y_label; if(!groups.has(key))groups.set(key,[]); groups.get(key).push(ref); }
    for(const refs of groups.values()) {
      const first=refs[0], source=refs.map(r=>`${r.source}:${r.line} [${r.section}] ${r.key}${r.ambiguous?'（重複・有効値未確定）':''}`).join('\n');
      const card=graphCard(curve.name,'設定LUT',[{label:'元の点列',points:curve.points}],first.x_label,first.y_label,source);
      card.append(node('p',first.description,'footnote'));
      if(curve.issues.length)card.append(node('p',curve.issues.join(' / '),'warning-text'));
      container.append(card);
    }
  }
  if(!container.children.length)container.append(node('p','このカテゴリ・コンパウンドに紐づく読込可能な2列LUTはありません。欠落・2D LUT・未解決設定は診断タブで確認できます。','empty'));
}
function renderTyreLuts() { renderLuts($('tyre-luts'),'tyres',$('tyre-lut-scope').value==='all'?null:Number($('compound').value)); }
async function renderGrip() {
  const sequence=(state.gripSequence||0)+1; state.gripSequence=sequence;
  $('grip-graphs').replaceChildren(); $('model-parameters').replaceChildren();
  if(!state.report.compounds.length) { $('model-description').textContent='コンパウンドが読めないため近似計算できません。'; return; }
  const result=await api('tyre-preview',{id:state.selected,compound_id:Number($('compound').value),load:$('preview-load').value,peak_ratio:Number($('preview-slip').value)/100});
  if(state.gripSequence!==sequence)return;
  $('model-description').textContent=`${result.model}。Fz=${result.load} N/輪、縦ピーク率=${result.peak_ratio*100}%。${result.limitations}`;
  $('model-formula').textContent=result.formula;
  for(const p of result.parameters)$('model-parameters').append(node('p',`${p.side}・${p.direction==='y'?'横':'縦'}: μref=${p.mu_ref}, Fz0=${p.fz0} N, n=${p.exponent}, この荷重のμpeak=${p.mu_peak.toFixed(3)}, ピーク位置=${p.peak_slip.toFixed(2)}${p.direction==='y'?' deg':'%'}`,'muted'));
  for(const message of [...result.assumptions,...result.unavailable])$('model-parameters').append(node('p',message,'warning-text'));
  const definitions=[['fy','横力とスリップ角','スリップ角 α (deg)','横力 Fy (N)'],['muy','横方向の摩擦係数 μy','スリップ角 α (deg)','μy = Fy / Fz'],['fx','縦力とスリップ率','スリップ率 κ (%)','縦力 Fx (N)'],['mux','縦方向の摩擦係数 μx','スリップ率 κ (%)','μx = Fx / Fz'],['load_y','横ピーク力の荷重感度','垂直荷重 Fz (N)','横ピーク力 (N)'],['load_x','縦ピーク力の荷重感度','垂直荷重 Fz (N)','縦ピーク力 (N)']];
  for(const [key,title,x,y] of definitions)$('grip-graphs').append(graphCard(title,'近似 / 純スリップ',result.series[key],x,y,result.unavailable.length?result.unavailable.join(' / '):'前輪・後輪を比較。ゲーム内の計測値ではありません。'));
}
function sourceCard(source,details=true) {
  const card=node('article',undefined,'card'); card.append(node('h3',`${source.title} · ${source.file}`),node('p',source.description,'muted'));
  function callout(text) { card.append(node('p',text,'model-callout')); }
  if(source.file==='suspensions.ini')for(const side of ['FRONT','REAR']) { const e=source.sections[side]?.TYPE,value=e?.length===1?e[0].value:'不明',names={DWB:'ダブルウィッシュボーン',STRUT:'ストラット',AXLE:'車軸式'}; callout(`${side}: ${value} ${names[value]||''}`); }
  if(source.file==='aero.ini')callout(`検出した空力要素: ${Object.keys(source.sections).filter(s=>/^WING_\d+$/.test(s)).length} / 実効値は姿勢やLUTにも依存します。`);
  if(source.file==='drivetrain.ini') { const e=source.sections.TRACTION?.TYPE; callout(`駆動構成: ${e?.length===1?e[0].value:'不明'}`); }
  if(source.file==='tyres.ini')callout(`基本モデル版: ${state.report.tyre_version??'不明'} / 熱モデル: ${state.report.thermal_version??'不明'} / ${state.report.compounds.length}コンパウンド。拡張キーとモデル版を組み合わせて確認します。`);
  if(!details)return card;
  const disclosure=node('details'); disclosure.append(node('summary','設定値と説明を表示'));
  for(const [section,keys] of Object.entries(source.sections)) {
    disclosure.append(node('h3',`[${section}]`,'source-section')); const table=node('table'),body=node('tbody');
    for(const [key,entries] of Object.entries(keys))for(const entry of entries) { const row=node('tr'), name=node('td',key); name.append(node('small',source.key_descriptions[key])); row.append(name,node('td',entry.value,'source-value'),node('td',`${entry.line}行${entries.length>1?' / 重複':''}`)); body.append(row); }
    table.append(body); const scroll=node('div',undefined,'table-scroll'); scroll.append(table); disclosure.append(scroll);
  }
  card.append(disclosure); return card;
}
function renderCategories() {
  $('category-panels').replaceChildren();
  for(const category of ['general','suspension','powertrain','aero','controls','other']) {
    const metadata=state.report.categories[category],panel=node('section',undefined,'panel'); panel.id=`tab-${category}`;
    const tab=document.querySelector(`.tab[data-tab="${category}"]`); panel.hidden=!tab || !tab.classList.contains('active');
    panel.append(node('h3',metadata.title),node('p',metadata.description,'muted'));
    const files=state.report.sources.filter(s=>s.category===category);
    if(category==='general') { const metrics=node('div',undefined,'vehicle-grid'); for(const [name,value,unit] of [['車重',state.report.vehicle.mass,'kg'],['慣性ボックス',state.report.vehicle.inertia,'m / 3成分']]) { const card=node('article',undefined,'card vehicle-metric'); card.append(node('small',name),node('strong',value??'不明'),node('p',unit,'footnote')); metrics.append(card); } panel.append(metrics); }
    if(category==='suspension') { renderSuspensionKinematics(panel); }
    if(category==='powertrain') { renderPowertrainAnalysis(panel); }
    if(!files.length)panel.append(node('p','このカテゴリのINIを読み取れませんでした。モデルの構成は不明です。','empty'));
    for(const source of files)panel.append(sourceCard(source));
    const graphs=node('div',undefined,'graph-grid'); renderLuts(graphs,category); panel.append(graphs); $('category-panels').append(panel);
  }
}
function resetDraft() { state.draftId=null; $('draft-result').replaceChildren(); $('draft-save').hidden=true; $('draft-saved').textContent=''; }
async function previewDraft() {
  resetDraft();
  const result=await api('draft-preview',{id:state.selected,expected_hashes:Object.fromEntries(state.report.files.map(f=>[f.file,f.sha256])),options:{required_id:$('draft-required').value.trim(),rays:$('draft-rays').checked,smoothing:$('draft-smoothing').checked,LATERAL_RAYS:Number($('draft-lateral').value),LONGITUDINAL_RAYS:Number($('draft-longitudinal').value),MAX_RAY_ANGLE:Number($('draft-angle').value)}});
  state.draftId=result.preview_id;
  for(const warning of result.warnings)$('draft-result').append(node('p',warning,'warning-text'));
  for(const patch of result.patches) { const card=node('article',undefined,'card'); card.append(node('h3',patch.file),node('pre',patch.diff,'diff')); $('draft-result').append(card); }
  $('draft-save').hidden=false;
}
async function renderSuspensionKinematics(container) {
  const mount = node('div', undefined, 'suspension-kinematics-section');
  mount.append(node('p', 'サスペンション幾何学キネマティクスを解析中…', 'muted'));
  container.append(mount);

  try {
    const res = await api('suspension-kinematics', { id: state.selected });
    mount.replaceChildren();
    if (!res || !res.available) {
      mount.append(node('p', res?.error || 'サスペンション設定が見つかりません', 'empty'));
      return;
    }

    const card = node('article', undefined, 'card');
    const head = node('div', undefined, 'card-heading');
    head.append(node('h3', 'サスペンション ジオメトリ & キネマティクス特性'), node('span', 'リアルタイム運動解析', 'pill'));
    card.append(head);
    card.append(node('p', 'suspensions.ini のハードポイントから、バンプ/リバウンド行程（-50mm〜+50mm）におけるキャンバー角、トー角（バンプステア）、トレッド変化、ロールセンター高さ、バネ・減衰力、FFBトルク特性を算出。スライダーでリアルタイムに調整確認できます。', 'muted'));

    const general = res.general;
    if (general) {
      const generalCard = node('article', undefined, 'card vehicle-metric');
      generalCard.append(
        node('small', '車両バランス・ジェネラル'),
        node('strong', general.front_weight_pct !== null ? `重量配分 前 ${general.front_weight_pct}% / 後 ${general.rear_weight_pct}%` : '重量配分: 未設定'),
        node('p', `車重 ${general.total_mass_kg ?? '-'} kg | ホイールベース ${general.wheelbase_m ?? '-'} m | フロントトレッド ${general.front_track_m} m | リアトレッド ${general.rear_track_m} m | ARB 前後 ${general.arb_front ?? '-'} / ${general.arb_rear ?? '-'}`, 'footnote')
      );
      card.append(generalCard);
    }

    const grid = node('div', undefined, 'vehicle-grid');
    for (const side of ['FRONT', 'REAR']) {
      const axle = res.axles[side];
      if (!axle) continue;
      const label = side === 'FRONT' ? '前輪 (FRONT)' : '後輪 (REAR)';
      if (!axle.valid) {
        const item = node('article', undefined, 'card vehicle-metric');
        item.append(node('small', label), node('strong', '解析不可'), node('p', axle.error, 'footnote'));
        grid.append(item);
        continue;
      }
      const st = axle.static;
      const rch = st.roll_center_height_mm !== null ? `${st.roll_center_height_mm} mm` : '無限遠 / 平行';
      const item = node('article', undefined, 'card vehicle-metric');
      item.id = `metric-${side.toLowerCase()}`;
      item.append(
        node('small', `${label} · ${axle.type}`),
        node('strong', `キャンバー: ${st.camber_deg}° / トー: ${st.toe_deg}°`),
        node('p', `キャスター: ${st.caster_deg}° | KPI: ${st.kpi_deg}° | スクラブ: ${st.scrub_radius_mm}mm | 静止RC高: ${rch}`, 'footnote')
      );
      const damper = node('p',
        `縮み低速/高速: ${axle.damp_bump ?? '-'} / ${axle.damp_fast_bump ?? '-'} N·s/m (切替 ${axle.damp_fast_bump_thresh ?? '-'} m/s)`,
        'footnote');
      const rebound = node('p',
        `リバウンド低速/高速: ${axle.damp_rebound ?? '-'} / ${axle.damp_fast_rebound ?? '-'} N·s/m (切替 ${axle.damp_fast_rebound_thresh ?? '-'} m/s)`,
        'footnote');
      const reboundStop = node('p',
        `リバウンドストップ隙間: ${axle.bumpstop_dn_mm ?? '-'} mm | バンプストップ隙間: ${axle.bumpstop_up_mm ?? '-'} mm`,
        'footnote');
      item.append(
        node('p', `バネ定数: ${axle.spring_rate ?? '-'} N/m | プログレッシブ: ${axle.prog_spring_rate ?? '-'} N/m² | ストップ剛性: ${axle.bump_stop_rate ?? '-'} N/m`, 'footnote'),
        node('p', `バネ下質量 (HUB_MASS): ${axle.hub_mass ?? '-'} kg | リムオフセット: ${axle.rim_offset ?? '-'} m | トレッド: ${axle.track} m`, 'footnote'),
        damper, rebound, reboundStop
      );
      grid.append(item);
    }
    card.append(grid);

    // Interactive Real-time Tuning Panel
    const liveCtrl = node('details', undefined, 'card');
    liveCtrl.style.marginTop = '16px';
    const ctrlSummary = node('summary', 'サスペンション & FFB のリアルタイム調整スライダー（即時グラフ反映）');
    liveCtrl.append(ctrlSummary);

    const fAxle = res.axles.FRONT;
    const liveAvailable = Boolean(window.KinematicsSim && fAxle?.valid && fAxle.type === 'DWB');
    const ctrlGrid = node('div', undefined, 'editor-grid');

    function createSlider(label, id, min, max, step, val, unit) {
      const b = node('div', undefined, 'editor-field');
      const l = node('label', `${label}: `);
      const vSpan = node('span', `${val} ${unit}`);
      l.append(vSpan);
      const input = node('input');
      input.type = 'range';
      input.id = id;
      input.min = min; input.max = max; input.step = step; input.value = val;
      input.addEventListener('input', () => { vSpan.textContent = `${input.value} ${unit}`; updateLiveSim(); });
      b.append(l, input);
      return b;
    }

    ctrlGrid.append(createSlider('バンプストップ距離 (BUMPSTOP_UP)', 'sim-bs-up', '0', '500', '1', fAxle?.bumpstop_up_mm ?? 45, 'mm'));
    ctrlGrid.append(createSlider('追加パッカー (0〜PACKER_RANGE)', 'sim-packer', '0', String(Math.max(0, fAxle?.packer_range_mm ?? 0)), '1', 0, 'mm'));
    ctrlGrid.append(createSlider('リバウンド停止距離 (BUMPSTOP_DN)', 'sim-bs-dn', '0', '500', '1', fAxle?.bumpstop_dn_mm ?? 40, 'mm'));
    ctrlGrid.append(createSlider('バネ定数 (SPRING_RATE)', 'sim-spring-rate', '0', String(Math.max(1000, Math.ceil((fAxle?.spring_rate || 50000) * 2))), '100', fAxle?.spring_rate ?? 50000, 'N/m'));
    ctrlGrid.append(createSlider('プログレッシブ係数', 'sim-progressive-rate', '0', String(Math.max(1000, Math.ceil((fAxle?.prog_spring_rate || 0) * 2))), '100', fAxle?.prog_spring_rate ?? 0, 'N/m²'));
    ctrlGrid.append(createSlider('ストップ剛性 (BUMP_STOP_RATE)', 'sim-stop-rate', '0', String(Math.max(1000, Math.ceil((fAxle?.bump_stop_rate || 40000) * 2))), '100', fAxle?.bump_stop_rate ?? 40000, 'N/m'));
    ctrlGrid.append(createSlider('縮み高速閾値 (BUMPTHRESHOLD)', 'sim-thresh', '0.02', '0.40', '0.01', fAxle?.damp_fast_bump_thresh || 0.10, 'm/s'));
    ctrlGrid.append(createSlider('リバウンド高速閾値 (REBOUNDTHRESHOLD)', 'sim-rebound-thresh', '0.02', '0.40', '0.01', fAxle?.damp_fast_rebound_thresh || 0.10, 'm/s'));
    ctrlGrid.append(createSlider('アッパーアーム取付高さ (Front Y)', 'sim-arm-y', '-0.05', '0.05', '0.002', 0.000, 'm'));
    ctrlGrid.append(createSlider('タイロッド前後オフセット (Steer Z)', 'sim-steer-z', '-0.05', '0.05', '0.002', 0.000, 'm'));
    ctrlGrid.append(createSlider('FFBゲイン / アシスト比', 'sim-ffb-gain', '0.2', '2.5', '0.05', 1.0, 'x'));

    liveCtrl.append(ctrlGrid);
    liveCtrl.hidden = !liveAvailable;
    card.append(liveCtrl);
    if (!liveAvailable) {
      card.append(node('p', 'フロントはSTRUT等のため、DWB用リアルタイム調整は停止し、実データからの前後静的カーブを表示します。', 'muted'));
    }
    mount.append(card);

    // Build Kinematics Graphs Container
    const graphs = node('div', undefined, 'graph-grid');
    mount.append(graphs);

    // Function to re-render all curves in real-time
    function updateLiveSim() {
      graphs.replaceChildren();

      // Static curves remain available for both axles, even without the front live simulator.
      for (const side of ['FRONT', 'REAR']) {
        if (side === 'FRONT' && liveAvailable) continue;
        const axle = res.axles[side];
        if (!axle?.valid) continue;
        const label = side === 'FRONT' ? '前輪 (FRONT)' : '後輪 (REAR)';
        if (axle.curves?.camber?.length) {
          graphs.append(graphCard(`キャンバー角変化 [${label}]`, '静的解析', [{ label, points: axle.curves.camber }], 'ストローク (mm) / バンプ(+)・リバウンド(-)', 'キャンバー角 (deg)', '静的ハードポイントから算出'));
        }
        if (axle.curves?.toe?.length) {
          graphs.append(graphCard(`トー角変化 / バンプステア [${label}]`, '静的解析', [{ label, points: axle.curves.toe }], 'ストローク (mm) / バンプ(+)・リバウンド(-)', 'トー角 (deg)', 'バンプ・リバウンド時のタイヤ向き変化'));
        }
        if (axle.curves?.roll_center?.length) {
          graphs.append(graphCard(`ロールセンター高さ [${label}]`, '静的解析', [{ label, points: axle.curves.roll_center }], 'ストローク (mm)', 'ロールセンター高 (mm)', '瞬間中心の解析値'));
        }
        if (axle.curves?.track_delta?.length) {
          graphs.append(graphCard(`トレッド変化 [${label}]`, '静的解析', [{ label, points: axle.curves.track_delta }], 'ストローク (mm)', 'トレッド変化 (mm)', '静止位置からのトレッド幅変化'));
        }
        if (axle.curves?.spring_force?.length) {
          graphs.append(graphCard(`バネ反力 & リバウンドストップ [${label}]`, '静的解析', [
            { label: '合成反力', points: axle.curves.spring_force },
            { label: 'メインスプリング', points: axle.curves.spring_main },
            { label: 'バンプストップ', points: axle.curves.spring_bump_stop },
            { label: 'リバウンドストップ', points: axle.curves.spring_rebound_stop }
          ], 'ストローク (mm) / バンプ(+)・リバウンド(-)', '反力 (N)', '負ストローク側の急峻な反力がリバウンドストップです'));
        }
        if (axle.curves?.damper_force?.length) {
          graphs.append(graphCard(`ダンパー減衰力 [${label}]`, '静的解析', [{ label: '縮み (+) / リバウンド (-)', points: axle.curves.damper_force }], 'ピストン速度 (m/s)', '減衰力 (N)', '負速度域はリバウンド側の減衰力'));
        }
      }

      if (!liveAvailable) return;

      const bsUp = Number($('sim-bs-up').value) / 1000.0;
      const packer = Number($('sim-packer').value) / 1000.0;
      const bsDn = Number($('sim-bs-dn').value) / 1000.0;
      const thresh = Number($('sim-thresh').value);
      const reboundThresh = Number($('sim-rebound-thresh').value);
      const dY = Number($('sim-arm-y').value);
      const dZ = Number($('sim-steer-z').value);
      const ffbGain = Number($('sim-ffb-gain').value);

      // Clone front geometry with slider offsets
      const srcFront = state.report.sources.find(s => s.file === 'suspensions.ini')?.sections?.FRONT || {};
      function parseV(k, def) {
        const raw = srcFront[k]?.[0]?.value;
        if (!raw) return def;
        const p = raw.replace(',', ' ').split(/\s+/).map(Number);
        return p.length >= 3 && p.slice(0, 3).every(Number.isFinite) ? p.slice(0, 3) : def;
      }
      function parseN(k, def) {
        const n = Number(srcFront[k]?.[0]?.value);
        return Number.isFinite(n) ? n : def;
      }
      const geoLive = {
        track: fAxle.track,
        basey: parseN('BASEY', -0.135),
        static_camber: fAxle.static.camber_deg,
        toe_out: fAxle.static.toe_deg,
        spring_rate: Number($('sim-spring-rate').value),
        prog_spring_rate: Number($('sim-progressive-rate').value),
        bump_stop_rate: Number($('sim-stop-rate').value),
        bumpstop_up: bsUp,
        packer_range: fAxle.packer_range_mm / 1000.0,
        packer_inserted: packer,
        bumpstop_dn: bsDn,
        damp_bump: fAxle.damp_bump,
        damp_fast_bump: fAxle.damp_fast_bump,
        damp_fast_bump_thresh: thresh,
        damp_rebound: fAxle.damp_rebound,
        damp_fast_rebound: fAxle.damp_fast_rebound,
        damp_fast_reb_thresh: reboundThresh,
        ffb_gain: ffbGain,
        hub0: [ fAxle.track / 2.0, 0, 0 ],
        wbcar_bottom_front: parseV('WBCAR_BOTTOM_FRONT', [0.34, -0.09, 0.22]),
        wbcar_bottom_rear: parseV('WBCAR_BOTTOM_REAR', [0.34, -0.09, -0.16]),
        wbtyre_bottom: parseV('WBTYRE_BOTTOM', [0.72, -0.13, 0.02]),
        wbcar_top_front: [parseV('WBCAR_TOP_FRONT', [0.44, 0.16, 0.18])[0], parseV('WBCAR_TOP_FRONT', [0.44, 0.16, 0.18])[1] + dY, parseV('WBCAR_TOP_FRONT', [0.44, 0.16, 0.18])[2]],
        wbcar_top_rear: [parseV('WBCAR_TOP_REAR', [0.44, 0.16, -0.14])[0], parseV('WBCAR_TOP_REAR', [0.44, 0.16, -0.14])[1] + dY, parseV('WBCAR_TOP_REAR', [0.44, 0.16, -0.14])[2]],
        wbtyre_top: parseV('WBTYRE_TOP', [0.66, 0.18, 0.01]),
        wbcar_steer: parseV('WBCAR_STEER', [0.38, -0.04, -0.18]),
        wbtyre_steer: [parseV('WBTYRE_STEER', [0.70, -0.05, -0.15])[0], parseV('WBTYRE_STEER', [0.70, -0.05, -0.15])[1], parseV('WBTYRE_STEER', [0.70, -0.05, -0.15])[2] + dZ]
      };

      const simRes = window.KinematicsSim.simulate(geoLive, -50.0, 50.0, 41);
      function liveOrStatic(livePoints, staticPoints) {
        const valid = (livePoints || []).filter(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1]));
        return valid.length ? valid : staticPoints;
      }

      // Update static metric card text
      const stEl = $('metric-front');
      if (stEl) {
        const rcStr = simRes.static.roll_center_y_mm !== null ? `${simRes.static.roll_center_y_mm.toFixed(1)} mm` : '無限遠';
        stEl.querySelector('strong').textContent = `キャンバー: ${simRes.static.camber_deg.toFixed(2)}° / トー: ${simRes.static.toe_deg.toFixed(2)}°`;
        stEl.querySelector('p').textContent = `キャスター: ${simRes.static.caster_deg.toFixed(2)}° | KPI: ${simRes.static.kpi_deg.toFixed(2)}° | 静止RC高: ${rcStr}`;
      }

      graphs.append(graphCard('キャンバー角変化 [前輪 FRONT]', 'リアルタイム / 元設定フォールバック', [{ label: '前輪 (FRONT)', points: liveOrStatic(simRes.curves.camber, fAxle.curves.camber) }], 'ストローク (mm) / バンプ(+)・リバウンド(-)', 'キャンバー角 (deg)', '設定ハードポイントまたは調整値から算出'));
      graphs.append(graphCard('トー角変化 / バンプステア [前輪 FRONT]', 'リアルタイム / 元設定フォールバック', [{ label: '前輪 (FRONT)', points: liveOrStatic(simRes.curves.toe, fAxle.curves.toe) }], 'ストローク (mm) / バンプ(+)・リバウンド(-)', 'トー角 (deg)', 'タイロッド点変更に伴うバンプステア特性'));
      graphs.append(graphCard('ロールセンター高さ [前輪 FRONT]', 'リアルタイム / 元設定フォールバック', [{ label: '前輪 (FRONT)', points: liveOrStatic(simRes.curves.roll_center, fAxle.curves.roll_center) }], 'ストローク (mm)', 'ロールセンター高 (mm)', '有効点がない場合はsuspensions.iniからの解析値を表示'));
      graphs.append(graphCard('トレッド変化 [前輪 FRONT]', 'リアルタイム / 元設定フォールバック', [{ label: '前輪 (FRONT)', points: liveOrStatic(simRes.curves.track_delta, fAxle.curves.track_delta) }], 'ストローク (mm)', 'トレッド変化 (mm)', '静止位置からのトレッド幅変化'));
      graphs.append(graphCard('バネ・バンプストップ合成反力線図', 'リアルタイム反力', [
        { label: '合計反力', points: simRes.curves.spring_total },
        { label: 'メインスプリング', points: simRes.curves.spring_main },
        { label: 'バンプストップ反力', points: simRes.curves.spring_bump_stop },
        { label: 'リバウンドストップ反力', points: simRes.curves.spring_rebound_stop }
      ], 'ストローク (mm) / バンプ(+)・リバウンド(-)', '反力 (N)', `バンプ停止 ${Math.max(0, bsUp*1000-packer*1000)}mm / リバウンド停止 -${bsDn*1000}mm。合成反力に両側のストップ反力を加算`));
      graphs.append(graphCard('ダンパー減衰力線図 (Damper Force)', '二段減衰モデル', [{ label: '縮み (+) / リバウンド (-)', points: simRes.curves.damper }], 'ピストン速度 (m/s)', '減衰力 (N)', `縮み閾値 ${thresh} m/s / リバウンド閾値 ${reboundThresh} m/s。負速度域はリバウンド側です`));
      graphs.append(graphCard('ステアリング FFB 反力線図 (Steering Force)', 'FFBシミュレータ', [
        { label: '総合ステアリング反力 (N·m)', points: simRes.curves.ffb },
        { label: 'タイヤSAT (N·m)', points: simRes.curves.sat },
        { label: '横力 Fy (×0.01 N)', points: simRes.curves.fy.map(([a, f]) => [a, f * 0.01]) }
      ], 'スリップ角 α (deg)', 'トルク (N·m)', `キャスター角 ${simRes.static.caster_deg.toFixed(1)}° によるメカニカルトレール＋空気トレールによる手応え抜けの可視化`));
    }

    // Initial draw
    updateLiveSim();
  } catch (err) {
    mount.replaceChildren();
    mount.append(node('p', `キネマティクス解析エラー: ${err.message}`, 'warning-text'));
  }
}

async function renderPowertrainAnalysis(container) {
  const mount = node('div', undefined, 'powertrain-analysis-section');
  mount.append(node('p', 'パワートレイン・出力特性を解析中…', 'muted'));
  container.append(mount);

  try {
    const res = await api('powertrain', { id: state.selected });
    mount.replaceChildren();
    if (!res || !res.available) {
      mount.append(node('p', 'エンジンまたはギア比の設定を読み取れませんでした', 'empty'));
      return;
    }

    const card = node('article', undefined, 'card');
    const head = node('div', undefined, 'card-heading');
    head.append(node('h3', 'エンジン出力 & 駆動系ダイアグラム'), node('span', 'パワートレイン総合解析', 'pill'));
    card.append(head);

    if (res.awd?.available) {
      const awdCard = node('article', undefined, 'card');
      const awdTitle = res.awd.drive_type ? `AWD制御 (${res.awd.drive_type})` : 'AWD制御';
      awdCard.append(node('h3', awdTitle));
      for (const [sectionName, values] of Object.entries(res.awd.sections || {})) {
        const entries = Object.entries(values).map(([key, value]) => `${key}=${value}`).join(' | ');
        awdCard.append(node('p', `[${sectionName}] ${entries || '設定なし'}`, 'footnote'));
      }
      if (res.awd.controllers?.length) {
        const flow = node('p', '制御フロー: 入力センサー/速度・ギア・ブレーキ → 各コントローラーの LUT / 係数変換 → ADD/MULT/COMBINE合成 → 前後デフ配分', 'muted');
        awdCard.append(flow);
        for (const controller of res.awd.controllers) {
          const values = Object.entries(controller.values).map(([key, value]) => `${key}=${value}`).join(' | ');
          const combineText = controller.combination ? `合成方法: ${controller.combination}` : '合成方法: 未明示';
          awdCard.append(node('h4', `${controller.name} (${controller.source})`));
          awdCard.append(node('p', `${combineText} | ${values}`, 'footnote'));
          for (const lut of controller.inline_luts) {
            awdCard.append(node('p', `インラインLUT ${lut.key}: ` + lut.points.map(p => `${p[0]}=${p[1]}`).join(' | '), 'footnote'));
            if (lut.points.length) {
              const graphs = node('div', undefined, 'graph-grid');
              graphs.append(graphCard(`${controller.name} ${lut.key}`, 'インラインLUT', [{ label: '出力', points: lut.points }], '入力値', '出力値', 'LUT点列を結線して表示'));
              awdCard.append(graphs);
            }
          }
          for (const lut of controller.lut_refs) {
            awdCard.append(node('p', `LUT参照 ${lut.key}: ${lut.value}`, 'footnote'));
            const matched = (state.report.curves || []).find(c => c.name === lut.value);
            if (matched?.points?.length) {
              const lutGraph = node('div', undefined, 'graph-grid');
              lutGraph.append(graphCard(`${controller.name} ${lut.key}`, '参照LUT', [{ label: lut.value, points: matched.points }], matched.x_label || '入力値', matched.y_label || '出力値', lut.value));
              awdCard.append(lutGraph);
            }
          }
        }
      } else {
        awdCard.append(node('p', 'ctrl_awd2.ini に CONTROLLER セクションは見つかりませんでした。', 'footnote'));
      }
      card.append(awdCard);
    }

    const grid = node('div', undefined, 'vehicle-grid');
    const pt = res.peak_torque, pp = res.peak_power;
    const tpt = res.turbo_peak_torque, tpp = res.turbo_peak_power;

    const itemTorque = node('article', undefined, 'card vehicle-metric');
    if (tpt) {
      itemTorque.append(node('small', '最大トルク (ターボ過給時)'), node('strong', `${tpt.value} N·m`), node('p', `@ ${tpt.rpm} rpm (NA時: ${pt.value} N·m)`, 'footnote'));
    } else {
      itemTorque.append(node('small', '最大エンジントルク (NA)'), node('strong', `${pt.value} N·m`), node('p', `@ ${pt.rpm} rpm`, 'footnote'));
    }
    grid.append(itemTorque);

    const itemPower = node('article', undefined, 'card vehicle-metric');
    if (tpp) {
      itemPower.append(node('small', '最高出力 (ターボ過給時)'), node('strong', `${tpp.ps} PS (${tpp.kw} kW)`), node('p', `@ ${tpp.rpm} rpm (NA時: ${pp.ps} PS)`, 'footnote'));
    } else {
      itemPower.append(node('small', '最高出力 (NA)'), node('strong', `${pp.ps} PS (${pp.kw} kW)`), node('p', `@ ${pp.rpm} rpm`, 'footnote'));
    }
    grid.append(itemPower);

    const itemSpec = node('article', undefined, 'card vehicle-metric');
    const turboLabel = res.has_turbo
      ? (res.turbos.length > 1
        ? `ツイン等複数ターボ (${res.turbos.length}基)`
        : `シングルターボ (各最大 ${res.turbos[0].max_boost} bar)`)
      : '自然吸気 (NA)';
    itemSpec.append(node('small', '過給機・リミッター'), node('strong', turboLabel), node('p', `回転リミット: ${res.limiter} rpm`, 'footnote'));
    grid.append(itemSpec);

    card.append(grid);
    mount.append(card);

    const graphs = node('div', undefined, 'graph-grid');
    const pwrCurves = [];
    if (res.curves.torque.length) pwrCurves.push({ label: 'トルク (N·m)', points: res.curves.torque });
    if (res.curves.power_ps.length) pwrCurves.push({ label: '馬力 (PS)', points: res.curves.power_ps });
    if (pwrCurves.length) {
      graphs.append(graphCard('エンジントルク & 馬力特性 (Power & Torque)', '計算値', pwrCurves, 'エンジン回転数 (rpm)', 'トルク (N·m) / 出力 (PS)', 'トルクカーブから物理計算したエンジン出力曲線'));
    }

    if (res.has_turbo && res.curves.turbo_boost.length) {
      const turboSeries = [
        { label: '過給圧 (bar)', points: res.curves.turbo_boost.map(([r, b]) => [r, b * 100]) },
        { label: '過給後トルク (N·m)', points: res.curves.turbo_torque }
      ];
      for (const [name, points] of Object.entries(res.curves.turbo_individual_boost || {})) {
        turboSeries.push({ label: `${name} 個別過給圧 (bar)`, points: points.map(([r, b]) => [r, b * 100]) });
      }
      graphs.append(graphCard('ターボ過給特性 (Turbo Boost & Torque)', '過給モデル', turboSeries, 'エンジン回転数 (rpm)', '過給圧 (×0.01 bar) / トルク (N·m)', '各ターボの過給圧を合算した立ち上がりと実効トルク'));
    }

    if (res.gears && res.gears.curves.length) {
      const gearSeries = res.gears.curves.map(g => ({ label: g.label, points: g.points }));
      graphs.append(graphCard('シフト線図 / ギア比ダイアグラム', '駆動系計算', gearSeries, '車速 (km/h)', 'エンジン回転数 (rpm)', `タイヤ半径 ${res.gears.tyre_radius}m / 最終減速比 ${res.gears.final}。各段の車速と回転数（レブリミット ${res.limiter} rpm）`));
    }

    mount.append(graphs);
  } catch (err) {
    mount.replaceChildren();
    mount.append(node('p', `パワートレイン解析エラー: ${err.message}`, 'warning-text'));
  }
}

async function renderEditorTab() {
  currentEditorPreview = null;
  const container = $('editor-fields');
  container.replaceChildren();
  $('editor-diff-result').replaceChildren();
  $('editor-commit-btn').hidden = true;
  $('editor-status-msg').textContent = '編集可能なパラメータを読込中…';

  try {
    const params = await api('editable-parameters', { id: state.selected });
    container.replaceChildren();
    $('editor-status-msg').textContent = '';
    mountQuickTuning(params, container);

    const search = node('input');
    search.type = 'search';
    search.placeholder = 'ファイル・セクション・キー・値を検索';
    search.setAttribute('aria-label', '編集パラメータの検索');
    search.style.gridColumn = '1 / -1';
    container.append(search);

    const groups = new Map();
    for (const [id, p] of Object.entries(params)) {
      const groupKey = `${p.file} [${p.section}]`;
      if (!groups.has(groupKey)) {
        const group = node('details', undefined, 'card editor-param-group');
        group.open = groupKey === 'data/car.ini [BASIC]' || groupKey === 'data/suspensions.ini [FRONT]' || groupKey === 'data/suspensions.ini [REAR]';
        group.dataset.searchText = groupKey.toLowerCase();
        const fields = node('div', undefined, 'editor-grid');
        group.append(node('summary', `${groupKey}`), fields);
        groups.set(groupKey, { group, fields });
        container.append(group);
      }

      const box = node('div', undefined, 'editor-field');
      const lbl = node('label', `${p.label} ${p.unit ? `(${p.unit})` : ''}`);
      lbl.setAttribute('for', `edit-${id}`);
      lbl.append(node('small', `${p.file} [${p.section}] ${p.key}`));
      const input = node('input');
      input.id = `edit-${id}`;
      input.type = p.type === 'text' || p.type === 'vec3' ? 'text' : 'number';
      if (input.type === 'number') {
        input.step = p.type === 'int' ? '1' : 'any';
        if (p.min !== null && p.min !== undefined) input.min = String(p.min);
        if (p.max !== null && p.max !== undefined) input.max = String(p.max);
      }
      input.value = p.current_value ?? '';
      input.dataset.originalValue = input.value;
      input.dataset.paramId = id;
      input.addEventListener('input', invalidateEditorPreview);
      if (p.current_value === null) input.placeholder = '未指定（追加する場合だけ入力）';
      if (p.description) lbl.append(node('small', p.description));
      box.dataset.searchText = `${groupKey} ${p.key} ${p.label} ${p.current_value ?? ''}`.toLowerCase();
      box.append(lbl, input);
      groups.get(groupKey).fields.append(box);
    }

    search.addEventListener('input', () => {
      const query = search.value.trim().toLowerCase();
      for (const { group, fields } of groups.values()) {
        let visibleCount = 0;
        for (const field of fields.children) {
          const visible = !query || field.dataset.searchText.includes(query);
          field.hidden = !visible;
          if (visible) visibleCount++;
        }
        group.hidden = visibleCount === 0;
        if (query && visibleCount) group.open = true;
      }
    });

    const editableCount = Object.values(params).filter(p => p.current_value !== null).length;
    $('editor-status-msg').textContent = `${editableCount} 個の読込済みキーを編集可能です。重複キーは安全のため編集対象から除外しています。`;
    await mountLutEditor();
    state.editorLoadedFor = state.selected;
  } catch (err) {
    $('editor-status-msg').textContent = `パラメータ読込エラー: ${err.message}`;
  }
}

let currentEditorPreview = null;
async function previewEditorChanges() {
  currentEditorPreview = null;
  $('editor-diff-result').replaceChildren();
  $('editor-commit-btn').hidden = true;
  $('editor-status-msg').textContent = '変更差分を計算中…';

  const inputs = $('editor-fields').querySelectorAll('input[data-param-id]');
  const values = {};
  for (const input of inputs) {
    const val = input.value.trim();
    if (val !== '' && val !== input.dataset.originalValue) {
      values[input.dataset.paramId] = val;
    }
  }

  try {
    const res = await api('preview-parameters', { id: state.selected, parameters: values, luts: editorLutChanges, expected_hashes: editHashes() });
    currentEditorPreview = res;
    $('editor-status-msg').textContent = `${res.patches.length} 個のファイルに変更があります。差分を確認し「バックアップして車両に反映」を押してください。`;
    for (const patch of res.patches) {
      const card = node('article', undefined, 'card');
      card.append(node('h3', patch.file), node('pre', patch.diff, 'diff'));
      $('editor-diff-result').append(card);
    }
    $('editor-commit-btn').hidden = false;
  } catch (err) {
    $('editor-status-msg').textContent = `エラー: ${err.message}`;
  }
}

async function commitEditorChanges() {
  if (!currentEditorPreview) return;
  $('editor-status-msg').textContent = '設定ファイルに保存しています…';
  try {
    const res = await api('commit-parameters', { id: state.selected, preview_id: currentEditorPreview.preview_id });
    currentEditorPreview = null;
    $('editor-commit-btn').hidden = true;
    $('editor-diff-result').replaceChildren();
    $('editor-status-msg').textContent = `${res.message} 車両データを再読込します。`;
    await selectCar(state.selected);
    await renderEditorTab();
    $('editor-status-msg').textContent = `${res.message} バックアップ: ${res.backup_path}`;
  } catch (err) {
    $('editor-status-msg').textContent = `保存エラー: ${err.message}`;
  }
}

async function saveDraft() {
  const result=await api('draft-save',{preview_id:state.draftId}); state.draftId=null; $('draft-save').hidden=true;
  $('draft-saved').textContent=`設定作業コピーを作成しました: ${result.path} (${result.files}ファイル)。元車両は変更していません。`;
}
