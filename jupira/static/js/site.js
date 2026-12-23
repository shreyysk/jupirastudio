/* Jupira Studio homepage. Content comes from the server (see #page-data). */
(function(){
"use strict";
const DATA = JSON.parse(document.getElementById('page-data').textContent || '{}');
const VIDEOS = DATA.videos || [];
const PLACEHOLDER_SECONDS = DATA.placeholderSeconds || 7;   // how long a placeholder "plays"
const DEFAULT_HINT = DATA.hint || '';
const SAVE = !!(navigator.connection && navigator.connection.saveData);   // the visitor asked to use less data
const REDUCE = window.matchMedia && matchMedia('(prefers-reduced-motion: reduce)').matches;
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* ---------- INTRO: logo first, then it flies to the top-left ---------- */
(function(){
  const intro=document.getElementById('intro'), il=document.getElementById('ilogo'), skip=document.getElementById('skip');
  const navLogo=document.querySelector('#nav .logo');
  // split letters
  const wm=il.querySelector('.wm'), small=wm.querySelector('small');
  wm.innerHTML='JUPIRA'.split('').map((c,i)=>`<span class="l" style="animation-delay:${.55+i*.09}s">${c}</span>`).join('');
  wm.appendChild(small);
  function place(){
    const r=navLogo.getBoundingClientRect();
    il.style.left=r.left+'px'; il.style.top=r.top+'px';
    const S=innerWidth<700?2.2:3.4;
    const w=r.width*S, h=r.height*S;
    il.dataset.s=S;
    il.style.transition='none';
    il.style.transform=`translate(${innerWidth/2-w/2-r.left}px,${innerHeight/2-h/2-r.top}px) scale(${S})`;
  }
  place(); addEventListener('resize',()=>{ if(!done) place(); });
  let done=false, t1, t2;
  function fly(){
    if(done)return; done=true; clearTimeout(t1);
    skip.remove();
    il.offsetWidth; // reflow
    il.style.transition='';
    intro.classList.add('fly');
    il.style.transform='translate(0,0) scale(1)';
    t2=setTimeout(finish,1000);
  }
  function finish(){
    document.body.classList.remove('intro');
    document.body.classList.add('ready');
    intro.remove();
    window.dispatchEvent(new Event('jupira-ready'));
  }
  t1=setTimeout(fly,2500);
  intro.addEventListener('click',()=>{ // skip: finish letters instantly
    il.querySelectorAll('*').forEach(e=>{e.style.animationDelay='0s';e.style.animationDuration='.01s'});
    fly();
  });
  skip.addEventListener('click',()=>intro.click());
  if(DATA.preview || REDUCE) intro.click();   // admin preview / reduced motion: skip the intro
})();

/* ---------- JUPITER: 3D sphere you can spin, lit by a moon you can move ---------- */
(function(){
  if(!document.getElementById('jup'))return;
  const cv=document.getElementById('jup'), box=document.getElementById('planet'), moon=document.getElementById('moon'),
        pbox=box.parentElement, orbit=pbox.querySelector('.orbit'), hint=document.getElementById('dragHint');
  const ctx=cv.getContext('2d');
  // ---- texture (equirectangular) ----
  const TW=512, TH=256, tex=new Float32Array(TW*TH*3);
  const bands=[[0,"#7d6c5a"],[.08,"#a68a6c"],[.16,"#d9c4a0"],[.22,"#b5785a"],[.27,"#e8dcc4"],[.33,"#c8a97e"],[.40,"#8c7660"],
    [.45,"#ece2cc"],[.50,"#d4b892"],[.56,"#a76a4e"],[.60,"#e4d4b4"],[.66,"#b89470"],[.72,"#ecdcc0"],[.78,"#9c8068"],[.86,"#cdb48e"],[.93,"#8a7a68"],[1,"#6e604f"]];
  const hx=h=>[parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)];
  const B=bands.map(b=>[b[0],hx(b[1])]);
  function bandCol(v){v=Math.max(0,Math.min(1,v));let i=0;while(i<B.length-2&&v>B[i+1][0])i++;
    const a=B[i],b=B[i+1],t=(v-a[0])/(b[0]-a[0]),s=t*t*(3-2*t);return [a[1][0]+(b[1][0]-a[1][0])*s,a[1][1]+(b[1][1]-a[1][1])*s,a[1][2]+(b[1][2]-a[1][2])*s];}
  for(let y=0;y<TH;y++)for(let x=0;x<TW;x++){
    const u=x/TW, v=y/TH;
    const w=v+.010*Math.sin(u*Math.PI*2*3+v*38)+.006*Math.sin(u*Math.PI*2*7-v*90)+.004*Math.sin(u*Math.PI*2*13+v*150);
    let c=bandCol(w);
    const dx=(u-.32)/.075, dy=(v-.61)/.04, d=dx*dx+dy*dy;            // great red spot
    if(d<1.6){const k=Math.max(0,1-d/1.6), k2=k*k, sp=d<1?[168,96,70]:[226,206,176];
      c=[c[0]+(sp[0]-c[0])*k2*1.1,c[1]+(sp[1]-c[1])*k2*1.1,c[2]+(sp[2]-c[2])*k2*1.1];}
    const n=1+.025*Math.sin(u*40+v*9)*Math.sin(v*31);
    const i=(y*TW+x)*3; tex[i]=c[0]*n; tex[i+1]=c[1]*n; tex[i+2]=c[2]*n;
  }
  // ---- tables, so each frame needs no slow maths ----
  const LAT=new Uint8Array(4200), LIT=new Float32Array(1100);
  for(let i=0;i<4200;i++)LAT[i]=Math.min(TH-1,(Math.asin(Math.min(1,(i+.5)/2048-1))/Math.PI+.5)*TH|0);
  for(let i=0;i<1100;i++)LIT[i]=Math.pow((i+.5)/1024,.8);
  // ---- per-pixel sphere normals ----
  let S,img,N,Q=1,box0=0;               // Q = sharpness, lowered by itself on slow phones
  function setup(q){
    if(q)Q=q; box0=box.clientWidth;
    const dpr=Math.min(1.6,devicePixelRatio||1);
    S=Math.round(box.clientWidth*dpr*Q); cv.width=cv.height=S;
    img=ctx.createImageData(S,S); const arr=[];
    for(let py=0;py<S;py++)for(let px=0;px<S;px++){
      const x=(px+.5)/S*2-1, y=(py+.5)/S*2-1, r2=x*x+y*y; if(r2>1)continue;
      const z=Math.sqrt(1-r2);
      arr.push(px,py,x,y,z,.6+.4*Math.pow(z,.5),Math.min(1,(1-Math.sqrt(r2))*S*.5));
    }
    N=new Float32Array(arr);
  }
  // ---- rotation as a 3x3 matrix (any axis) ----
  let M=[1,0,0, 0,Math.cos(.2),-Math.sin(.2), 0,Math.sin(.2),Math.cos(.2)];   // slight starting tilt
  const BASE=.004;                      // gentle auto-spin speed
  let W=[0,BASE,0];                     // angular velocity vector: its direction is the spin axis
  function rotM(w){const a=Math.hypot(w[0],w[1],w[2]); if(a<1e-9)return null;
    const x=w[0]/a,y=w[1]/a,z=w[2]/a,c=Math.cos(a),s=Math.sin(a),t=1-c;
    return [t*x*x+c,t*x*y-s*z,t*x*z+s*y, t*x*y+s*z,t*y*y+c,t*y*z-s*x, t*x*z-s*y,t*y*z+s*x,t*z*z+c];}
  function mul(A,Bm){const R=new Array(9);for(let i=0;i<3;i++)for(let j=0;j<3;j++)R[i*3+j]=A[i*3]*Bm[j]+A[i*3+1]*Bm[3+j]+A[i*3+2]*Bm[6+j];return R;}
  function ortho(m){ // keep the matrix clean
    let a=[m[0],m[3],m[6]], b=[m[1],m[4],m[7]];
    let l=Math.hypot(...a); a=a.map(v=>v/l);
    const d=a[0]*b[0]+a[1]*b[1]+a[2]*b[2]; b=[b[0]-d*a[0],b[1]-d*a[1],b[2]-d*a[2]]; l=Math.hypot(...b); b=b.map(v=>v/l);
    const c=[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
    return [a[0],b[0],c[0],a[1],b[1],c[1],a[2],b[2],c[2]];}
  function spin(w){const R=rotM(w); if(R)M=ortho(mul(R,M));}
  // ---- moon (the light) ----
  let glowKey='', phi=-.75, omega=(2*Math.PI)/(18*60), mDrag=false, mLast=0, mT=0;   // angle, angular speed per frame
  const MBASE=(2*Math.PI)/(18*60);
  function orbitR(){return orbit.clientWidth/2}
  function placeMoon(){const r=orbitR();moon.style.transform=`translate(${Math.cos(phi)*r}px,${Math.sin(phi)*r}px)`;}
  function light(){const L=[Math.cos(phi),Math.sin(phi),.45],l=Math.hypot(...L);return [L[0]/l,L[1]/l,L[2]/l];}
  // ---- draw ----
  function draw(){
    const d=img.data; d.fill(0);
    const m=M, L=light();
    for(let k=0;k<N.length;k+=7){
      const px=N[k],py=N[k+1],x=N[k+2],y=N[k+3],z=N[k+4];
      // body coords = M^T * n
      const bx=m[0]*x+m[3]*y+m[6]*z, by=m[1]*x+m[4]*y+m[7]*z, bz=m[2]*x+m[5]*y+m[8]*z;
      // fast atan2 (error under 0.0002, far below one texture pixel)
      const ax=bx<0?-bx:bx, az=bz<0?-bz:bz, q=ax<az?ax/az:az/(ax||1), q2=q*q;
      let an=((-.0464964749*q2+.15931422)*q2-.327622764)*q2*q+q;
      if(ax>=az)an=1.57079637-an; if(bz<0)an=3.14159274-an; if(bx<0)an=-an;
      const tx=((an/6.2831853+.5)*TW|0)%TW, ti=(LAT[(by+1)*2048|0]*TW+tx)*3;
      let lit=x*L[0]+y*L[1]+z*L[2]; lit=lit>0?LIT[lit*1024|0]:0;
      // soft terminator + faint ambient on the dark side
      const s=(.05+1.02*lit)*N[k+5];
      const o=(py*S+px)*4;
      d[o]=tex[ti]*s; d[o+1]=tex[ti+1]*s; d[o+2]=tex[ti+2]*s; d[o+3]=255*N[k+6];
    }
    ctx.putImageData(img,0,0);
    const hx2=S/2+L[0]*S*.2, hy2=S/2+L[1]*S*.2;          // highlight follows the moon
    const g=ctx.createRadialGradient(hx2,hy2,0,hx2,hy2,S*.45);
    g.addColorStop(0,'rgba(255,248,235,.15)');g.addColorStop(1,'rgba(255,248,235,0)');
    ctx.fillStyle=g;ctx.beginPath();ctx.arc(S/2,S/2,S/2,0,7);ctx.fill();
    const key=(L[0]*40|0)+','+(L[1]*40|0); if(key!==glowKey){glowKey=key;   // repainting a big glow is slow, so only when it moved
    box.style.boxShadow=`${L[0]*-30}px ${L[1]*-30}px 140px rgba(200,169,126,.10), ${L[0]*40}px ${L[1]*40}px 120px rgba(255,236,200,.10)`;}
  }
  // ---- loop ----
  let pDrag=false, visible=false, raf=0, prev=0, slow=0, seen=0;
  function loop(now){
    raf=visible?requestAnimationFrame(loop):0;   // nothing runs while the planet is off screen
    // steps of 1/60 s, so it spins at the same speed on 60, 90 and 120 Hz screens
    const f=prev?Math.min(3,(now-prev)/16.667):1; prev=now;
    if(REDUCE&&!pDrag&&!mDrag&&Math.hypot(...W)<=BASE*1.5&&Math.abs(omega)<=MBASE*1.5){placeMoon();if(!still){draw();still=true}return}
    still=false;
    if(!pDrag){
      spin(W.map(v=>v*f));
      // slow down to the gentle speed, but KEEP the axis where the user left it
      const sp=Math.hypot(...W), target=BASE, ns=sp+(target-sp)*(1-Math.pow(.98,f));
      if(sp>1e-6){W=W.map(v=>v/sp*ns)}else{W=[0,BASE,0]}
    }
    if(!mDrag){
      phi+=omega*f;
      const sg=Math.sign(omega)||1; omega+=(sg*MBASE-omega)*(1-Math.pow(.98,f));   // keep direction, ease to normal speed
    }
    placeMoon();
    const t=performance.now(); draw();
    slow=slow*.9+(performance.now()-t)*.1;
    if(++seen>40&&slow>8&&Q>.5){slow=seen=0;setup(Math.max(.5,Q-.15))}
  }
  let still=false;
  new IntersectionObserver(e=>{visible=e[e.length-1].isIntersecting;
    if(visible){ if(!N)setup(); still=false; if(!raf){prev=0;raf=requestAnimationFrame(loop)} }},{rootMargin:'150px'}).observe(pbox);
  // ---- drag Jupiter (any direction = any axis) ----
  let lx=0,ly=0,lt=0,used=false;
  const hideHint=()=>{if(!used){used=true;hint.style.opacity=.35}};
  box.addEventListener('pointerdown',e=>{pDrag=true;box.classList.add('drag');box.setPointerCapture(e.pointerId);lx=e.clientX;ly=e.clientY;lt=performance.now();W=[0,0,0];hideHint()});
  box.addEventListener('pointermove',e=>{
    if(!pDrag)return;
    const now=performance.now(), f=Math.max(8,now-lt)/16.7, k=3.2/box.clientWidth;
    const dx=e.clientX-lx, dy=e.clientY-ly;
    const w=[-dy*k,dx*k,0]; spin(w);
    W=[w[0]/f,w[1]/f,0];
    lx=e.clientX; ly=e.clientY; lt=now;
  });
  const endP=()=>{if(!pDrag)return;pDrag=false;box.classList.remove('drag');
    const sp=Math.hypot(...W);
    if(sp<1e-5){W=[0,BASE,0];}            // just a click: back to normal spin
    else if(sp>.25){W=W.map(v=>v/sp*.25)}};
  box.addEventListener('pointerup',endP); box.addEventListener('pointercancel',endP);
  // ---- drag the moon around its orbit ----
  function angleAt(e){const r=pbox.getBoundingClientRect();return Math.atan2(e.clientY-(r.top+r.height/2),e.clientX-(r.left+r.width/2));}
  moon.addEventListener('pointerdown',e=>{e.stopPropagation();mDrag=true;moon.classList.add('drag');moon.setPointerCapture(e.pointerId);mLast=angleAt(e);mT=performance.now();omega=0;hideHint()});
  moon.addEventListener('pointermove',e=>{
    if(!mDrag)return;
    const a=angleAt(e), now=performance.now(); let da=a-mLast;
    if(da>Math.PI)da-=2*Math.PI; if(da<-Math.PI)da+=2*Math.PI;
    phi+=da; omega=da/(Math.max(8,now-mT)/16.7); mLast=a; mT=now;
  });
  const endM=()=>{if(!mDrag)return;mDrag=false;moon.classList.remove('drag');
    if(Math.abs(omega)<1e-4)omega=MBASE; omega=Math.max(-.15,Math.min(.15,omega));};
  moon.addEventListener('pointerup',endM); moon.addEventListener('pointercancel',endM);
  placeMoon();
  addEventListener('resize',()=>{ still=false; placeMoon(); if(N&&box.clientWidth!==box0)setup(); });
})();

/* ---------- stars ---------- */
(function(){
  const s=document.getElementById('stars');
  for(let i=0;i<70;i++){const d=document.createElement('i');d.className='star';
    d.style.left=Math.random()*100+'%';d.style.top=Math.random()*100+'%';
    d.style.animationDelay=(Math.random()*4)+'s';d.style.animationDuration=(3+Math.random()*4)+'s';
    if(Math.random()<.2){d.style.width=d.style.height='3px'}s.appendChild(d)}
})();

/* ---------- grid: tiles are rendered by the server; copy each row once so it can loop ---------- */
const grid=document.getElementById('grid');
if(grid){
const rowsEl=[document.getElementById('r0'),document.getElementById('r1')];

/* ---------- marquee engine ---------- */
const rows=rowsEl.map((el,r)=>({el,r,x:r?-400:0,dir:r?1:-1,speed:REDUCE?0:38,half:0,v:0,n:1,set:[...el.children]}));   // v = extra speed from a throw
/* Copy each row until it covers the screen (big screens or few works need more than two). */
function measure(){
  const gap=parseFloat(getComputedStyle(rowsEl[0]).columnGap)||0;
  rows.forEach(R=>{
    if(!R.set.length)return;
    R.half=R.set.length*(R.set[0].offsetWidth+gap);          // exact length of one set, so the loop has no jump
    const need=Math.min(12,Math.max(2,Math.ceil(grid.clientWidth/R.half)+1));
    for(;R.n<need;R.n++) R.set.forEach(t=>{ const c=t.cloneNode(true); c.classList.remove('playing'); c.setAttribute('aria-hidden','true');
      c.querySelectorAll('button').forEach(b=>b.tabIndex=-1);
      R.el.appendChild(c); const v=c.querySelector('video.loop'); if(v&&vio)vio.observe(v); });
  });
}
let vio=null, onScreen=true, ticking=false;
let mode='run', drag={on:false,moved:false}, last=performance.now(), seek=null, playing=null;

function tick(t){
  const dt=Math.min(.05,(t-last)/1000); last=t;
  rows.forEach(R=>{
    if(seek && seek.R===R){
      const k=Math.min(1,(t-seek.t0)/seek.d), e=k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2;
      R.x=seek.from+(seek.to-seek.from)*e;
      if(k>=1){const s=seek;seek=null;startPlay(s.id);}
    }else if(mode==='run' && !drag.on){
      R.x+=(R.dir*R.speed+R.v)*dt;          // normal auto-move + leftover throw speed
      R.v*=Math.exp(-dt*1.6);               // throw slows down smoothly
      if(Math.abs(R.v)<1)R.v=0;
    }
    if(mode==='run' && R.half>0){ while(R.x<=-R.half)R.x+=R.half; while(R.x>0)R.x-=R.half; }
    R.el.style.transform=`translate3d(${R.x}px,0,0)`;
  });
  if(onScreen||seek) requestAnimationFrame(tick); else ticking=false;   // rest while off screen
}
function wake(){ if(!ticking){ ticking=true; requestAnimationFrame(t=>{last=t;tick(t)}); } }

function goTo(id){
  stopPlay(true);
  const r=id%2, R=rows[r];
  const tile=R.el.querySelector(`.tile[data-id="${id}"]`);
  if(!tile)return;
  const W=grid.clientWidth, center=W/2;
  const target=center-(tile.offsetLeft+tile.offsetWidth/2);
  let best=null;
  for(let k=-R.n-1;k<=R.n+1;k++){const c=target+k*R.half;
    if(c<=0 && c>=W-R.n*R.half){ if(best===null||Math.abs(c-R.x)<Math.abs(best-R.x)) best=c; }}
  if(best===null)best=target;
  mode='seek';
  const dist=Math.abs(best-R.x);
  seek={R,from:R.x,to:best,t0:performance.now(),d:REDUCE?1:Math.min(1600,Math.max(700,dist*.9)),id};
  wake();
  setHint(`Finding “${VIDEOS[id].title}”…`,true);
  setActiveIcon(VIDEOS[id].cat);
  const top=grid.getBoundingClientRect().top;
  if(top<0||top>innerHeight*.5) grid.scrollIntoView({behavior:REDUCE?'auto':'smooth',block:'center',inline:'nearest'});
}

let timer=null;
function startPlay(id){
  const W=grid.getBoundingClientRect(), cx=W.left+W.width/2;
  let tile=null,bd=1e9;
  grid.querySelectorAll(`.tile[data-id="${id}"]`).forEach(t=>{const b=t.getBoundingClientRect();const d=Math.abs(b.left+b.width/2-cx);if(d<bd){bd=d;tile=t}});
  mode='play'; playing=tile; grid.classList.add('focus'); tile.classList.add('playing');
  const v=VIDEOS[id], bar=tile.querySelector('.bar i');
  setHint(`Now playing: ${v.title} · ${v.client}`,true);
  if(window.jtrack) jtrack('play', v.title);
  if(caseLink){ if(v.page){caseLink.href=v.page;caseLink.textContent=DATA.caseLabel||'See the full story →';caseLink.hidden=false}else{caseLink.hidden=true} }
  if(v.src){
    const vid=document.createElement('video'); vid.src=v.src; vid.playsInline=true; vid.className='full';
    tile.prepend(vid); vid.play().catch(()=>{});
    vid.ontimeupdate=()=>bar.style.width=(vid.currentTime/vid.duration*100||0)+'%';
    vid.onended=()=>stopPlay();
  }else{
    const t0=performance.now(), D=PLACEHOLDER_SECONDS*1000;
    (function step(){ if(playing!==tile)return; const k=(performance.now()-t0)/D; bar.style.width=Math.min(100,k*100)+'%';
      if(k>=1){stopPlay();return} timer=requestAnimationFrame(step) })();
  }
}
function stopPlay(silent){
  if(timer)cancelAnimationFrame(timer);
  if(playing){ const f=playing.querySelector('video.full'); if(f)f.remove();
    playing.querySelector('.bar i').style.width='0'; playing.classList.remove('playing'); playing=null; }
  grid.classList.remove('focus'); seek=null; mode='run';
  if(caseLink && !silent) caseLink.hidden=true;
  if(!silent){ setHint(DEFAULT_HINT,false); setActiveIcon(null); }
}
/* ---------- drag the grid (rows move opposite) ---------- */
const TILT=-8.5*Math.PI/180, TILT_C=Math.cos(TILT), TILT_S=Math.sin(TILT);
grid.addEventListener('pointerdown',e=>{
  if(e.button>0||e.target.closest('.x'))return;
  const rv=e.target.closest('.rowv'); if(!rv)return;
  const idx=[...grid.querySelectorAll('.rowv')].indexOf(rv);
  drag={on:false,moved:false,id:e.pointerId,row:idx,sx:e.clientX,sy:e.clientY,lx:e.clientX,ly:e.clientY,lt:performance.now(),vel:0};
});
grid.addEventListener('pointermove',e=>{
  if(drag.id!==e.pointerId)return;
  if(!drag.on){
    const dx=e.clientX-drag.sx, dy=e.clientY-drag.sy;
    if(Math.abs(dx)<7)return;
    if(Math.abs(dy)>Math.abs(dx)){drag.id=null;return}       // vertical swipe = page scroll
    drag.on=true; drag.moved=true; drag.lx=e.clientX; drag.ly=e.clientY;
    try{grid.setPointerCapture(e.pointerId)}catch(_){}
    grid.classList.add('grabbing');
    if(mode!=='run'){stopPlay(true);setHint(DEFAULT_HINT,false);setActiveIcon(null);}
    rows.forEach(R=>R.v=0);
  }
  const now=performance.now(), dt=Math.max(1,now-drag.lt)/1000;
  const dx=(e.clientX-drag.lx)*TILT_C+(e.clientY-drag.ly)*TILT_S;   // movement along the slanted rows
  const G=rows[drag.row], O=rows[1-drag.row];
  G.x+=dx; O.x-=dx;                                             // the other row goes the opposite way
  drag.vel=drag.vel*.6+(dx/dt)*.4;
  drag.lx=e.clientX; drag.ly=e.clientY; drag.lt=now;
});
function endDrag(e){
  if(drag.id!==e.pointerId)return;
  if(drag.on){
    if(performance.now()-drag.lt>90)drag.vel=0;               // held still before letting go
    const v=Math.max(-3000,Math.min(3000,drag.vel));
    rows[drag.row].v=v; rows[1-drag.row].v=-v;                  // keep the throw, opposite on the other row
    grid.classList.remove('grabbing');
  }
  drag.on=false; drag.id=null;
}
grid.addEventListener('pointerup',endDrag);
grid.addEventListener('pointercancel',endDrag);
grid.addEventListener('dragstart',e=>e.preventDefault());

grid.addEventListener('click',e=>{
  if(drag.moved){drag.moved=false;e.stopPropagation();return}  // it was a drag, not a tap
  if(e.target.closest('.x')){e.stopPropagation();stopPlay();return}
  const t=e.target.closest('.tile'); if(!t)return;
  if(t.classList.contains('playing'))return;
  goTo(+t.dataset.id);
});

/* dock */
const catIdx={};
document.querySelectorAll('#dock .ic').forEach(b=>b.addEventListener('click',()=>{
  const cat=b.dataset.cat, list=VIDEOS.map((v,i)=>v.cat===cat?i:-1).filter(i=>i>=0);
  if(!list.length)return;
  catIdx[cat]=catIdx[cat]===undefined?0:(catIdx[cat]+1)%list.length;
  goTo(list[catIdx[cat]]);
}));
function setActiveIcon(cat){document.querySelectorAll('#dock .ic').forEach(b=>b.classList.toggle('on',b.dataset.cat===cat))}
const hint=document.getElementById('hint'), caseLink=document.getElementById('caseLink');
if(caseLink) caseLink.addEventListener('click',()=>{ if(window.jtrack&&playing) jtrack('case', VIDEOS[playing.dataset.id].title); });
function setHint(t,live){hint.textContent=t;hint.classList.toggle('live',!!live)}

window.addEventListener('load',()=>{measure();wake()});
new IntersectionObserver(es=>{onScreen=es[es.length-1].isIntersecting;if(onScreen)wake()},{rootMargin:'100px'}).observe(grid);
/* preview loops load only when their tile is near the screen, and pause when it leaves */
vio=new IntersectionObserver(es=>es.forEach(e=>{const v=e.target;
  if(e.isIntersecting){ if(v.dataset.poster){v.poster=v.dataset.poster;delete v.dataset.poster}
    if(REDUCE||SAVE&&v.poster)return;                       // the picture is enough
    if(!v.src&&v.dataset.src)v.src=v.dataset.src; v.play().catch(()=>{}); } else if(v.src){ v.pause(); } }),{rootMargin:'300px'});
grid.querySelectorAll('video.loop').forEach(v=>vio.observe(v));
let lastW=innerWidth;
window.addEventListener('resize',()=>{ if(innerWidth===lastW)return; lastW=innerWidth; stopPlay();measure() });   // phones resize when the address bar hides: ignore that
measure();
}

/* ---------- nav ---------- */
const nav=document.getElementById('nav');
/* moving backgrounds rest while their section is off screen */
const away=new IntersectionObserver(es=>es.forEach(e=>e.target.classList.toggle('away',!e.isIntersecting)),{rootMargin:'100px'});
document.querySelectorAll('#top,#work,.marquee').forEach(el=>away.observe(el));
addEventListener('scroll',()=>nav.classList.toggle('scrolled',scrollY>30),{passive:true});

/* ---------- reveal on scroll ---------- */
const io=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){e.target.classList.add('in');io.unobserve(e.target)}}),{threshold:.15});
document.querySelectorAll('.rv-up').forEach(el=>io.observe(el));

