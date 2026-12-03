'use strict';
(() => {
const screen=document.body.dataset.screen, $=s=>document.querySelector(s);
const templates={
 'product-focus':{name:'Sản phẩm nổi bật',count:3,video:false,description:'Ba góc nhìn sản phẩm · Tiêu đề trên, media giữa, CTA dưới'},
 'service-steps':{name:'Dịch vụ qua ba bước',count:3,video:true,description:'Ba bước cố định · Media trên, mô tả bên dưới'},
 announcement:{name:'Thông báo',count:1,video:true,description:'Một thông điệp · Tiêu đề, media chính và CTA'}
};
const fresh=()=>({template:'',drafts:{},brand:{color:'indigo'},state:'ready',revision:0,rendered:-1,review:false,scene:0,message:'',exported:false});
const draft=s=>s.drafts[s.template]||{media:[],text:{},duration:15,rights:false};
const fields=s=>s.template==='service-steps'?[['step1','Mô tả bước 1',160,5],['step2','Mô tả bước 2',160,5],['step3','Mô tả bước 3',160,5]]:[['title','Tiêu đề',80,3],['cta','Lời kêu gọi hành động (CTA)',120,4]];
const errors=s=>{if(!templates[s.template])return ['Chọn một mẫu'];const d=draft(s),t=templates[s.template],e=[];for(let i=0;i<t.count;i++)if(!d.media[i]||d.media[i].bad)e.push(`Chọn lại media ${i+1}`);for(const [k,label,max] of fields(s)){const n=Array.from(d.text[k]||'').length;if(!n||!(d.text[k]||'').trim()||n>max)e.push(`${label}: cần 1–${max} ký tự`);}if(!Number.isFinite(d.duration)||d.duration<=0||d.duration>60)e.push('Thời lượng cần lớn hơn 0 và ≤60 giây');if(!d.rights)e.push('Xác nhận khai báo quyền sử dụng');for(const key of ['logo','voice'])if(s.brand[key]?.bad)e.push(`Chọn lại hoặc bỏ ${key} không đọc được`);return e;};
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const mediaHTML=(m,cls='media')=>m?`<${m.kind==='video'?'video controls preload="metadata"':'img'} class="${cls}" src="${esc(m.url)}" ${m.kind==='video'?'':'alt="Media local đã chọn"'}></${m.kind==='video'?'video':'img'}>`:'';
if(screen==='shell'){
 let s=fresh();const frame=$('iframe'),urls=new Set();
 const send=()=>{frame.contentWindow.postMessage({type:'snapshot',s},'*');$('#state').value=s.state;$('#notice').textContent=s.message;document.querySelectorAll('[data-route]').forEach(b=>{if(b.dataset.route===s.route)b.setAttribute('aria-current','step');else b.removeAttribute('aria-current');});};
 const changed=()=>{s.revision++;s.review=false;s.exported=false;if(s.rendered>=0)s.state='stale';};
 function route(next){const order=['gallery','slots','brand','preview'];if(!order.includes(next))return;if(s.state==='loading'){s.message='Đang mô phỏng: bấm Dừng mô phỏng để tiếp tục.';send();return;}if(next!=='gallery'&&!s.template){s.message='Cần chọn mẫu trước.';send();return;}if(order.indexOf(next)>1&&errors(s).length){s.state='missing';s.message=errors(s).join(' · ');next='slots';}s.route=next;frame.src=`screens/${next}.html`;send();}
 document.querySelectorAll('[data-route]').forEach(b=>b.onclick=()=>route(b.dataset.route));
 $('#state').onchange=e=>{s.state=e.target.value;s.review=false;s.exported=false;s.message='Trạng thái minh họa do người kiểm thử chọn.';send();};
 $('#reset').onclick=()=>{urls.forEach(u=>URL.revokeObjectURL(u));urls.clear();s=fresh();route('gallery');};
 window.addEventListener('beforeunload',()=>urls.forEach(u=>URL.revokeObjectURL(u)));
 window.addEventListener('message',e=>{if(e.source!==frame.contentWindow||!e.data||e.data.type!=='action')return;const {action,key,value}=e.data;
 if(action==='hello'){send();return;}if(action==='go'){route(value);return;}
 if(action==='recover'){s.state='ready';s.message='Đã trở về trạng thái thao tác. Nội dung vẫn cần hợp lệ.';send();return;}
 if(s.state==='loading'){s.message='Dừng mô phỏng trước khi thay nội dung.';send();return;}
 if(action==='template'&&templates[value]){s.template=value;s.drafts[value] ||= {media:[],text:{},duration:15,rights:false};s.scene=0;changed();s.message='Đã chọn mẫu; draft từng mẫu được giữ trong phiên.';}
 if(action==='text'){draft(s).text[key]=String(value);changed();}
 if(action==='duration'){draft(s).duration=Number(value);changed();}
 if(action==='rights'){draft(s).rights=!!value;changed();}
 if(action==='color'&&['indigo','purple'].includes(value)){s.brand.color=value;changed();}
 if(action==='file'){
 const file=e.data.file,t=templates[s.template],isMedia=key.startsWith('media'),allowed=isMedia?(t?.video?['image/png','image/jpeg','video/mp4']:['image/png','image/jpeg']):key==='logo'?['image/png']:['audio/wav','audio/x-wav','audio/wave'];
 if(file && file.size>25*1024*1024){s.state='unsupported';s.message='Mockup chỉ nhận file tối đa 25 MB để giới hạn bộ nhớ; đây chưa phải giới hạn production.';send();return;}
 if(!file||!allowed.includes(file.type)){s.state='unsupported';s.message='Loại file không hỗ trợ hoặc MIME không xác định. Chọn lại đúng PNG/JPEG, MP4 hoặc WAV theo slot.';send();return;}
 const target=isMedia?draft(s).media:s.brand,slot=isMedia?Number(key.slice(5)):key;
 // Data URLs work across file:// iframe opaque origins; kept in session RAM only.
 const reader=new FileReader();reader.onload=()=>{target[slot]={name:file.name,url:reader.result,kind:file.type.startsWith('video')?'video':file.type.startsWith('audio')?'audio':'image'};changed();s.message='File local đã chọn; chưa xác minh codec, alpha, quyền hay thời lượng nguồn.';send();};reader.onerror=()=>{s.state='error';s.message='Không đọc được file local. Chọn lại file.';send();};reader.readAsDataURL(file);
 }
 if(action==='remove'){const target=key.startsWith('media')?draft(s).media:s.brand,slot=key.startsWith('media')?Number(key.slice(5)):key;if(target[slot]){URL.revokeObjectURL(target[slot].url);urls.delete(target[slot].url);delete target[slot];changed();}}
 if(action==='decode-error'){if(s.brand[key])s.brand[key].bad=true;if(key.startsWith('media')&&draft(s).media[Number(key.slice(5))])draft(s).media[Number(key.slice(5))].bad=true;s.state='error';s.message='Browser không đọc được media. Chọn lại file tại đúng slot; chưa xác minh codec.';s.review=false;}
 if(action==='scene')s.scene=Number(value);
 if(action==='simulate'){if(errors(s).length){s.state='missing';s.message=errors(s).join(' · ');}else if(s.state==='ready'||s.state==='stale'){s.state='loading';s.message='Đang mô phỏng; không có render worker. Bấm Kết thúc mô phỏng hoặc Dừng.';}}
 if(action==='review')s.review=!!value&&s.rendered===s.revision&&s.state==='ready';
 if(action==='export'){s.exported=s.review&&s.rendered===s.revision&&s.state==='ready';s.message=s.exported?'Mô phỏng bước xuất: không tạo MP4, không gọi backend.':'Cần bản xem mô phỏng mới và xác nhận đã xem.';}
 send();});
 // Completion is explicit, with no invented progress or backend result.
 window.addEventListener('message',e=>{if(e.source!==frame.contentWindow||e.data?.type!=='action'||e.data.action!=='finish'||s.state!=='loading')return;s.state='ready';s.rendered=s.revision;s.review=false;s.message='Bản xem mô phỏng đã cập nhật; không phải render engine.';send();});
 s.route='gallery';frame.onload=send;return;
}
function action(action,key,value,extra={}){parent.postMessage({type:'action',action,key,value,...extra},'*');}
if(parent===window){document.body.insertAdjacentHTML('afterbegin','<p class="standalone">MOCKUP / chờ BA. Mở <a href="../index.html">index shell</a> để thao tác và giữ draft.</p>');return;}
let current;
function render(s){current=s;const d=draft(s),t=templates[s.template],busy=s.state==='loading';const messages={empty:'Chưa có nội dung — chọn mẫu và file local để bắt đầu.',missing:'Thiếu hoặc không hợp lệ: '+errors(s).join(' · '),unsupported:'Capability hoặc loại file không hỗ trợ. Không dùng fallback im lặng.',loading:'Đang mô phỏng trạng thái tải. Không có tiến trình render thật.',error:'Lỗi minh họa / không đọc được file. Chọn lại file nếu lỗi đọc media.',stale:'Bản xem cũ hết hiệu lực. Tạo lại mô phỏng sau khi sửa nội dung.'};
 $('#feedback').innerHTML=(s.state!=='ready'?`<div class="feedback"><strong>${esc(s.state)}</strong><p>${esc(messages[s.state])}</p>${busy?'<button data-action="finish">Kết thúc mô phỏng</button> ':''}<button data-action="recover">${busy?'Dừng mô phỏng':'Trở lại thao tác / thử lại'}</button> <button data-go="slots">Về nội dung</button></div>`:'')+`<p role="status">${esc(s.message)}</p>`;
 if(screen==='gallery')$('#templates').innerHTML=Object.entries(templates).map(([id,x],i)=>`<article class="card ${s.template===id?'selected':''}"><div class="illustration" aria-label="Minh họa CSS, không phải video"><span class="chip">0${i+1} / ${x.count} media</span><i></i><i></i><small>Minh họa CSS · không phải asset mẫu</small></div><h2>${x.name}</h2><p>${x.description}</p><p class="muted">${x.count} ${x.video?'ảnh/video':'ảnh'} · ${id==='service-steps'?'3 mô tả':'Tiêu đề + CTA'}</p><button data-template="${id}" ${busy?'disabled':''}>${s.template===id?'Đang chọn':'Chọn mẫu'}</button></article>`).join('');
 if(screen==='slots'){
 $('#summary').textContent=t?`${t.name} · ${t.count} slot media bắt buộc · ${t.count} cảnh cố định`:'Cần chọn mẫu';
 $('#slot-form').innerHTML=t?Array.from({length:t.count},(_,i)=>`<section class="card"><h2>Media ${i+1} <span class="chip">Bắt buộc</span></h2>${mediaHTML(d.media[i])}<p>${esc(d.media[i]?.name||'Chưa chọn file')}</p><label for="media${i}">${t.video?'Ảnh PNG/JPEG hoặc video MP4':'Ảnh PNG/JPEG'}</label><input id="media${i}" data-file="media${i}" type="file" accept="image/png,image/jpeg${t.video?',video/mp4':''}"><button data-remove="media${i}">Bỏ file ${i+1}</button></section>`).join('')+`<section class="card">${fields(s).map(([k,label,max,lines])=>`<label for="${k}">${label} * (${max} ký tự / ${lines} dòng tối đa)</label><input id="${k}" data-text="${k}" value="${esc(d.text[k]||'')}" aria-describedby="${k}-help"><small id="${k}-help" class="${Array.from(d.text[k]||'').length>max?'error':''}">${Array.from(d.text[k]||'').length}/${max} · Vượt giới hạn sẽ chặn. Ngắt dòng/độ rộng chữ thật cần engine kiểm.</small>`).join('')}<label for="duration">Tổng thời lượng (giây) *</label><input id="duration" type="number" min="1" max="60" step="1" value="${esc(d.duration)}"><small>Chia đều ${t.count} cảnh, không loop video ngầm; chưa probe nguồn.</small><label><input id="rights" type="checkbox" ${d.rights?'checked':''}> Tôi khai có quyền dùng tài sản này *</label><small>Khai báo không đồng nghĩa xác minh pháp lý/AI SAFE; production vẫn cần evidence.</small></section>`:'<button data-go="gallery">Chọn mẫu trước</button>';
 }
 if(screen==='brand')$('#brand-form').innerHTML=`<h2>Nhận diện local (tùy chọn)</h2><label for="color">Màu nhấn</label><select id="color"><option value="indigo" ${s.brand.color==='indigo'?'selected':''}>Chàm · token PRIMARY</option><option value="purple" ${s.brand.color==='purple'?'selected':''}>Tím · token ACCENT_PURPLE</option></select><p>Font đóng: Segoe UI (hệ thống); không nhập font ngoài.</p><label for="logo">Logo PNG (alpha theo đề xuất)</label><input id="logo" data-file="logo" type="file" accept="image/png">${mediaHTML(s.brand.logo)}<p>${esc(s.brand.logo?.name||'Không logo')}</p><button data-remove="logo">Bỏ logo</button><label for="voice">Voice WAV/PCM local — tùy chọn</label><input id="voice" data-file="voice" type="file" accept="audio/wav,audio/x-wav"><p>${esc(s.brand.voice?.name||'Không voice; không tự TTS')}</p>${s.brand.voice?`<audio controls src="${esc(s.brand.voice.url)}"></audio>`:''}<button data-remove="voice">Bỏ voice</button>`;
 if(screen==='preview'){
 const i=Math.min(s.scene,(t?.count||1)-1);$('#stage').innerHTML=t?`${s.brand.logo?mediaHTML(s.brand.logo,'logo'):''}<span class="chip">MÔ PHỎNG · ${i+1}/${t.count}</span><h2>${esc(d.text.title||'')}</h2>${mediaHTML(d.media[i])||'<div class="illustration">Chưa chọn media · minh họa CSS</div>'}<p>${esc(s.template==='service-steps'?d.text['step'+(i+1)]||'':d.text.cta||'')}</p>`:'Chưa chọn mẫu';
 $('#stage').style.borderColor=s.brand.color==='purple'?'var(--purple)':'var(--primary)';
 $('#scenes').innerHTML=t?Array.from({length:t.count},(_,i)=>`<button data-scene="${i}" aria-pressed="${s.scene===i}">Cảnh ${i+1}</button>`).join(''):'';
 $('#snapshot').textContent=`Snapshot đề xuất v1 · draft r${s.revision} · ${s.rendered===s.revision?'Mô phỏng khớp draft':'Chưa có mô phỏng khớp draft'} · ${d.duration}s / 9:16`;
 $('#review').checked=s.review;$('#review').disabled=s.rendered!==s.revision||s.state!=='ready';$('#export').disabled=!s.review||s.rendered!==s.revision||s.state!=='ready';$('#simulate').disabled=errors(s).length>0||!['ready','stale'].includes(s.state);$('#result').textContent=s.exported?'Đã mô phỏng bước xuất; không tạo video.':'';
 }
 document.querySelectorAll('[data-go]').forEach(b=>b.onclick=()=>action('go','',b.dataset.go));document.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>action(b.dataset.action));document.querySelectorAll('[data-template]').forEach(b=>b.onclick=()=>action('template','',b.dataset.template));
 document.querySelectorAll('[data-text]').forEach(el=>el.onchange=()=>action('text',el.dataset.text,el.value));
 document.querySelectorAll('[data-file]').forEach(el=>el.onchange=()=>{if(el.files[0])action('file',el.dataset.file,null,{file:el.files[0]});});
 document.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>action('remove',b.dataset.remove));document.querySelectorAll('[data-scene]').forEach(b=>b.onclick=()=>action('scene','',b.dataset.scene));
 for(const key of ['duration','rights','color','review'])if($('#'+key))$('#'+key).onchange=e=>action(key,'',e.target.type==='checkbox'?e.target.checked:e.target.value);
 if($('#simulate'))$('#simulate').onclick=()=>action('simulate');if($('#export'))$('#export').onclick=()=>action('export');
 document.querySelectorAll('img,video,audio').forEach(el=>el.onerror=()=>{if(s.state!=='error')action('decode-error',screen==='slots'?'media'+d.media.findIndex(m=>m?.url===el.getAttribute('src')):screen==='brand'?(el.tagName==='AUDIO'?'voice':'logo'):'media'+s.scene);});
 if(busy)document.querySelectorAll('input,select,[data-remove],[data-template],[data-scene]').forEach(el=>el.disabled=true);
}
window.addEventListener('message',e=>{if(e.source===parent&&e.data?.type==='snapshot'){const focus=document.activeElement?.id;render(e.data.s);if(focus&&$('#'+focus))$('#'+focus).focus();}});action('hello');
})();
