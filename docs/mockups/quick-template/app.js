// File-mode screen bundle; exact copies of screens/*.html. See README for regeneration.
window.QT_SCREENS = {
  "advanced": "<section aria-labelledby=\"screen-title\"><h1 id=\"screen-title\" data-copy=\"advancedTitle\"></h1><p data-copy=\"advancedHelp\"></p><div class=\"columns\"><fieldset><legend data-copy=\"scene\"></legend><label for=\"scene\" data-copy=\"scene\"></label><select id=\"scene\"></select><label for=\"fit\" data-copy=\"fit\"></label><select id=\"fit\" data-scene-field=\"fit\"><option value=\"contain\" data-copy=\"contain\"></option><option value=\"cover\" data-copy=\"cover\"></option></select><label for=\"focalX\" data-copy=\"focalX\"></label><input id=\"focalX\" type=\"number\" min=\"0\" max=\"100\" step=\"1\" data-scene-field=\"focalX\" aria-describedby=\"focal-help\"><label for=\"focalY\" data-copy=\"focalY\"></label><input id=\"focalY\" type=\"number\" min=\"0\" max=\"100\" step=\"1\" data-scene-field=\"focalY\" aria-describedby=\"focal-help\"><p id=\"focal-help\" class=\"muted\" data-copy=\"focalHelp\"></p><label for=\"timing\" data-copy=\"timing\"></label><input id=\"timing\" type=\"number\" min=\"1\" max=\"60\" step=\"0.1\" data-scene-field=\"timing\" aria-describedby=\"timing-help\"><p id=\"timing-help\" class=\"muted\" data-copy=\"timingHelp\"></p><label for=\"origin\" data-copy=\"origin\"></label><select id=\"origin\" data-scene-field=\"origin\" aria-describedby=\"origin-help\"><option value=\"unknown\" data-copy=\"originUnknown\"></option><option value=\"owned\" data-copy=\"originOwned\"></option><option value=\"ai\" data-copy=\"originAI\"></option></select><p id=\"origin-help\" data-copy=\"originHelp\"></p></fieldset><div class=\"stack\"><fieldset><legend data-copy=\"wav\"></legend><label for=\"wav\" data-copy=\"wav\"></label><input id=\"wav\" type=\"file\" accept=\".wav,audio/wav\" aria-describedby=\"wav-help\"><p id=\"wav-name\" class=\"wrap\"></p><button id=\"clear-wav\" data-copy=\"clearWav\"></button><p id=\"wav-help\" class=\"muted\" data-copy=\"wavHelp\"></p><button disabled aria-describedby=\"original-reason\" data-copy=\"originalAudio\"></button><p id=\"original-reason\" data-copy=\"originalReason\"></p></fieldset><aside class=\"panel\"><h2 data-copy=\"aiTitle\"></h2><p id=\"ai-reason\" data-copy=\"aiWarning\"></p><button disabled aria-describedby=\"ai-reason\" data-copy=\"ai\"></button><p data-copy=\"aiDiff\"></p></aside></div></div><div class=\"actions\"><a href=\"#/media\" data-copy=\"back\"></a><a href=\"#/preview\" data-copy=\"preview\"></a></div></section>\n",
  "gallery": "<section aria-labelledby=\"screen-title\"><h1 id=\"screen-title\" data-copy=\"galleryTitle\"></h1><p class=\"muted\" data-copy=\"galleryHelp\"></p><div class=\"grid\">\n<article class=\"card\"><div class=\"demo\" data-copy=\"pending\"></div><h2 data-copy=\"product\"></h2><p data-copy=\"productDetail\"></p><small id=\"demo-product\" data-copy=\"demoReason\"></small><button disabled aria-describedby=\"demo-product\" data-copy=\"playDemo\"></button><button class=\"primary\" data-select=\"product-clean\" data-copy=\"choose\"></button></article>\n<article class=\"card\"><div class=\"demo\" data-copy=\"pending\"></div><h2 data-copy=\"service\"></h2><p data-copy=\"serviceDetail\"></p><small id=\"demo-service\" data-copy=\"demoReason\"></small><button disabled aria-describedby=\"demo-service\" data-copy=\"playDemo\"></button><button class=\"primary\" data-select=\"service-rhythm\" data-copy=\"choose\"></button></article>\n<article class=\"card\"><div class=\"demo\" data-copy=\"pending\"></div><h2 data-copy=\"announcement\"></h2><p data-copy=\"announcementDetail\"></p><small id=\"demo-announcement\" data-copy=\"demoReason\"></small><button disabled aria-describedby=\"demo-announcement\" data-copy=\"playDemo\"></button><button class=\"primary\" data-select=\"announcement-story\" data-copy=\"choose\"></button></article>\n</div></section>\n",
  "media": "<section aria-labelledby=\"screen-title\"><h1 id=\"screen-title\" data-copy=\"mediaTitle\"></h1><p data-copy=\"mediaHelp\"></p><p><span data-copy=\"selected\"></span><strong data-profile></strong> · <a href=\"#/gallery\" data-copy=\"change\"></a></p><div class=\"columns\"><div class=\"stack\"><div class=\"panel\"><div id=\"drop-zone\"><label for=\"media-picker\" data-copy=\"picker\"></label><input id=\"media-picker\" type=\"file\" multiple accept=\"image/*,video/*\" aria-describedby=\"drop-help\"><p id=\"drop-help\" class=\"muted\" data-copy=\"drop\"></p></div><p><span data-copy=\"fileCount\"></span><strong id=\"file-count\"></strong></p><p id=\"files-empty\" data-copy=\"emptyFiles\"></p><ol id=\"file-list\" class=\"files\"></ol><small data-copy=\"muted\"></small></div><div class=\"panel\"><label for=\"headline\" data-copy=\"headline\"></label><input id=\"headline\" type=\"text\" maxlength=\"80\" data-field=\"headline\"><label for=\"cta\" data-copy=\"cta\"></label><input id=\"cta\" type=\"text\" maxlength=\"120\" data-field=\"cta\"></div><div class=\"panel\"><label class=\"check\"><input id=\"rights\" type=\"checkbox\" aria-describedby=\"rights-help rights-state\"><span data-copy=\"rights\"></span></label><p id=\"rights-help\" class=\"muted\" data-copy=\"rightsHelp\"></p><p id=\"rights-state\" role=\"status\"></p></div></div><aside class=\"panel\"><h2 data-copy=\"aiTitle\"></h2><p id=\"ai-reason\" data-copy=\"aiWarning\"></p><button disabled aria-describedby=\"ai-reason\" data-copy=\"ai\"></button><p class=\"muted\" data-copy=\"aiDiff\"></p><a href=\"#/advanced\" data-copy=\"advanced\"></a></aside></div><div class=\"actions\"><a href=\"#/gallery\" data-copy=\"gallery\"></a><a href=\"#/advanced\" data-copy=\"advanced\"></a><button id=\"to-preview\" class=\"primary\" data-copy=\"next\"></button></div></section>\n",
  "preview": "<section aria-labelledby=\"screen-title\"><h1 id=\"screen-title\" data-copy=\"previewTitle\"></h1><div class=\"columns\"><div class=\"panel\"><div class=\"stage\"><h2 data-copy=\"missing\"></h2></div><p id=\"backend-reason\" data-copy=\"backend\"></p><div class=\"actions\"><button disabled aria-describedby=\"backend-reason\" data-copy=\"render\"></button><button disabled aria-describedby=\"backend-reason\" data-copy=\"play\"></button><button disabled aria-describedby=\"backend-reason\" data-copy=\"review\"></button><button disabled aria-describedby=\"backend-reason\" data-copy=\"export\"></button></div></div><aside class=\"panel wrap\"><h2 data-copy=\"summary\"></h2><p data-profile></p><p id=\"preview-count\"></p><ol id=\"preview-files\"></ol><p id=\"preview-text\"></p><p data-copy=\"unknownDuration\"></p><p id=\"revision\"></p><p data-copy=\"unreviewed\"></p><p id=\"preview-rights\"></p></aside></div><div class=\"actions\"><a href=\"#/media\" data-copy=\"back\"></a><a href=\"#/advanced\" data-copy=\"advanced\"></a><a href=\"#/gallery\" data-copy=\"change\"></a></div></section>\n"
};
(() => {
'use strict';
const C = window.QT_COPY;
const profiles = {'product-clean':'product','service-rhythm':'service','announcement-story':'announcement'};
const defaults = {'product-clean':4,'service-rhythm':3,'announcement-story':5};
const state = {profile:null,files:[],headline:'',cta:'',rights:false,wav:null,revision:0,scene:null};
let sequence = 0;
const $ = id => document.getElementById(id);
const announce = message => { $('feedback').textContent = message; };
function copy(root = document) {
  root.querySelectorAll('[data-copy-aria]').forEach(node => { node.setAttribute('aria-label', C[node.dataset.copyAria]); });
  root.querySelectorAll('[data-copy]').forEach(node => { node.textContent = C[node.dataset.copy]; });
}
function invalidate(filesChanged = false) {
  state.revision++;
  if (filesChanged) state.rights = false;
  announce(filesChanged ? C.added : C.changed);
}
function profileText() { return state.profile ? C[profiles[state.profile]] : C.none; }
function rightsText() { return state.rights ? C.rightsRecorded : C.noRights; }
function addFiles(files) {
  const incoming = Array.from(files);
  if (!incoming.length) return;
  if (state.files.length + incoming.length > 8) { announce(C.cap); return; }
  // Name filtering only. No content access or claim of MIME/codec validation.
  if (incoming.some(f => !/\.(png|jpe?g|webp|gif|bmp|tiff?|avif|heic|mp4|mov|m4v|webm|avi|mkv)$/i.test(f.name))) {
    announce(C.invalid); return;
  }
  state.files.push(...incoming.map(f => ({id:++sequence,name:f.name,fit:'contain',focalX:50,focalY:50,timing:defaults[state.profile] || 4,origin:'unknown'})));
  invalidate(true); drawFiles();
}
function drawFiles(focusId, focusAction) {
  const list = $('file-list');
  list.replaceChildren();
  $('file-count').textContent = C.count(state.files.length);
  $('files-empty').hidden = state.files.length > 0;
  $('rights').checked = state.rights;
  $('rights').disabled = !state.files.length;
  $('rights-state').textContent = rightsText();
  state.files.forEach((file,index) => {
    const row = document.createElement('li');
    const name = document.createElement('span'); name.className='filename'; name.textContent=file.name;
    row.append(name);
    const actions = document.createElement('div'); actions.className='actions';
    ['up','down','remove'].forEach(action => {
      const button = document.createElement('button');
      button.textContent = C[action]; button.setAttribute('aria-label', C.moveLabel(C[action],file.name));
      button.disabled = action==='up' && index===0 || action==='down' && index===state.files.length-1;
      button.dataset.file = String(file.id); button.dataset.action = action;
      button.addEventListener('click',() => {
        const i = state.files.findIndex(item => item.id===file.id);
        let nextId = file.id;
        if (action==='remove') {
          state.files.splice(i,1); nextId=state.files[Math.min(i,state.files.length-1)]?.id;
        } else {
          const j=i+(action==='up'?-1:1); [state.files[i],state.files[j]]=[state.files[j],state.files[i]];
        }
        invalidate(true); drawFiles(nextId,action);
      });
      actions.append(button);
    });
    row.append(actions); list.append(row);
  });
  if (focusId) {
    const candidates=Array.from(list.querySelectorAll('button')).filter(b=>b.dataset.file===String(focusId)&&!b.disabled);
    (candidates.find(b=>b.dataset.action===focusAction)||candidates[0])?.focus();
  } else if (focusAction) $('media-picker').focus();
}
function bindMedia() {
  drawFiles();
  $('media-picker').addEventListener('change',event=>{addFiles(event.target.files);event.target.value='';});
  const drop=$('drop-zone');
  for (const event of ['dragenter','dragover']) drop.addEventListener(event,e=>{e.preventDefault();drop.classList.add('drag');});
  drop.addEventListener('dragleave',()=>drop.classList.remove('drag'));
  drop.addEventListener('drop',e=>{e.preventDefault();drop.classList.remove('drag');addFiles(e.dataTransfer.files);});
  ['headline','cta'].forEach(key=>{
    $(key).value=state[key];
    $(key).addEventListener('input',e=>{state[key]=e.target.value;invalidate();});
  });
  $('rights').addEventListener('change',e=>{state.rights=e.target.checked;invalidate();$('rights-state').textContent=rightsText();});
  $('to-preview').addEventListener('click',()=>{location.hash='/preview';});
}
function bindAdvanced() {
  const scene=$('scene');
  state.files.forEach(file=>{const option=document.createElement('option');option.value=file.id;option.textContent=file.name;scene.append(option);});
  if (!state.files.length) {const option=document.createElement('option');option.textContent=C.emptyFiles;scene.append(option);scene.disabled=true;}
  if (!state.files.some(file=>file.id===state.scene)) state.scene=state.files[0]?.id || null;
  scene.value=String(state.scene);
  function refreshScene() {
    const file=state.files.find(item=>item.id===state.scene);
    document.querySelectorAll('[data-scene-field]').forEach(input=>{
      const key=input.dataset.sceneField;
      input.disabled=!file || (['focalX','focalY'].includes(key) && file.fit!=='cover');
      input.value=file ? file[key] : '';
    });
  }
  scene.addEventListener('change',()=>{state.scene=Number(scene.value);refreshScene();});
  document.querySelectorAll('[data-scene-field]').forEach(input=>{
    input.addEventListener('change',()=>{
      const file=state.files.find(item=>item.id===state.scene);
      if (!file) return;
      if (!input.checkValidity() || input.value==='') {input.reportValidity();input.value=file[input.dataset.sceneField];return;}
      const key=input.dataset.sceneField;
      file[key]=input.type==='number'?Number(input.value):input.value;
      invalidate(key==='origin'); refreshScene();
    });
  });
  refreshScene();
  function refreshWav() {$('wav-name').textContent=state.wav || C.wavEmpty;$('clear-wav').disabled=!state.wav;}
  $('wav').addEventListener('change',e=>{
    const file=e.target.files[0];
    if (file) {
      if (!/\.wav$/i.test(file.name)) announce(C.wavInvalid);
      else {state.wav=file.name;invalidate(true);refreshWav();}
    }
    e.target.value='';
  });
  $('clear-wav').addEventListener('click',()=>{state.wav=null;invalidate(true);refreshWav();$('wav').focus();});
  refreshWav();
}
function bindPreview() {
  $('preview-count').textContent=C.count(state.files.length);
  state.files.forEach(file=>{const li=document.createElement('li');li.textContent=file.name;$('preview-files').append(li);});
  if (state.wav) {const li=document.createElement('li');li.textContent=state.wav;$('preview-files').append(li);}
  $('preview-text').textContent=C.textSummary(state.headline,state.cta);
  $('revision').textContent=C.revision+state.revision;
  $('preview-rights').textContent=rightsText();
}
function route() {
  const hash=location.hash;
  if (hash==='#screen-host') {$('screen-host').focus();return;}
  let id=hash.replace(/^#\//,'') || 'gallery';
  if (!Object.hasOwn(window.QT_SCREENS,id)) {announce(C.unknownRoute);location.hash='/gallery';return;}
  // Trusted, bundled HTML only. User names and text are always set via textContent/value.
  $('screen-host').innerHTML=window.QT_SCREENS[id];
  copy($('screen-host'));
  document.querySelectorAll('[data-profile]').forEach(node=>{node.textContent=profileText();});
  document.querySelectorAll('nav a').forEach(link=>{
    if(link.hash===`#/${id==='advanced'?'media':id}`) link.setAttribute('aria-current','step');
    else link.removeAttribute('aria-current');
  });
  if(id==='gallery') document.querySelectorAll('[data-select]').forEach(button=>{
    button.addEventListener('click',()=>{
      if(state.profile!==button.dataset.select){state.profile=button.dataset.select;invalidate();}
      location.hash='/media';
    });
  });
  if(id==='media') bindMedia();
  if(id==='advanced') bindAdvanced();
  if(id==='preview') bindPreview();
  document.title=`QT0 · ${C[id]}`;
  $('screen-host').focus();
}
copy();
$('example').addEventListener('change',()=>{
  const key=$('example').value;
  $('example-box').hidden=!key;
  $('example-message').textContent=key?C.examplesText[key]:'';
});
$('close-example').addEventListener('click',()=>{$('example').value='';$('example-box').hidden=true;$('example').focus();});
// Prevent browser navigation when a file is dropped outside the designated zone.
window.addEventListener('dragover',event=>event.preventDefault());
window.addEventListener('drop',event=>event.preventDefault());
window.addEventListener('hashchange',route);
route();
})();