/* ---------- timeline (steps are rendered by the server) ---------- */
(function(){ if(!document.getElementById('timeline'))return;
const tl=document.getElementById('timeline'), stepEls=[...tl.querySelectorAll('.step')];
let hoverStep=-1;
function paint(){
  const p = hoverStep>=0 && stepEls.length>1 ? hoverStep/(stepEls.length-1) : (hoverStep>=0?1:0);
  tl.style.setProperty('--p',p);
  stepEls.forEach((el,i)=>{el.classList.toggle('lit',hoverStep>=0 && i<=hoverStep); el.classList.toggle('on',i===hoverStep);});
}
stepEls.forEach((el,i)=>{
  // only a real mouse hovers: on a touch screen the tap would open the step and close it again
  el.addEventListener('pointerenter',e=>{if(e.pointerType==='mouse'){hoverStep=i;paint()}});
  el.addEventListener('pointerleave',e=>{if(e.pointerType==='mouse'){hoverStep=-1;paint()}});
  el.addEventListener('click',()=>{hoverStep=(hoverStep===i?-1:i);paint()});   // phones: tap
});
paint();
})();

/* ---------- form ---------- */
if(document.getElementById('form')){
document.querySelectorAll('.chips').forEach(g=>g.addEventListener('click',e=>{
  const c=e.target.closest('.chip'); if(!c)return;
  g.querySelectorAll('.chip').forEach(x=>x.classList.remove('on')); c.classList.add('on');}));
const BUD=Object.assign({inr:[],usd:[]},DATA.budgets||{});
const budget=document.getElementById('budget');
function setBudget(c){budget.innerHTML=BUD[c].map(b=>`<button type="button" class="chip">${esc(b)}</button>`).join('')}
setBudget('inr');
document.getElementById('cur').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;
  document.querySelectorAll('#cur button').forEach(x=>x.classList.toggle('on',x===b));setBudget(b.dataset.c)});
