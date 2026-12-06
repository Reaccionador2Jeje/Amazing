const form=document.querySelector('#searchForm');
const input=document.querySelector('#query');
const results=document.querySelector('#results');
const accountLink=document.querySelector('#accountLink');
const uploadPanel=document.querySelector('#imageUploadPanel');
const uploadInput=document.querySelector('#imageUploadInput');
const uploadStatus=document.querySelector('#imageUploadStatus');
const params=new URLSearchParams(location.search);
const store=sessionStorage;
let config;
let mode='web';

const enc=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'');
const random=n=>enc(crypto.getRandomValues(new Uint8Array(n)));
async function sha(v){return enc(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(v)))}

async function loadStats(){
  const el=document.querySelector('#indexStats');
  if(!el)return;
  try{
    const r=await fetch('/api/stats'),s=await r.json();
    if(!r.ok)throw Error('stats unavailable');
    el.textContent=Number(s.indexed_pages||0).toLocaleString()+' pages · '+Number(s.indexed_images||0).toLocaleString()+' images · '+Number(s.total_searches||0).toLocaleString()+' searches · '+Number(s.pending_urls||0).toLocaleString()+' URLs waiting';
  }catch{el.textContent='Independent search index · AtDev'}
}

async function init(){
  loadStats();
  config=await fetch('/api/config').then(r=>r.json());
  uploadPanel.hidden=!(mode==='images'&&config.cloudinary_cloud_name&&config.cloudinary_upload_preset);
  if(params.has('code'))await finishLogin();
  if(params.has('error')){results.textContent='AtDev sign-in was cancelled or denied.';history.replaceState({},'','/')}
  accountLink.textContent=store.getItem('amazing_access')?'AtDev account':'Sign in';
  accountLink.onclick=e=>{e.preventDefault();startLogin()};
  accountLink.href='#';
  document.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>{
    mode=b.dataset.mode;
    document.querySelectorAll('[data-mode]').forEach(x=>x.classList.toggle('active',x===b));
    uploadPanel.hidden=!(mode==='images'&&config.cloudinary_cloud_name&&config.cloudinary_upload_preset);
    if(input.value.trim())runSearch(input.value.trim());
  }));
  if(params.get('type')==='images'){
    mode='images';
    document.querySelectorAll('[data-mode]').forEach(x=>x.classList.toggle('active',x.dataset.mode===mode));
    uploadPanel.hidden=!(config.cloudinary_cloud_name&&config.cloudinary_upload_preset);
  }
  if(params.has('q')){input.value=params.get('q');runSearch(input.value)}
}

async function startLogin(){
  if(!config.client_id){results.textContent='AtDev Accounts OAuth client is not configured for this deployment.';return}
  const verifier=random(48),state=random(24);
  store.setItem('amazing_pkce',verifier);store.setItem('amazing_state',state);
  const meta=await fetch(config.issuer+'/.well-known/openid-configuration').then(r=>r.json());
  const u=new URL(meta.authorization_endpoint);
  Object.entries({client_id:config.client_id,redirect_uri:config.redirect_uri||location.origin+'/',response_type:'code',scope:'openid profile email',state,code_challenge:await sha(verifier),code_challenge_method:'S256'}).forEach(([k,v])=>u.searchParams.set(k,v));
  location.href=u.toString();
}

async function finishLogin(){
  if(params.get('state')!==store.getItem('amazing_state')){results.textContent='Sign-in state validation failed.';history.replaceState({},'','/');return}
  try{
    const meta=await fetch(config.issuer+'/.well-known/openid-configuration').then(r=>r.json());
    const body=new URLSearchParams({grant_type:'authorization_code',client_id:config.client_id,code:params.get('code'),redirect_uri:config.redirect_uri||location.origin+'/',code_verifier:store.getItem('amazing_pkce')||''});
    const r=await fetch(meta.token_endpoint,{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body});
    const d=await r.json();
    if(!r.ok)throw Error(d.error_description||d.error);
    store.setItem('amazing_access',d.access_token);
    accountLink.textContent='AtDev account';
  }catch(e){results.textContent='AtDev sign-in failed: '+e.message}
  finally{store.removeItem('amazing_pkce');store.removeItem('amazing_state');history.replaceState({},'','/')}
}

