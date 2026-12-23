/* "Book your project": type, budget, contact. Options come from the server (see #page-data). */
(function(){
"use strict";
const form=document.getElementById('bkForm'); if(!form)return;
const $=id=>document.getElementById(id), all=q=>[...document.querySelectorAll('#book '+q)];
const DATA=JSON.parse($('page-data').textContent||'{}');
const BUDGETS=Object.assign({inr:[],usd:[]},DATA.budgets);
const MAXF=DATA.maxFiles||5, MAXMB=DATA.maxFileMb||25;
const STILL=matchMedia('(prefers-reduced-motion: reduce)').matches;
const csrf=(document.querySelector('meta[name=csrf-token]')||{}).content||'';
const blank=()=>({step:0,type:'',cur:'inr',tier:-1,own:'',via:'WhatsApp'});   // step 3 is the thank-you
let S=blank(), timer=0;

const digits=v=>v.replace(/\D/g,'').replace(/^0+/,'').slice(0,9);
const pretty=()=>S.own&&Number(S.own).toLocaleString(S.cur==='inr'?'en-IN':'en-US');   // 1,50,000 or 150,000
const budget=()=>S.own?(S.cur==='inr'?'₹':'$')+pretty():BUDGETS[S.cur][S.tier]||'';
const mark=(b,on)=>{b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)};

/* budget pictures: from a small moon up to Jupiter, however many options the admin set */
const planet=(r,bands,n)=>`<svg width="${r*2}" height="${r*2}" viewBox="-50 -50 100 100" aria-hidden="true"><defs><clipPath id="bkc${n}"><circle r="50"/></clipPath><radialGradient id="bkg${n}" cx=".32" cy=".28" r=".85"><stop offset=".45" stop-color="#141413" stop-opacity="0"/><stop offset="1" stop-color="#141413" stop-opacity=".5"/></radialGradient></defs><g clip-path="url(#bkc${n})"><circle r="50" fill="#EAD3AC"/>${bands}</g><circle r="50" fill="url(#bkg${n})"/></svg>`;
const SIZES=[[15,'<circle cx="-16" cy="-12" r="13" fill="#B89A74"/><circle cx="18" cy="14" r="9" fill="#B89A74"/>'],
  [25,'<g transform="rotate(-22)"><path d="M-60-8H60V12H-60z" fill="#D9A46A"/></g>'],
  [36,'<g transform="rotate(-22)"><path d="M-60-30H60V-18H-60zM-60 22H60V34H-60z" fill="#D9A46A"/><path d="M-60-8H60V10H-60z" fill="#B9744C"/></g>']];
function picture(i,n){
  if(i===n-1)return `<img src="${$('bkJup').getAttribute('src')}" width="124" height="124" alt="">`;
  const [r,bands]=SIZES[Math.min(2,Math.round(i*3/(n-1)))]; return planet(r,bands,i);
}
function drawBudgets(){
  const list=BUDGETS[S.cur], box=$('bkBudgets');
  box.style.setProperty('--cols',Math.min(4,list.length)||1);
  box.innerHTML=list.map((_,i)=>`<button type="button" class="bk-tile" data-a data-i="${i}"><span class="bk-pic">${picture(i,list.length)}</span><span></span></button>`).join('');
  [...box.children].forEach((b,i)=>{b.lastChild.textContent=list[i]});
  number();
}
const number=()=>all('.bk-pane').forEach(p=>p.querySelectorAll('[data-a]').forEach((e,i)=>e.style.setProperty('--n',Math.min(i,12))));

/* orbit */
const arc=$('bkArc'), LEN=arc.getTotalLength(), STOPS=[0,.34,.66,1];
const put=(el,k)=>{const p=arc.getPointAtLength(LEN*k);el.style.left=p.x/6.4+'%';el.style.top=p.y/1.04+'%'};
const stops=all('.bk-stop');
stops.forEach((b,i)=>{put(b,STOPS[i]);b.onclick=()=>go(i)});
put($('bkJup'),1);
let at=0, raf=0;
const place=k=>{at=k;put($('bkMoon'),k);$('bkTrail').style.strokeDasharray=`${k} 2`};
function fly(to){
  cancelAnimationFrame(raf); if(STILL)return place(to);
  const from=at, t0=performance.now();
  const f=t=>{const k=Math.min(1,Math.max(0,(t-t0)/800)), e=k<.5?4*k*k*k:1-Math.pow(2-2*k,3)/2;
    place(from+(to-from)*e); if(k<1)raf=requestAnimationFrame(f)};
  raf=requestAnimationFrame(f);
}

function paint(){
  all('#bkTypes .bk-tile').forEach(b=>mark(b,b.dataset.t===S.type));
  all('#bkBudgets .bk-tile').forEach((b,i)=>mark(b,!S.own&&i===S.tier));
  all('#bkCur button').forEach(b=>mark(b,b.dataset.c===S.cur));
  all('#bkVia button').forEach(b=>mark(b,b.dataset.v===S.via));
  $('bkSign').textContent=S.cur==='inr'?'₹':'$';
  $('bkAmount').value=pretty(); $('bkAmount').placeholder=S.cur==='inr'?'35,000':'450';
  $('bkAmt').classList.toggle('has',!!S.own); $('bkNext').disabled=!S.own;
  const wa=S.via==='WhatsApp', c=$('bkContact');
  $('bkContactLabel').textContent=wa?'WhatsApp number':'Email address';
  c.type=c.autocomplete=wa?'tel':'email'; c.placeholder=wa?'+91 98765 43210':'you@email.com'; c.maxLength=wa?40:254;
  $('bkSum').textContent=`${S.type} · ${budget()}`;
  stops.forEach((b,i)=>{b.classList.toggle('now',i===S.step);b.classList.toggle('past',i<S.step);
    b.disabled=S.step===3||sending||(i===1&&!S.type)||(i===2&&(!S.type||!budget()))});
  $('bkOrbit').classList.toggle('arrived',S.step===3);
}
let sending=false;

function show(){
  all('.bk-pane').forEach(p=>{
    const on=+p.dataset.step===S.step; p.hidden=!on; p.classList.remove('in','out');
    if(on){p.classList.add('in');p.querySelector('h3').focus({preventScroll:true})}});
  const top=$('bkOrbit').getBoundingClientRect().top;
  if(top<90)scrollBy({top:top-110,behavior:STILL?'auto':'smooth'});   // keep the orbit clear of the menu
}
function go(n){
  clearTimeout(timer); if(n===S.step||sending)return;
  const old=form.querySelector(`.bk-pane[data-step="${S.step}"]`);
  $('bkStage').style.setProperty('--d',n<S.step?-1:1);
  S.step=n; fly(STOPS[n]); paint(); old.classList.remove('in'); old.classList.add('out');
  timer=setTimeout(show,STILL?0:190);
}
const next=n=>{paint();clearTimeout(timer);timer=setTimeout(()=>go(n),240)};   // let the choice light up first

$('bkTypes').onclick=e=>{const b=e.target.closest('.bk-tile');if(b){S.type=b.dataset.t;next(1)}};
$('bkBudgets').onclick=e=>{const b=e.target.closest('.bk-tile');if(b){S.tier=+b.dataset.i;S.own='';next(2)}};
$('bkCur').onclick=e=>{const b=e.target.closest('button');if(b&&b.dataset.c!==S.cur){S.cur=b.dataset.c;S.tier=-1;drawBudgets();paint()}};
$('bkAmount').oninput=e=>{   // commas appear while typing, the cursor keeps its place
  const el=e.target; let right=el.value.slice(el.selectionEnd).replace(/\D/g,'').length;
  S.own=digits(el.value); S.tier=-1; paint();
  let i=el.value.length; while(right>0&&i>0)if(/\d/.test(el.value[--i]))right--;
  el.setSelectionRange(i,i);
};
$('bkNext').onclick=()=>{if(S.own)go(2)};
$('bkVia').onclick=e=>{const b=e.target.closest('button');if(b&&b.dataset.v!==S.via){S.via=b.dataset.v;$('bkContact').value='';fail('Contact','');paint();$('bkContact').focus()}};
all('[data-back]').forEach(b=>b.onclick=()=>go(S.step-1));

function fail(f,msg){$('bkE'+f).textContent=msg;$('bkE'+f).hidden=!msg;
  if($('bk'+f)){$('bk'+f).classList.toggle('bad',!!msg);$('bk'+f).setAttribute('aria-invalid',!!msg)}}
$('bkName').oninput=()=>fail('Name','');
$('bkContact').oninput=()=>fail('Contact','');
$('bkFile').onchange=()=>{
  const f=[...$('bkFile').files];
  fail('File',f.length>MAXF?`Up to ${MAXF} files, please.`:f.some(x=>x.size>MAXMB*1048576)?`Each file can be up to ${MAXMB} MB.`:'');
};

form.addEventListener('submit',async e=>{
  e.preventDefault();
  if(S.step===1&&S.own)return go(2);
  if(S.step!==2||sending)return;
  const name=$('bkName').value.trim(), c=$('bkContact').value.trim(), wa=S.via==='WhatsApp';
  const okC=wa?/^[+\d\s()-]+$/.test(c)&&c.replace(/\D/g,'').length>=10:/^\S+@\S+\.\S+$/.test(c);
  fail('Send','');
  fail('Name',name?'':'Please add your name.');
  fail('Contact',okC?'':wa?'Please add your full WhatsApp number.':'Please check your email address.');
  if(!name||!okC){$(name?'bkContact':'bkName').focus();return}
  if(!$('bkEFile').hidden){$('bkMore').open=true;$('bkFile').focus();return}
  if(DATA.preview){fail('Send','Preview: requests are not sent from here.');return}
  let ref=$('bkRef').value.trim(); if(ref&&!/^https?:\/\//i.test(ref))ref='https://'+ref;
  const files=[...$('bkFile').files], btn=$('bkSend');
  const body=new FormData();
  body.append('payload',JSON.stringify({name,email:wa?'':c,whatsapp:wa?c:'',contact_via:S.via,video_type:S.type,
    length:$('bkLen').value,deadline:$('bkDate').value,plan:$('bkPlan').value.trim(),references:ref?[ref]:[],
    currency:S.cur.toUpperCase(),budget:budget(),company_site:$('bkSite').value,...(window.jsource?jsource():{})}));
  files.forEach(f=>body.append('files',f,f.name));
  sending=true; btn.disabled=true; btn.textContent=files.length?'Sending files…':'Sending…'; paint();
  const slow=setTimeout(()=>{btn.textContent='Still sending, please keep this page open…'},6000);   // the free server may be waking up
  let error='';
  try{
    // On the static copy the form posts to the Flask server: no cookies, no CSRF header (CORS-simple request).
    const r=await fetch(form.getAttribute('action'),csrf?{method:'POST',credentials:'same-origin',headers:{'X-CSRFToken':csrf},body}
      :{method:'POST',credentials:'omit',mode:'cors',body});
    let j={}; try{j=await r.json()}catch(_){}
    if(!r.ok||!j.ok)error=r.status===429?'Too many requests. Please try again in a while.':
      (j.error||'Something went wrong. Please try again, or write to us directly.');
  }catch(_){error='Could not send. Please check your connection and try again.'}
  clearTimeout(slow); sending=false; btn.disabled=false; btn.textContent='Send request'; paint();
  if(error){fail('Send',error);return}
  $('bkThanks').textContent=`Thank you, ${name.split(' ')[0]}.`;
  $('bkThxType').textContent=S.type; $('bkThxVia').textContent=S.via;
  go(3);
});
$('bkAgain').onclick=()=>{form.reset();$('bkMore').open=false;const s=blank();s.step=3;S=s;drawBudgets();go(0)};

drawBudgets(); place(0); paint();
})();
