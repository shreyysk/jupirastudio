/* Jupira Studio homepage. Content comes from the server (see #page-data). */
(function(){
"use strict";
const DATA = JSON.parse(document.getElementById('page-data').textContent || '{}');
const VIDEOS = DATA.videos || [];
const PLACEHOLDER_SECONDS = DATA.placeholderSeconds || 7;   // how long a placeholder "plays"
const DEFAULT_HINT = DATA.hint || '';
const TOUCH = window.matchMedia && matchMedia('(pointer: coarse)').matches;   // phones and tablets: draw less often and less sharp, so scrolling stays smooth
const SAVE = !!(navigator.connection && navigator.connection.saveData);   // the visitor asked to use less data
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

/* ---------- JUPITER: 3D sphere you can spin, lit by a moon you can move ---------- */
(function(){
  if(!document.getElementById('jup'))return;
  const cv=document.getElementById('jup'), box=document.getElementById('planet'), 
        pbox=box.parentElement, moons=[...pbox.querySelectorAll('.moon')], orbit=pbox.querySelector('.orbit'), hint=document.getElementById('dragHint');
  const ctx=cv.getContext('2d');
  // ---- texture (equirectangular): the clouds, and the studio's name as city lights that glow on the dark side ----
  const TW=TOUCH&&box.clientWidth<300?1024:2048, TH=TW/2, U=TW/2048;     // U: the sizes below are for a 2048 px wide map
  let tex=null, lights=null, painting=null;     // painted once, a little at a time so the page never stops
  let since=0; const breathe=()=>performance.now()-since<10?null:new Promise(r=>setTimeout(()=>{since=performance.now();r()}));
  const bands=[[0,"#6b5747"],[.08,"#9a7c5e"],[.15,"#d6bd95"],[.21,"#b06f4e"],[.25,"#8f5138"],[.29,"#ecdfc6"],[.35,"#d2b286"],[.40,"#96684a"],
    [.43,"#a9603f"],[.47,"#9c5437"],[.52,"#8f4a30"],[.565,"#b3714d"],[.61,"#c98a5e"],[.655,"#ead9b9"],[.71,"#b98a63"],[.75,"#ecdcc0"],[.80,"#96694e"],[.87,"#cdb08a"],[.93,"#836a56"],[1,"#5d4c3f"]];
  const hx=h=>[parseInt(h.slice(1,3),16),parseInt(h.slice(3,5),16),parseInt(h.slice(5,7),16)];
  const random=s=>()=>(s=(s*16807)%2147483647)/2147483647;               // the same planet on every visit
  function layer(){const c=document.createElement('canvas');c.width=TW;c.height=TH;const g=c.getContext('2d',{willReadFrequently:true});g.scale(U,U);return g;}
  function word(g,color){               // the name as in the logo, written on both sides of the planet
    const y=546, px=186, q=px*.235; g.fillStyle=color;
    for(const x of [1024,0,2048]){
      g.textAlign='center'; g.font=`700 ${px}px Inter, sans-serif`; g.fillText('jupira',x,y);
      const right=x+g.measureText('jupira').width/2;
      g.textAlign='left'; g.font=`600 ${q}px Inter, sans-serif`;
      let sx=right-[...'STUDIO'].reduce((t,c)=>t+g.measureText(c).width+q*.42,-q*.42);
      for(const c of 'STUDIO'){g.fillText(c,sx,y+px*.40);sx+=g.measureText(c).width+q*.42;}
    }
  }
  async function clouds(){                  // painted at half size, the clouds are soft anyway
    const W=TW/2, H=TH/2, im=new ImageData(W,H), p=im.data, ramp=new Uint8Array(4096*3), B=bands.map(b=>[b[0],hx(b[1])]);
    for(let k=0,i=0;k<4096;k++){const v=k/4095; while(i<B.length-2&&v>B[i+1][0])i++;
      const a=B[i],b=B[i+1],t=(v-a[0])/(b[0]-a[0]),e=t*t*(3-2*t); for(let j=0;j<3;j++)ramp[k*3+j]=a[1][j]+(b[1][j]-a[1][j])*e;}
    const rnd=random(7), HASH=new Float32Array(65536).map(()=>rnd()*2-1);
    const noise=(x,y,per)=>{            // smooth noise that meets itself after one turn
      const xi=Math.floor(x),yi=Math.floor(y),fx=x-xi,fy=y-yi,a=fx*fx*(3-2*fx),b=fy*fy*(3-2*fy);
      const h=(i,j)=>HASH[(((i%per)+per)%per*131+(j+512)*977)&65535], p=h(xi,yi),q=h(xi+1,yi),r=h(xi,yi+1),s=h(xi+1,yi+1);
      return p+(q-p)*a+(r-p)*b+(p-q-r+s)*a*b;};
    for(let y=0;y<H;y++){await breathe(); const v=y/H, calm=Math.sin(v*Math.PI);
      for(let x=0;x<W;x++){
        const u=x/W, n1=noise(u*10,v*26,10), n2=noise(u*32+n1*1.4,v*62,32), n3=noise(u*72+n2*2,v*170+n1*3,72);
        const du=(u-.30)/.045, dv=(v-.665)/.036, d=Math.sqrt(du*du+dv*dv);     // great red spot
        let w=v+calm*(.0095*n1+.0065*n2+.0026*n3);
        if(d>=1&&d<2.4)w-=Math.sign(dv)*.020*Math.pow((2.4-d)/1.4,2)*Math.min(1,Math.abs(dv)*2);   // the bands bend around it
        const k=Math.max(0,Math.min(4095,w*4095|0))*3, m=1+.05*n3+.035*n2, c=[ramp[k]*m,ramp[k+1]*m,ramp[k+2]*m];
        if(d<1.12){
          const ring=.5+.5*Math.sin(d*17+Math.atan2(dv,du)*2+n2*1.6), f=Math.min(1,(1.12-d)/.14)*.94, rim=Math.max(0,1-Math.abs(d-1)/.11)*.75;
          [158+22*ring,70+20*ring,44+16*ring].forEach((q,j)=>{c[j]+=(q*(1+.05*n3)-c[j])*f; c[j]+=([244,226,196][j]-c[j])*rim;});
        }
        const i=(y*W+x)*4; p[i]=c[0];p[i+1]=c[1];p[i+2]=c[2];p[i+3]=255;
      }}
    const c=document.createElement('canvas');c.width=W;c.height=H;c.getContext('2d').putImageData(im,0,0);return c;
  }
  async function paint(){
    since=performance.now();
    // the name needs the logo's font, but a slow font must not keep the planet away
    if(document.fonts)await Promise.race([Promise.all(['700 100px Inter','600 40px Inter'].map(f=>document.fonts.load(f))).catch(()=>{}),new Promise(r=>setTimeout(r,2500))]);
    const sky=await clouds(), g=layer(); g.imageSmoothingQuality='high'; g.drawImage(sky,0,0,2048,1024);
    g.globalAlpha=.34; word(g,'#5b2f1d');                                  // by day the name is only a faint trace
    await breathe(); const m=layer(); word(m,'#fff'); const inside=m.getImageData(0,0,TW,TH).data;
    await breathe(); const l=layer(), rnd=random(11), dot=(x,y,a,r)=>{l.globalAlpha=a;l.beginPath();l.arc(x,y,r,0,7);l.fill();};
    const tiny=document.createElement('canvas'); tiny.width=128; tiny.height=64;    // drawn tiny and stretched: a soft glow around the letters
    const tg=tiny.getContext('2d'); tg.scale(1/16,1/16); word(tg,'#fff');
    l.imageSmoothingQuality='high'; l.globalAlpha=.32; l.drawImage(tiny,0,0,2048,1024); l.globalAlpha=.36; word(l,'#fff');
    for(let y=380;y<640;y+=6.2){l.getImageData(0,0,1,1); await breathe(); for(let x=0;x<2048;x+=6.2){   // one small light at a time
      const a=x+rnd()*4-2, b=y+rnd()*4-2; if(inside[((b*U|0)*TW+((a+2048)%2048*U|0))*4+3]>120)dot(a,b,.55+rnd()*.45,1.5+rnd()*1.6);}}
    for(let i=0;i<620;i++)dot(rnd()*2048,512+(rnd()+rnd()+rnd()-1.5)*420,.12+rnd()*.4,.8+rnd()*1.3);   // small towns
    await breathe(); const lamp=l.getImageData(0,0,TW,TH).data; const only=new Uint8Array(TW*TH); for(let i=0;i<only.length;i++)only[i]=lamp[i*4+3]; lights=only; await breathe(); tex=g.getImageData(0,0,TW,TH).data;
  }
  // ---- tables, so each frame needs no slow maths ----
  const LAT=new Float32Array(4200), LIT=new Float32Array(1100), RIM=new Float32Array(256);
  for(let i=0;i<4200;i++)LAT[i]=Math.min(TH-.01,(Math.asin(Math.min(1,(i+.5)/2048-1))/Math.PI+.5)*TH);
  for(let i=0;i<1100;i++)LIT[i]=Math.pow((i+.5)/1024,.8);
  for(let i=0;i<256;i++)RIM[i]=70*Math.pow(1-i/255,3.2);   // thin air glowing at the edge
  // ---- per-pixel sphere normals ----
  let S,img,N,Q=1,box0=0;               // Q = sharpness, lowered by itself on slow phones
  function setup(q){
    if(q)Q=q; box0=box.clientWidth;
    const dpr=Math.min(TOUCH?1.2:1.6,devicePixelRatio||1);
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
  let M=mul(rotM([.2,0,0]),rotM([0,-.7,0]));   // slight starting tilt, with the name on the dark side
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
  // ---- the two founders' moons, always opposite each other; the one touched last is the light ----
  let lead=0, lightOff=0;
  let phi=-.75, omega=(2*Math.PI)/(18*60), mDrag=false, mLast=0, mT=0;   // angle, angular speed per frame
  const MBASE=(2*Math.PI)/(18*60);
  function orbitR(){return orbit.clientWidth/2}
  function placeMoon(){const r=orbitR();moons.forEach((el,i)=>{const x=Math.cos(phi+i*Math.PI), y=Math.sin(phi+i*Math.PI);
    el.style.transform=`translate(${x*r}px,${y*r}px)`; el.style.setProperty('--in',x*-16+'px'); el.classList.toggle('low',y>0);});}
  function lightFrom(i){lead=i;moons.forEach((el,k)=>el.classList.toggle('lit',k===i));}
  function light(){const a=phi+lightOff, L=[Math.cos(a),Math.sin(a),.45],l=Math.hypot(...L);return [L[0]/l,L[1]/l,L[2]/l];}
  // ---- draw ----
  function draw(){
    const d=img.data; d.fill(0);
    const m=M, L=light(), sky=tex, city=lights, n=N, len=n.length;
    for(let k=0;k<len;k+=7){
      const px=n[k],py=n[k+1],x=n[k+2],y=n[k+3],z=n[k+4];
      // body coords = M^T * n
      const bx=m[0]*x+m[3]*y+m[6]*z, by=m[1]*x+m[4]*y+m[7]*z, bz=m[2]*x+m[5]*y+m[8]*z;
      // fast atan2 (error under 0.0002, far below one texture pixel)
      const ax=bx<0?-bx:bx, az=bz<0?-bz:bz, q=ax<az?ax/az:az/(ax||1), q2=q*q;
      let an=((-.0464964749*q2+.15931422)*q2-.327622764)*q2*q+q;
      if(ax>=az)an=1.57079637-an; if(bz<0)an=3.14159274-an; if(bx<0)an=-an;
      const tx=(an/6.2831853+.5)*TW, ty=LAT[(by+1)*2048|0], ti=((ty|0)*TW+(tx|0)%TW)*4, o=(py*S+px)*4;
      let lit=x*L[0]+y*L[1]+z*L[2]; lit=lit>0?LIT[lit*1024|0]:0;
      // soft terminator + faint ambient on the dark side
      const s=(.05+1.02*lit)*n[k+5], rim=RIM[z*255|0]*(.12+lit);
      let r=sky[ti]*s+rim*.95, g=sky[ti+1]*s+rim*.8, b=sky[ti+2]*s+rim*.58;
      if(lit<.34&&city[ti>>2]){           // the city lights, blended from the four texture pixels around so the letters stay smooth
        const fu=tx-.5+TW, fv=ty>.5?ty-.5:0, u0=fu|0, au=fu-u0, v0=fv|0, av=fv-v0, r0=v0*TW, r1=(v0<TH-1?v0+1:v0)*TW, x0=u0%TW, x1=(u0+1)%TW;
        const top=city[r0+x0]*(1-au)+city[r0+x1]*au, low=city[r1+x0]*(1-au)+city[r1+x1]*au;
        const glow=(top+(low-top)*av)*(1-lit*2.94)*n[k+5]; r+=glow; g+=glow*.78; b+=glow*.42;
      }
      d[o]=r; d[o+1]=g; d[o+2]=b;
      d[o+3]=255*n[k+6];
    }
    ctx.putImageData(img,0,0);
    const hx2=S/2+L[0]*S*.2, hy2=S/2+L[1]*S*.2;          // highlight follows the moon
    const g=ctx.createRadialGradient(hx2,hy2,0,hx2,hy2,S*.45);
    g.addColorStop(0,'rgba(255,248,235,.15)');g.addColorStop(1,'rgba(255,248,235,0)');
    ctx.fillStyle=g;ctx.beginPath();ctx.arc(S/2,S/2,S/2,0,7);ctx.fill();
    box.style.setProperty('--gx',L[0]*16+'px'); box.style.setProperty('--gy',L[1]*16+'px');   // the glow behind leans towards the light
  }
  // ---- loop ----
  let pDrag=false, visible=false, raf=0, prev=0, slow=0, seen=0;
  function loop(now){
    raf=visible?requestAnimationFrame(loop):0;   // nothing runs while the planet is off screen
    if(TOUCH&&!pDrag&&!mDrag&&prev&&now-prev<30)return;   // 30 times a second is enough for a slow turn
    // steps of 1/60 s, so it spins at the same speed on 60, 90 and 120 Hz screens
    const f=prev?Math.min(3,(now-prev)/16.667):1; prev=now;
    lightOff+=(lead*Math.PI-lightOff)*(1-Math.pow(.93,f));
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
  const ready=then=>(painting=painting||paint()).then(then);
  const start=()=>{if(visible){ if(!N)setup(); if(!raf){prev=0;raf=requestAnimationFrame(loop)} }};
  new IntersectionObserver(e=>{visible=e[e.length-1].isIntersecting; if(visible)ready(start);},{rootMargin:TOUCH?'0px':'150px'}).observe(pbox);
  if(TOUCH&&window.requestIdleCallback) requestIdleCallback(()=>ready(()=>{if(!N){setup();placeMoon();draw()}}),{timeout:6000});   // ready before it scrolls into view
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
  moons.forEach((moon,i)=>{
    let far=0;   // how far this press has moved: a drag moves the light, a click opens the founder's profile
    let px=0,py=0;
    moon.addEventListener('pointerenter',()=>{if(!mDrag)lightFrom(i)});
    moon.addEventListener('focus',()=>lightFrom(i));
    moon.addEventListener('dragstart',e=>e.preventDefault());
    moon.addEventListener('click',e=>{if(far>6)e.preventDefault();far=0});
    moon.addEventListener('pointerdown',e=>{if(e.button)return;e.stopPropagation();mDrag=true;far=0;px=e.clientX;py=e.clientY;lightFrom(i);moon.classList.add('drag');moon.setPointerCapture(e.pointerId);mLast=angleAt(e);mT=performance.now();omega=0});
    moon.addEventListener('pointermove',e=>{
      if(!mDrag)return;
      far=Math.max(far,Math.hypot(e.clientX-px,e.clientY-py)); if(far<=6)return;
      hideHint();
      const a=angleAt(e), now=performance.now(); let da=a-mLast;
      if(da>Math.PI)da-=2*Math.PI; if(da<-Math.PI)da+=2*Math.PI;
      phi+=da; omega=da/(Math.max(8,now-mT)/16.7); mLast=a; mT=now;
    });
    const endM=()=>{if(!mDrag)return;mDrag=false;moon.classList.remove('drag');
      if(Math.abs(omega)<1e-4)omega=MBASE; omega=Math.max(-.15,Math.min(.15,omega));};
    moon.addEventListener('pointerup',endM); moon.addEventListener('pointercancel',endM);
  });
  placeMoon();
  addEventListener('resize',()=>{ placeMoon(); if(N&&box.clientWidth!==box0)setup(); });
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
const rows=rowsEl.map((el,r)=>({el,r,x:r?-400:0,dir:r?1:-1,speed:38,half:0,v:0,n:1,set:[...el.children]}));   // v = extra speed from a throw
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
  seek={R,from:R.x,to:best,t0:performance.now(),d:Math.min(1600,Math.max(700,dist*.9)),id};
  wake();
  setHint(`Finding “${VIDEOS[id].title}”…`,true);
  setActiveIcon(VIDEOS[id].cat);
  const top=grid.getBoundingClientRect().top;
  if(top<0||top>innerHeight*.5) grid.scrollIntoView({behavior:'smooth',block:'center',inline:'nearest'});
}

let timer=null;
function startPlay(id,tile){
  const W=grid.getBoundingClientRect(), cx=W.left+W.width/2;
  let bd=1e9;
  if(!tile) grid.querySelectorAll(`.tile[data-id="${id}"]`).forEach(t=>{const b=t.getBoundingClientRect();const d=Math.abs(b.left+b.width/2-cx);if(d<bd){bd=d;tile=t}});
  const v=VIDEOS[id];
  if(v.src){openFilm(id,tile);return}
  mode='play'; playing=tile; grid.classList.add('focus'); tile.classList.add('playing');
  const bar=tile.querySelector('.bar i');
  setHint(`Now playing: ${v.title} · ${v.client}`,true);
  if(window.jtrack) jtrack('play', v.title);
  if(caseLink){ if(v.page){caseLink.href=v.page;caseLink.textContent=DATA.caseLabel||'See the full story →';caseLink.hidden=false}else{caseLink.hidden=true} }
  const t0=performance.now(), D=PLACEHOLDER_SECONDS*1000;
  (function step(){ if(playing!==tile)return; const k=(performance.now()-t0)/D; bar.style.width=Math.min(100,k*100)+'%';
    if(k>=1){stopPlay();return} timer=requestAnimationFrame(step) })();
}
/* the full film opens in the popup (player.js); the wall waits behind it */
let filmOpen=false;
function openFilm(id,tile){
  holdWall(VIDEOS[id].cat);
  playFilm(VIDEOS[id],tile,tile.querySelector('video.loop'),freeWall);
}
function playFilm(v,el,loop,done){
  if(window.jtrack) jtrack('play', v.title);
  jplayer.open({src:v.src,title:v.title,cat:[v.cat,v.client].filter(Boolean).join(' · '),poster:loop?loop.poster:'',page:v.page,pageLabel:DATA.caseLabel,
    tall:!!loop&&loop.videoHeight>loop.videoWidth},el,done);
}
function holdWall(cat){ mode='play'; filmOpen=true; setActiveIcon(cat); grid.querySelectorAll('video.loop').forEach(l=>l.pause()); }
function freeWall(){
  filmOpen=false; stopPlay();
  grid.querySelectorAll('video.loop').forEach(l=>{if(vio){vio.unobserve(l);vio.observe(l)}});   // the loops near the screen play again
}
function stopPlay(silent){
  if(timer)cancelAnimationFrame(timer);
  if(playing){ playing.querySelector('.bar i').style.width='0'; playing.classList.remove('playing'); playing=null; }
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
  const id=+t.dataset.id;
  if(VIDEOS[id].src){stopPlay(true);startPlay(id,t)}else goTo(id);
});

/* dock */
const catIdx={};
document.querySelectorAll('#dock .ic').forEach(b=>b.addEventListener('click',()=>{
  const cat=b.dataset.cat, list=VIDEOS.map((v,i)=>v.cat===cat?i:-1).filter(i=>i>=0);
  if(!list.length)return;
  const films=list.map(i=>VIDEOS[i]).filter(v=>v.src);
  if(films.length>1){                       // many films of this type: show them all as planets (space.js)
    stopPlay(true); holdWall(cat);
    jspace.open({cat,items:films,pick:(i,el,done)=>playFilm(films[i],el,el,done)},b,freeWall);
    return;
  }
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
    if(SAVE&&v.poster)return;                               // the picture is enough
    if(!v.src&&v.dataset.src)v.src=v.dataset.src; if(!filmOpen)v.play().catch(()=>{}); } else if(v.src){ v.pause(); } }),{rootMargin:TOUCH?'0px 40px':'300px'});   // a phone can only play a few at once
grid.querySelectorAll('video.loop').forEach(v=>vio.observe(v));
/* the wall shows 10 seconds at most, even if a longer clip was uploaded */
grid.addEventListener('timeupdate',e=>{ if(e.target.currentTime>=10) e.target.currentTime=0; },true);
/* right-click offers "save video": not on our films */
grid.addEventListener('contextmenu',e=>e.preventDefault());
let lastW=innerWidth;
window.addEventListener('resize',()=>{ if(innerWidth===lastW)return; lastW=innerWidth; if(filmOpen){measure();return} stopPlay();measure() });   // phones resize when the address bar hides: ignore that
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
})();