form.addEventListener('submit',e=>{
  e.preventDefault();
  const q=input.value.trim();
  if(q){history.pushState({},'','/?q='+encodeURIComponent(q)+(mode==='images'?'&type=images':''));runSearch(q)}
});

uploadInput.addEventListener('change',async()=>{
  const file=uploadInput.files?.[0];
  if(!file)return;
  if(!store.getItem('amazing_access')){uploadStatus.textContent='Sign in with AtDev Accounts before uploading.';uploadInput.value='';return}
  const allowed=['image/jpeg','image/png','image/webp','image/gif','image/avif'];
  if(!allowed.includes(file.type)){uploadStatus.textContent='Unsupported format. Use JPG, PNG, WebP, GIF or AVIF.';uploadInput.value='';return}
  if(file.size>8*1024*1024){uploadStatus.textContent='The image must be 8 MiB or smaller.';uploadInput.value='';return}
  uploadStatus.textContent='Uploading public image to Cloudinary…';
  const body=new FormData();
  body.append('file',file);
  body.append('upload_preset',config.cloudinary_upload_preset);
  try{
    const endpoint='https://api.cloudinary.com/v1_1/'+encodeURIComponent(config.cloudinary_cloud_name)+'/image/upload';
    const response=await fetch(endpoint,{method:'POST',body});
    const data=await response.json();
    if(!response.ok)throw Error(data.error?.message||'Cloudinary upload failed');
    uploadStatus.replaceChildren();
    const link=document.createElement('a');
    link.href=data.secure_url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open uploaded image';
    uploadStatus.append('Upload complete: ',link);
  }catch(error){uploadStatus.textContent='Upload failed: '+error.message}
  finally{uploadInput.value=''}
});

async function runSearch(q){
  results.innerHTML='<div class="state">Searching the Amazing '+(mode==='images'?'image':'web')+' index…</div>';
  try{
    const endpoint=mode==='images'?'/api/images':'/api/search';
    const r=await fetch(endpoint+'?q='+encodeURIComponent(q)),d=await r.json();
    if(!r.ok)throw Error(d.detail||'Search unavailable');
    if(!d.results.length){
      const count=Number(mode==='images'?0:d.indexed_pages||0);
      results.textContent=mode==='images'?'No indexed images match this search yet.':'No matches for this search. Amazing currently has '+count.toLocaleString()+' indexed pages.';
      return;
    }
    if(mode==='images'){
      const grid=document.createElement('div');grid.className='image-grid';
      d.results.forEach(x=>{
        const card=document.createElement('article');card.className='image-result';
        const link=document.createElement('a');link.href=x.page_url;link.target='_blank';link.rel='noopener noreferrer';
        const img=document.createElement('img');img.src=x.image_url;img.alt=x.alt_text||x.title||'Indexed image';img.loading='lazy';img.referrerPolicy='no-referrer';img.onerror=()=>card.remove();
        const caption=document.createElement('p');caption.textContent=x.alt_text||x.page_title||x.title||'Image';
        link.textContent='Open source page';card.append(img,link,caption);grid.append(card);
      });
      results.replaceChildren(grid);return;
    }
    results.replaceChildren(...d.results.map(x=>{
      const a=document.createElement('article');a.className='result';
      const l=document.createElement('a');l.href=x.url;l.target='_blank';l.rel='noopener noreferrer';l.textContent=x.title||x.url;
      const u=document.createElement('div');u.className='url';u.textContent=x.url;
      const p=document.createElement('p');p.textContent=x.description||'';
      a.append(l,u,p);return a;
    }));
  }catch(e){results.textContent='Search is temporarily unavailable.'}
}

init();