document.getElementById('addref').onclick=()=>{const d=document.createElement('div');d.className='refrow';
  d.innerHTML='<input type="url" inputmode="url" placeholder="https://…" maxlength="500" aria-label="Reference video link">';document.getElementById('refs').appendChild(d);d.querySelector('input').focus()};
const drop=document.getElementById('drop'), file=document.getElementById('file');
const MAXF=DATA.maxFiles||5, MAXMB=DATA.maxFileMb||25;
let picked=[];
const showFiles=()=>{drop.textContent=picked.length?`📎 ${picked.length} file(s) added`:'⇪ Drop files here or browse';};
const addFiles=list=>{
  const ok=[...list].filter(f=>f.size<=MAXMB*1024*1024);
  picked=ok.slice(0,MAXF); showFiles();
  err.textContent = ok.length<list.length ? `Each file can be up to ${MAXMB} MB.` : (list.length>MAXF ? `Up to ${MAXF} files.` : '');
};
drop.onclick=()=>file.click();
file.onchange=()=>addFiles(file.files);
drop.ondragover=e=>{e.preventDefault();drop.style.borderColor='var(--sand)'};
drop.ondragleave=()=>drop.style.borderColor='';
drop.ondrop=e=>{e.preventDefault();drop.style.borderColor='';addFiles(e.dataTransfer.files)};


