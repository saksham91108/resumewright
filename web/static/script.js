(function(){
  "use strict";

  /* ---------------- dropzone ---------------- */
  var dropzone = document.getElementById('dropzone');
  var fileInput = document.getElementById('file-input');
  var dzIcon = document.getElementById('dz-icon');
  var dzPrimary = document.getElementById('dz-primary');
  var dzSecondary = document.getElementById('dz-secondary');
  var formStatus = document.getElementById('form-status');
  var generateBtn = document.getElementById('generate-btn');
  var MAX_BYTES = 10 * 1024 * 1024;

  function resetDropzoneVisual(){
    dropzone.classList.remove('dragover','has-file','error','dz-uploading');
  }

  function showIdle(){
    resetDropzoneVisual();
    dzIcon.textContent = '↓';
    dzPrimary.textContent = 'Drop résumé here';
    dzSecondary.innerHTML = 'or <span class="dz-browse" id="dz-browse-2">browse files</span>';
    formStatus.textContent = 'no file selected';
    formStatus.classList.remove('error');
    generateBtn.disabled = true;
    var b = document.getElementById('dz-browse-2');
    if(b) b.addEventListener('click', function(e){ e.stopPropagation(); fileInput.click(); });
  }

  function showFile(file){
    resetDropzoneVisual();
    dropzone.classList.add('has-file');
    dzIcon.textContent = '✓';
    dzPrimary.textContent = 'File ready';
    var size = file.size < 1024 ? file.size + ' B' :
      file.size < 1048576 ? (file.size / 1024).toFixed(1) + ' KB' :
      (file.size / 1048576).toFixed(2) + ' MB';
    dzSecondary.innerHTML = '<span class="dz-secondary filename">' + escapeHtml(file.name) + ' — ' + size + '</span>';
    formStatus.innerHTML = '<span class="ok">✓ ready to generate</span>';
    formStatus.classList.remove('error');
    generateBtn.disabled = false;
  }

  function showError(msg){
    resetDropzoneVisual();
    dropzone.classList.add('error');
    dzIcon.textContent = '!';
    dzPrimary.textContent = msg;
    dzSecondary.innerHTML = 'try again — or <span class="dz-browse" id="dz-browse-3">browse files</span>';
    formStatus.textContent = msg;
    formStatus.classList.add('error');
    generateBtn.disabled = true;
    var b = document.getElementById('dz-browse-3');
    if(b) b.addEventListener('click', function(e){ e.stopPropagation(); fileInput.click(); });
    setTimeout(function(){ if(dropzone.classList.contains('error')) dropzone.classList.remove('error'); }, 500);
  }

  function escapeHtml(s){
    return s.replace(/[&<>"']/g, function(c){
      return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c];
    });
  }

  var ALLOWED_EXT = /\.(pdf|docx|txt)$/i;

  function validateAndSet(file){
    if(!file){ showIdle(); return; }
    if(!file.size){ showError('This file is empty. Choose another résumé.'); return; }
    if(!ALLOWED_EXT.test(file.name)){
      showError('Not a PDF, DOCX, or TXT — try again');
      return;
    }
    if(file.size > MAX_BYTES){
      showError('File over 10mb');
      return;
    }
    showFile(file);
  }

  dropzone.addEventListener('click', function(){ fileInput.click(); });
  dropzone.addEventListener('keydown', function(e){
    if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); fileInput.click(); }
  });

  ['dragenter','dragover'].forEach(function(evt){
    dropzone.addEventListener(evt, function(e){
      e.preventDefault(); e.stopPropagation();
      dropzone.classList.add('dragover');
    });
  });
  ['dragleave','drop'].forEach(function(evt){
    dropzone.addEventListener(evt, function(e){
      e.preventDefault(); e.stopPropagation();
      if(evt === 'dragleave' && e.target !== dropzone) return;
      dropzone.classList.remove('dragover');
    });
  });
  dropzone.addEventListener('drop', function(e){
    var files = e.dataTransfer.files;
    if(files && files.length){
      fileInput.files = files;
      validateAndSet(files[0]);
    }
  });
  fileInput.addEventListener('change', function(){
    validateAndSet(fileInput.files[0]);
  });

  showIdle();

  /* ---------------- template picker ---------------- */
  var cards = Array.prototype.slice.call(document.querySelectorAll('.tmpl-card'));
  var templateInput = document.getElementById('template-input');

  var preview = document.getElementById('template-preview');
  var openPreview = document.getElementById('show-preview');
  var frame = preview.querySelector('iframe');
  openPreview.addEventListener('click', function(){
    document.getElementById('preview-title').textContent =
      document.querySelector('.tmpl-card.selected .tmpl-name').textContent + ' · Sample portfolio';
    frame.src = '/preview/' + templateInput.value;
    preview.showModal();
  });
  document.getElementById('close-preview').addEventListener('click', function(){ preview.close(); });
  preview.addEventListener('close', function(){ frame.removeAttribute('src'); });

  function selectCard(card){
    cards.forEach(function(c){
      c.classList.remove('selected');
      c.setAttribute('aria-checked','false');
    });
    card.classList.add('selected');
    card.setAttribute('aria-checked','true');
    templateInput.value = card.getAttribute('data-value');
    openPreview.textContent = 'Preview ' + card.querySelector('.tmpl-name').textContent + ' ↗';
  }

  cards.forEach(function(card){
    card.addEventListener('click', function(){ selectCard(card); });
    card.addEventListener('keydown', function(e){
      if(e.key === 'Enter' || e.key === ' '){ e.preventDefault(); selectCard(card); }
    });
  });

  document.getElementById('generate-form').addEventListener('submit', function(){
    generateBtn.disabled = true;
    formStatus.textContent = 'Reading your résumé…';
  });
  window.addEventListener('pageshow', function(event){
    if(event.persisted) validateAndSet(fileInput.files[0]);
  });
})();
