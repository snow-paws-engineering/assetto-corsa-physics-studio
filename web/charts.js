'use strict';
window.StudioCharts = {draw(container, series, xLabel, yLabel, title) {
  container.replaceChildren();
  const palette = ['#b7ed74', '#93c6f4', '#f1c377', '#e78e8e', '#be9afa', '#63d7cf'];
  const sets = series
    .map(s => ({ ...s, points: s.points.filter(p => Array.isArray(p) && Number.isFinite(p[0]) && Number.isFinite(p[1])) }))
    .filter(s => s.points.length);
  function el(tag, attrs, text) { const e = document.createElementNS('http://www.w3.org/2000/svg', tag); for (const [k,v] of Object.entries(attrs)) e.setAttribute(k,v); if (text !== undefined) e.textContent=text; return e; }
  if (!sets.length) { container.textContent='必要な設定値または有効な点列がありません。'; return; }
  let xmin=Infinity, xmax=-Infinity, ymin=Infinity, ymax=-Infinity;
  for (const s of sets) for (const [x,y] of s.points) { xmin=Math.min(xmin,x); xmax=Math.max(xmax,x); ymin=Math.min(ymin,y); ymax=Math.max(ymax,y); }
  if (xmin===xmax) { xmin-=Math.max(1,Math.abs(xmin)*.1); xmax+=Math.max(1,Math.abs(xmax)*.1); }
  if (ymin===ymax) { ymin-=Math.max(.1,Math.abs(ymin)*.1); ymax+=Math.max(.1,Math.abs(ymax)*.1); }
  if (!Number.isFinite(xmin)||!Number.isFinite(xmax)||!Number.isFinite(ymin)||!Number.isFinite(ymax)||!Number.isFinite(xmax-xmin)||!Number.isFinite(ymax-ymin)) { container.textContent='数値範囲を計算できる有効な点がありません。'; return; }
  const pad=(ymax-ymin)*.08; ymin-=pad; ymax+=pad;
  if (!Number.isFinite(ymax-ymin)) { container.textContent='数値範囲が大きすぎます。'; return; }
  const w=660,h=340,l=78,r=26,t=30,b=70;
  const px=x=>l+(x-xmin)/(xmax-xmin)*(w-l-r), py=y=>t+(1-(y-ymin)/(ymax-ymin))*(h-t-b);
  const fmt=x=>Math.abs(x)>=100000||Math.abs(x)<.001&&x!==0?x.toExponential(2):String(Number(x.toPrecision(4)));
  const svg=el('svg',{viewBox:`0 0 ${w} ${h}`,role:'img','aria-label':`${title} / ${xLabel} / ${yLabel}`});
  for(let i=0;i<=4;i++) {
    const y=t+(h-t-b)*i/4,x=l+(w-l-r)*i/4;
    svg.append(el('line',{x1:l,y1:y,x2:w-r,y2:y,stroke:'#303942','stroke-dasharray':'3 5'}));
    svg.append(el('text',{x:l-9,y:y+4,'text-anchor':'end',fill:'#96a6b2','font-size':12},fmt(ymax-(ymax-ymin)*i/4)));
    svg.append(el('text',{x,y:h-b+23,'text-anchor':'middle',fill:'#96a6b2','font-size':12},fmt(xmin+(xmax-xmin)*i/4)));
  }
  sets.forEach((set,index)=>{
    const color=palette[index%palette.length];
    svg.append(el('polyline',{points:set.points.map(([x,y])=>`${px(x)},${py(y)}`).join(' '),fill:'none',stroke:color,'stroke-width':2.2,'stroke-linejoin':'round'}));
    const stride=Math.max(1,Math.ceil(set.points.length/180));
    set.points.forEach(([x,y],j)=>{ if(j%stride)return; const c=el('circle',{cx:px(x),cy:py(y),r:set.points.length>100?1.7:3.3,fill:color}); c.append(el('title',{},`${set.label}: x=${x}, y=${y}`)); svg.append(c); });
    svg.append(el('text',{x:l+index*130,y:16,fill:color,'font-size':12},set.label));
  });
  svg.append(el('text',{x:(l+w-r)/2,y:h-15,fill:'#a4b3be','font-size':12,'text-anchor':'middle'},xLabel));
  svg.append(el('text',{transform:`translate(19 ${(t+h-b)/2}) rotate(-90)`,fill:'#a4b3be','font-size':12,'text-anchor':'middle'},yLabel));
  container.append(svg);
}};