const form=document.getElementById('form'), err=document.getElementById('err'), sendBtn=document.getElementById('sendBtn');
const $=id=>document.getElementById(id);
const csrf=(document.querySelector('meta[name=csrf-token]')||{}).content||'';
form.addEventListener('submit',async e=>{
  e.preventDefault();
  const name=$('fname').value.trim(), em=$('femail').value.trim(), wa=$('fwa').value.trim(), plan=$('fplan').value.trim();
  const type=document.querySelector('[data-group=type] .on'), bud=document.querySelector('#budget .on');
  const miss=[]; if(!name)miss.push('name'); if(!em&&!wa)miss.push('email or WhatsApp'); if(!type)miss.push('video type');
  if(!plan)miss.push('your plan'); if(!bud)miss.push('budget');
  if(miss.length){err.textContent='Please add: '+miss.join(', ');return}
  err.textContent='';
  const via=document.querySelector('[data-group=contact] .on').textContent;
  const cur=document.querySelector('#cur button.on').dataset.c.toUpperCase();
  const payload={name,email:em,whatsapp:wa,contact_via:via,video_type:type.textContent,length:$('flen').value,
    deadline:$('fdate').value,plan,references:[...document.querySelectorAll('#refs input')].map(i=>i.value.trim()).filter(Boolean),
    currency:cur,budget:bud.textContent,company_site:$('fsite').value,
    ...(window.jsource?jsource():{})};
  if(DATA.preview){ err.textContent='Preview: requests are not sent from here.'; return; }
  sendBtn.disabled=true;
  try{
    const body=new FormData(); body.append('payload',JSON.stringify(payload)); picked.forEach(f=>body.append('files',f,f.name));
    if(picked.length) sendBtn.textContent='Sending files…';
    // On the static copy (Netlify) the form posts to the Flask server: no cookies, no CSRF header (CORS-simple request).
    const r=await fetch(form.getAttribute('action'),csrf?{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrf},body}
      :{method:'POST',credentials:'omit',mode:'cors',body});
    let j={}; try{j=await r.json()}catch(_){}
    if(!r.ok||!j.ok){
      err.textContent = r.status===429 ? 'Too many requests. Please try again in a while.' :
        (j.error || 'Something went wrong. Please try again, or write to us directly.');
      return;
    }
  }catch(_){ err.textContent='Could not send. Please check your connection and try again.'; return; }
  finally{ sendBtn.disabled=false; sendBtn.textContent='Send request →'; }
  $('thxText').innerHTML=`Thanks, ${esc(name.split(' ')[0])}. We're going through your plan now.<br>We'll message you on <b style="color:var(--text)">${esc(via)}</b> soon.`;
  $('formBody').style.display='none';
  $('thanks').style.display='block';
  form.scrollIntoView({behavior:REDUCE?'auto':'smooth',block:'center',inline:'nearest'});
});
}
})();
