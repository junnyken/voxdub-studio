'use strict';
// Trusted local bundle only. No persistence, network, providers or executable imports.
(() => {
  const steps = ['source', 'extraction', 'correction', 'brief', 'script', 'template'];
  const titles = ['Nguồn và quyền', 'Trích nội dung', 'Sửa bằng chứng', 'Brief và căn cứ', 'Kịch bản và rà', 'Template'];
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const scenarios = {
    normal: 'Các thao tác dưới đây chỉ có hiệu lực trong mockup.',
    missing: 'Thiếu dữ liệu. Quay lại nguồn hoặc bổ sung các ô trống; không có kết quả để xác nhận.',
    loading: 'Đang chờ mô phỏng. Chọn Kết thúc tại bước 2 hoặc Hủy; không có engine đang chạy.',
    partial: 'Chỉ có mẫu lời nói; chữ trên hình còn thiếu. Thử lại ở bước 2 để xem mẫu đủ hai loại.',
    engine_missing: 'Chưa có bộ đọc ASR/OCR cục bộ. Sản phẩm thật cần mở Thư viện/Cài đặt; tại đây chọn Bình thường rồi thử lại mô phỏng.',
    cancelled: 'Đã hủy. Giữ các sửa tay đã có; thử lại ở bước 2 tạo lượt mới.',
    timedout: 'Lượt đọc đã quá thời gian (tình huống mẫu). Thử lại ở bước 2; không tự nhận phần thiếu là hoàn tất.',
    error: 'Không đọc được nguồn (tình huống mẫu). Chọn lại nguồn ở bước 1 hoặc chọn Bình thường rồi thử lại.',
    unsupported: 'Định dạng không hỗ trợ (tình huống mẫu). Trở lại bước 1 chọn MP4 phát được trên trình duyệt.',
    permission: 'Chưa khai phạm vi quyền. Trở lại bước 1 bổ sung, rồi chọn Bình thường để tiếp tục.',
    stale: 'Phiên bản đã đổi. Xác nhận cũ hết hiệu lực; rà lại bằng chứng, kịch bản và mapping.'
  };
  const fresh = () => ({revision:1, scenario:'normal', job:'idle', attempt:0, fields:{template:'product'}, source:null, media:'', records:[], proofs:[], lines:[], approval:null, preview:null, previewReview:null, history:[], tab:'ASR', message:''});
  const counts = text => Array.from(text).length;
  const caps = s => s.fields.template === 'steps' ? [160,160,160] : [80,120];
  function lexical(s) {
    const words = text => text.toLocaleLowerCase('vi').match(/[\p{L}\p{N}]+/gu) || [];
    const script = words(s.lines.map(l => l.text).join(' '));
    // Compare ALL available originals and corrections, including unreviewed records.
    const sources = [...s.records.flatMap(r => [words(r.original), words(r.text)]), words(s.records.map(r => r.original).join(' ')), words(s.records.map(r => r.text).join(' '))];
    const match = n => script.some((_, i) => i+n <= script.length && sources.some(w => w.some((__, j) => j+n <= w.length && script.slice(i,i+n).join(' ') === w.slice(j,j+n).join(' '))));
    return match(8) ? 'block' : match(3) ? 'warning' : 'unknown';
  }
  function reviewErrors(s) {
    const f = s.fields, errors = [];
    if (!s.media || !f.rights || !f.owner?.trim() || !f.scope?.trim()) errors.push('Bổ sung video phát được và khai quyền tại bước 1.');
    if (!s.records.length || !s.lines.length) errors.push('Cần bằng chứng mẫu và ít nhất một dòng kịch bản.');
    if (!f.brand?.trim() || !f.goal?.trim() || !f.claimsDeclared) errors.push('Bổ sung brief và chủ động xác nhận danh sách khẳng định ở bước 4.');
    if (f.facts?.trim() && (!s.proofs.length || !f.proofScope?.trim() || !f.proofOwner?.trim() || !f.proofDeclared)) errors.push('Khẳng định có căn cứ còn thiếu tài liệu, phạm vi hoặc người khai tại bước 4.');
    if (s.records.some(r => r.text !== r.original && r.review?.revision !== r.revision)) errors.push('Đoạn đã sửa cần xác nhận riêng tại bước 3.');
    s.lines.forEach((l,i) => {
      const r = s.records.find(r => r.id === l.ref);
      if (!l.text.trim() || !r || r.review?.revision !== r.revision) errors.push(`Dòng ${i+1}: cần nội dung và tham chiếu đã rà đúng phiên bản ở bước 3.`);
    });
    if (lexical(s) === 'block') errors.push('Trùng từ 8 từ liên tiếp trong mẫu nguồn: sửa bản nháp ở bước 5.');
    if (!['normal','partial'].includes(s.scenario)) errors.push('Tình huống hiện tại chưa sẵn sàng: xử lý thông báo rồi chọn Bình thường.');
    return errors;
  }
  function mappingErrors(s) {
    const errors = reviewErrors(s), limits = caps(s);
    if (s.approval?.revision !== s.revision) errors.push('Kịch bản chưa được rà đúng phiên bản.');
    const used = new Set();
    s.lines.forEach((l,i) => {
      if (!Number.isInteger(l.slot) || l.slot < 0 || l.slot >= limits.length) errors.push(`Dòng ${i+1}: chọn một ô hợp lệ.`);
      else if (used.has(l.slot)) errors.push(`Ô ${l.slot+1} đang nhận nhiều dòng. Chọn ô khác hoặc sửa nháp.`);
      else used.add(l.slot);
      if (counts(l.text) > limits[l.slot]) errors.push(`Dòng ${i+1}: ${counts(l.text)} ký tự vượt ${limits[l.slot]} ký tự ở ô ${l.slot+1}. Không cắt nội dung.`);
    });
    return errors;
  }
  if (document.body.hasAttribute('data-shell')) {
    let state = fresh(), current = 'source', file = null, readGeneration = 0;
    const frame = $('viewer');
    function send() { frame.contentWindow.postMessage({kind:'snapshot', state}, '*'); }
    function touch(evidence = false) {
      state.revision++; state.approval = null; state.preview = null; state.previewReview = null;
      if (evidence) state.records.forEach(r => { r.review = null; });
    }
    function navigate(id) {
      if (!steps.includes(id)) return;
      current = id; frame.src = `screens/${id}.html`; location.hash = id;
      document.querySelectorAll('[data-step]').forEach(b => b.setAttribute('aria-current', b.dataset.step === id ? 'step' : 'false'));
    }
    $('nav').innerHTML = steps.map((id,i) => `<button data-step="${id}">${i+1}. ${titles[i]}</button>`).join('') + '<p>Bố cục gốc · không có dịch vụ từ xa</p>';
    $('nav').onclick = e => { if (e.target.dataset.step) navigate(e.target.dataset.step); };
    $('scenario').onchange = e => {
      state.scenario = e.target.value; state.message = ''; touch(state.scenario === 'stale');
      if (state.scenario === 'permission') { state.fields.rights = false; state.media = ''; readGeneration++; }
      send();
    };
    $('clear').onclick = () => { readGeneration++; file = null; state = fresh(); $('scenario').value = 'normal'; navigate('source'); };
    window.addEventListener('hashchange', () => { const id = location.hash.slice(1); if (id !== current && steps.includes(id)) navigate(id); });
    window.addEventListener('message', e => {
      if (e.source !== frame.contentWindow || !e.data || e.data.kind !== 'action') return;
      const {action, value, id} = e.data;
      state.message = '';
      if (action === 'hello') { send(); return; }
      if (action === 'go') { navigate(value); return; }
      if (action === 'field' && typeof id === 'string' && /^[a-zA-Z]+$/.test(id)) {
        state.fields[id] = value; touch();
        if (['owner','scope','rights'].includes(id)) { state.media = ''; readGeneration++; state.records.forEach(r => { r.review = null; }); }
      } else if (action === 'file') {
        readGeneration++; file = value; state.media = ''; state.source = null; state.records = []; state.lines = []; state.fields.rights = false; touch();
        if (!file || file.size > 25*1024*1024 || !/\.mp4$/i.test(file.name) || (file.type && file.type !== 'video/mp4')) {
          file = null; state.message = 'Chọn MP4 tối đa 25 MiB. Tệp chưa được đọc; không dựa vào đuôi để xác nhận media hợp lệ.';
        } else state.source = {name:file.name, size:file.size};
      } else if (action === 'prepare') {
        const f = state.fields;
        if (!file || !f.rights || !f.owner?.trim() || !f.scope?.trim() || state.scenario === 'permission') state.message = 'Chọn nguồn, ghi người khai/phạm vi và chủ động khai quyền trước khi đọc.';
        else {
          const generation = ++readGeneration, reader = new FileReader();
          state.message = 'Đang đọc video vào RAM để phát cục bộ; không trích nội dung.';
          reader.onload = () => { if (generation !== readGeneration) return; state.media = reader.result; state.message = 'Đã đọc cục bộ; trình phát còn phải kiểm tra khả năng giải mã.'; send(); };
          reader.onerror = () => { if (generation !== readGeneration) return; state.message = 'Không đọc được tệp. Chọn lại video ở bước 1.'; send(); };
          reader.readAsDataURL(file);
        }
      } else if (action === 'mediaError') {
        state.media = ''; touch(true); state.message = 'Trình duyệt không phát được video. Chọn MP4 khác ở bước 1; mockup không xác nhận codec.';
      } else if (action === 'start' || action === 'retry') {
        if (!state.media || !state.fields.rights) state.message = 'Trở lại bước 1 khai quyền và đọc video phát được trước.';
        else if (!['normal','partial','loading'].includes(state.scenario)) state.message = 'Xử lý tình huống đang chọn, sau đó chọn Bình thường để thử lại.';
        else { state.attempt++; state.job = 'extracting'; touch(); state.message = 'Lượt mô phỏng đã mở. Tự bấm kết thúc hoặc hủy; không có tiến độ hay engine thật.'; }
      } else if (action === 'cancel') { state.job = 'cancelled'; touch(); state.message = 'Đã hủy mô phỏng; sửa tay giữ nguyên. Có thể thử lượt mới.';
      } else if (action === 'finish') {
        if (state.job !== 'extracting' || !state.media || !state.fields.rights) state.message = 'Cần bắt đầu một lượt mô phỏng có nguồn/quyền hợp lệ trước.';
        else if (!['normal','partial','loading'].includes(state.scenario)) state.message = 'Lượt đang bị chặn bởi tình huống đã chọn. Hủy hoặc chọn Bình thường rồi thử lại.';
        else {
          const samples = [{id:'ASR-1', type:'ASR', start:0, original:'Đây là lời nói mẫu để thử thao tác rà.'}, {id:'OCR-1', type:'OCR', start:5, original:'Dòng chữ minh họa trên hình.'}];
          for (const sample of samples.slice(0, state.scenario === 'partial' ? 1 : 2)) {
            const old = state.records.find(r => r.id === sample.id);
            if (old) { old.candidate = sample.original; old.review = null; }
            else state.records.push({...sample, text:sample.original, revision:1, review:null});
          }
          state.job = state.scenario === 'partial' ? 'partial' : 'extracted'; touch();
          state.message = 'Đã tạo mẫu minh họa, tất cả chưa rà. Bản gốc không đến từ video; không có ASR/OCR thật.';
        }
      } else if (action === 'tab') state.tab = value;
      else if (action === 'record') {
        const r = state.records.find(r => r.id === id);
        if (r) { r.text = String(value); r.revision++; r.review = null; touch(); }
      } else if (action === 'undo') {
        const r = state.records.find(r => r.id === id);
        if (r) { r.text = r.original; r.revision++; r.review = null; touch(); }
      } else if (action === 'confirm') {
        const r = state.records.find(r => r.id === id), f = state.fields;
        if (!r || !r.text.trim() || !f.reviewer?.trim() || !f.reviewNote?.trim() || !['normal','partial'].includes(state.scenario)) state.message = 'Ghi người rà, nội dung đối chiếu và xử lý trạng thái trước khi xác nhận riêng đoạn này.';
        else {
          touch(); r.review = {revision:r.revision, reviewer:f.reviewer, note:f.reviewNote, at:new Date().toISOString()};
          state.history.push({id:r.id, ...r.review}); state.message = `Đã ghi thao tác rà mẫu ${r.id} · r${r.revision}; các đoạn khác không được xác nhận thay.`;
        }
      } else if (action === 'proofs') { state.proofs = value; touch(); }
      else if (action === 'draft') {
        const f = state.fields;
        if (!f.brand?.trim() || !f.goal?.trim()) state.message = 'Điền thương hiệu và mục tiêu ở bước 4 trước khi gợi ý.';
        else { state.lines = [f.brand, f.goal, ...(f.facts?.trim() ? [f.facts] : [])].map((text,i) => ({id:`L${i+1}`, text, role:['Mở đầu','Nội dung','Lời mời'][i], ref:'', slot:i})); touch(); state.message = 'Bản nháp mô phỏng mới thay bản trước. Chưa rà; tự sửa vai trò/lời mời và chọn căn cứ từng dòng.'; }
      } else if (action === 'line') {
        const l = state.lines.find(l => l.id === id);
        if (l && ['text','role','ref','slot'].includes(value.key)) {
          l[value.key] = value.value;
          if (value.key === 'slot') { state.preview = null; state.previewReview = null; }
          else touch();
        }
      } else if (action === 'review') {
        const errors = reviewErrors(state), f = state.fields;
        if (!f.scriptReviewer?.trim() || !f.scriptNote?.trim()) errors.push('Ghi người rà và ghi chú cho đúng bản nháp.');
        if (errors.length) state.message = errors.join('\n');
        else { state.approval = {revision:state.revision, reviewer:f.scriptReviewer, note:f.scriptNote, at:new Date().toISOString()}; state.message = 'Đã ghi thao tác rà bản nháp mẫu. Căn cứ và quyền vẫn chỉ là khai báo, chưa xác minh.'; }
      } else if (action === 'preflight') {
        const errors = mappingErrors(state);
        if (errors.length) state.message = errors.join('\n');
        else { state.preview = JSON.stringify([state.revision,state.fields.template,state.lines]); state.previewReview = null; state.message = 'Mapping mẫu đủ dòng và không vượt giới hạn ký tự đề xuất. Chưa kiểm media/timing/font thực.'; }
      } else if (action === 'previewReview') {
        if (!state.preview || mappingErrors(state).length) state.message = 'Kiểm tra lại mapping mẫu trước khi ghi nhận đã xem.';
        else { state.previewReview = state.preview; state.message = 'Đã ghi đã xem sơ đồ mẫu đúng phiên bản; chưa phải duyệt render, export hay release.'; }
      } else if (action === 'export') state.message = 'Mockup không render/xuất. Cần BA duyệt, triển khai native, preflight media và kiểm tra preview thật trước bước xuất trong Studio.';
      else if (action === 'save') state.message = 'Nháp đang giữ trong RAM phiên này. Không có tệp lưu; đóng hoặc tải lại shell sẽ mất.';
      send();
    });
    navigate(steps.includes(location.hash.slice(1)) ? location.hash.slice(1) : 'source');
    return;
  }
  // Every screen shares this renderer and talks only to its owning shell.
  if (window.parent === window) {
    document.querySelector('main').innerHTML = '<h1>Mở từ khung hướng dẫn</h1><p>Dữ liệu phiên nằm trong shell.</p><a href="../index.html">Mở sáu bước mockup</a>'; return;
  }
  const act = (action, value, id) => parent.postMessage({kind:'action', action, value, id}, '*');
  let state, media = '';
  function fill(id, text) { if ($(id)) $(id).textContent = text; }
  function show(s) {
    state = s;
    const focused = document.activeElement?.id, selection = document.activeElement?.selectionStart;
    fill('feedback', `[ĐỀ XUẤT — chờ BA duyệt] · Phiên bản ${s.revision}\n${scenarios[s.scenario]}${s.message ? '\n'+s.message : ''}`);
    document.querySelectorAll('[data-field]').forEach(el => {
      if (el.type === 'checkbox') el.checked = !!s.fields[el.id]; else el.value = s.fields[el.id] ?? (el.tagName === 'SELECT' ? el.options[0].value : '');
    });
    fill('sourceInfo', s.source ? `${s.source.name} · ${s.source.size.toLocaleString('vi-VN')} byte · thời lượng xem trong trình phát, chưa probe native` : 'Chưa chọn video; thời lượng chưa biết.');
    const player = $('player');
    if (player && media !== s.media) { media = s.media; if (media) player.src = media; else { player.removeAttribute('src'); player.load(); } }
    if (player) player.onerror = () => { if (media) { media = ''; act('mediaError'); } };
    fill('job', `Lượt ${s.attempt} · ${s.job} · ${s.records.length} đoạn mẫu trong RAM. Không có engine hay bộ đếm tiến độ thực.`);
    if ($('records')) {
      document.querySelectorAll('[data-tab]').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.tab === s.tab)));
      const records = s.records.filter(r => r.type === s.tab);
      $('records').innerHTML = records.length ? records.map(r => `<article class="record"><h2>${esc(r.id)} · r${r.revision}</h2><button data-seek="${r.start}">${r.start === 0 ? '00:00' : '00:05'} · mốc minh họa</button><p>Bản gốc mẫu (giữ nguyên):</p><p>${esc(r.original)}</p><label for="edit-${r.id}">Bản bạn sửa</label><textarea id="edit-${r.id}" data-record="${r.id}">${esc(r.text)}</textarea><p>Đối chiếu toàn đoạn · gốc → sửa:</p><del>${esc(r.original)}</del><br><ins>${esc(r.text)}</ins>${r.candidate ? `<p>Lượt mới đề xuất: ${esc(r.candidate)} · sửa tay hiện tại được giữ, không tự gộp.</p>` : ''}<p>${r.review ? `Đã ghi rà mẫu r${r.review.revision} · ${esc(r.review.reviewer)} · ${esc(r.review.at)} · ${esc(r.review.note)}` : 'Chưa rà / xác nhận trước đã hết hiệu lực'}</p><button data-undo="${r.id}">Hoàn về bản gốc · tạo revision mới</button><button data-confirm="${r.id}">Tôi đã đối chiếu riêng ${r.id} r${r.revision} · ghi rà mẫu</button></article>`).join('') : '<p>Chưa có đoạn loại này. Quay lại bước 2 để hoàn tất lượt mô phỏng; không coi phần thiếu là đã rà.</p>';
    }
    if ($('proofList')) $('proofList').innerHTML = s.proofs.map((p,i) => `<p class="chip">P${i+1} · ${esc(p.name)} · ${p.size} byte · ${esc(p.type || 'chưa rõ loại')} · chưa xác minh</p>`).join('') || '<p>Chưa gắn tài liệu.</p>';
    if ($('lines')) $('lines').innerHTML = s.lines.map(l => `<section class="card"><h2>${esc(l.id)}</h2><label for="text-${l.id}">Lời kịch bản</label><textarea id="text-${l.id}" data-line="${l.id}" data-key="text">${esc(l.text)}</textarea><label for="role-${l.id}">Vai trò dòng</label><input id="role-${l.id}" data-line="${l.id}" data-key="role" value="${esc(l.role)}"><label for="ref-${l.id}">Tham chiếu cụ thể</label><select id="ref-${l.id}" data-line="${l.id}" data-key="ref"><option value="">Chọn đoạn làm căn cứ</option>${s.records.map(r => `<option value="${r.id}" ${l.ref === r.id ? 'selected' : ''}>${r.id} r${r.revision} · ${r.review ? 'đã rà mẫu' : 'chưa rà'}</option>`).join('')}</select><p class="chip">${esc(l.ref || 'Chưa gắn tham chiếu')} · khẳng định/thông tin: ${esc(s.fields.facts || 'danh sách chưa có dòng')}</p></section>`).join('') || '<p>Chưa có kịch bản. Viết brief rồi chọn Đề xuất bản nháp mô phỏng.</p>';
    const lex = lexical(s);
    fill('checks', `Trùng chữ tham khảo: ${lex === 'block' ? 'CHẶN · có cụm từ 8 từ liên tiếp' : lex === 'warning' ? 'CẢNH BÁO · có cụm từ 3 từ liên tiếp' : 'Chưa thấy cụm theo phép so mẫu; không kết luận không sao chép'}. So toàn bộ bản gốc và bản sửa, kể cả chưa rà. Coverage video thực: chưa biết.\nSự thật/căn cứ: chưa xác minh; tài liệu chỉ được người dùng khai.\nQuyền: ${s.fields.rights ? 'người dùng đã khai phạm vi đọc nguồn' : 'chưa khai'}; chưa có kết luận pháp lý.\n${reviewErrors(s).join('\n')}`);
    fill('approval', s.approval ? `Rà mẫu phiên bản ${s.approval.revision} bởi ${s.approval.reviewer} · ${s.approval.at}` : 'Chưa rà phiên bản hiện tại; mọi thay đổi nội dung/căn cứ làm hết hiệu lực xác nhận.');
    fill('advanced', JSON.stringify({simulation:true, revision:s.revision, lines:s.lines, history:s.history}, null, 2));
    if ($('mapping')) $('mapping').innerHTML = s.lines.map(l => `<div class="record"><p>${esc(l.id)} · ${esc(l.text)} · ${counts(l.text)} ký tự</p><label for="slot-${l.id}">Ô nhận toàn bộ ${l.id}</label><select id="slot-${l.id}" data-line="${l.id}" data-key="slot"><option value="-1">Chọn ô</option>${caps(s).map((cap,i) => `<option value="${i}" ${l.slot === i ? 'selected' : ''}>Ô ${i+1} · ${cap} ký tự</option>`).join('')}</select></div>`).join('') || '<p>Chưa có dòng. Quay lại bước 5 để tạo/sửa nháp.</p>';
    fill('fit', mappingErrors(s).join('\n') || 'Mapping mẫu đủ dòng, chưa kiểm media/timing/font. Chọn Kiểm tra mapping để dựng sơ đồ.');
    if ($('preview')) $('preview').innerHTML = s.preview ? '<h2>Sơ đồ chữ minh họa · không phải render</h2>' + s.lines.map(l => `<p class="card">Ô ${l.slot+1} · ${esc(l.text)}</p>`).join('') : '<p>Chưa có sơ đồ hiện hành; mapping đã đổi cần kiểm tra lại.</p>';
    fill('previewStatus', s.previewReview ? 'Đã ghi đã xem sơ đồ mẫu. BA chưa duyệt; không có export thật.' : 'Chưa ghi đã xem sơ đồ phiên bản này.');
    if (focused && $(focused)) { $(focused).focus(); if (typeof selection === 'number' && $(focused).setSelectionRange) { try { $(focused).setSelectionRange(selection, selection); } catch (_) { /* select/input type without text range */ } } }
    if (s.message && $('feedback')) $('feedback').focus();
  }
  window.addEventListener('message', e => { if (e.source === parent && e.data?.kind === 'snapshot') show(e.data.state); });
  document.addEventListener('change', e => {
    const el = e.target;
    if (el.dataset.field) act('field', el.type === 'checkbox' ? el.checked : el.value, el.id);
    else if (el.id === 'media') act('file', el.files[0] || null);
    else if (el.id === 'proof') {
      if (el.files.length > 20) { fill('feedback','Chọn tối đa 20 tài liệu; chỉ giữ metadata, không đọc nội dung.'); $('feedback').focus(); el.value = ''; return; }
      act('proofs', Array.from(el.files, f => ({name:f.name, size:f.size, type:f.type})));
    } else if (el.dataset.record) act('record', el.value, el.dataset.record);
    else if (el.dataset.line) act('line', {key:el.dataset.key, value:el.dataset.key === 'slot' ? Number(el.value) : el.value}, el.dataset.line);
  });
  document.addEventListener('click', e => {
    const el = e.target.closest('button'); if (!el) return;
    if (el.dataset.go) act('go', el.dataset.go);
    else if (el.dataset.action) act(el.dataset.action);
    else if (el.dataset.tab) act('tab', el.dataset.tab);
    else if (el.dataset.undo) act('undo', null, el.dataset.undo);
    else if (el.dataset.confirm) act('confirm', null, el.dataset.confirm);
    else if (el.dataset.seek !== undefined) {
      const p = $('player'), time = Number(el.dataset.seek);
      if (!p?.src || !Number.isFinite(p.duration) || time > p.duration) { fill('feedback','Không tua được mốc mẫu này. Trở lại bước 1 đọc video phát được hoặc chọn mốc trong thời lượng.'); $('feedback').focus(); }
      else { p.currentTime = time; p.focus(); }
    }
  });
  document.querySelector('h1')?.focus(); act('hello');
})();
