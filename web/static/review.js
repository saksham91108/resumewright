(() => {
  'use strict';
  const byId = id => document.getElementById(id);
  const draft = JSON.parse(byId('draft').textContent);
  const groups = {
    projects: {title: 'Project', description: 'Description', technologies: 'Technologies, comma-separated'},
    experience: {title: 'Role', company: 'Company', duration: 'Dates', description: 'Description'},
    education: {degree: 'Qualification', institution: 'Institution', years: 'Years'}
  };
  const contacts = {email: 'Email', phone: 'Phone', github: 'GitHub', linkedin: 'LinkedIn'};
  const split = (s, sep) => s.split(sep).map(v => v.trim()).filter(Boolean);
  const title = s => s.charAt(0).toUpperCase() + s.slice(1);

  function add(parent, tag, text = '') {
    const element = document.createElement(tag);
    element.textContent = text;
    parent.append(element);
    return element;
  }

  function button(parent, text, onClick) {
    const el = add(parent, 'button', text);
    el.type = 'button';
    el.className = 'preview-button';
    el.addEventListener('click', onClick);
    return el;
  }

  function entry(group, data = {}) {
    const row = add(byId(group), 'article');
    for (const [key, label] of Object.entries(groups[group])) {
      const field = add(add(row, 'label', label), key === 'description' ? 'textarea' : 'input');
      field.dataset.key = key;
      field.value = Array.isArray(data[key]) ? data[key].join(', ') : data[key] || '';
    }
    button(row, 'Remove entry', () => row.remove());
    return row;
  }

  for (const key of ['name', 'headline', 'summary']) byId(key).value = draft[key];
  byId('skills').value = draft.skills.join(', ');
  byId('achievements').value = draft.achievements.join('\n');
  for (const [key, label] of Object.entries(contacts)) {
    const block = add(byId('contact'), 'div');
    const field = add(add(block, 'label', label), 'input');
    field.value = draft.contact[key];
    field.id = key;
    const choice = add(block, 'label', 'Include ' + label);
    choice.className = 'choice';
    const check = add(choice, 'input');
    check.type = 'checkbox';
    check.id = 'include-' + key;
  }
  for (const group of Object.keys(groups)) {
    const section = add(byId('groups'), 'section');
    add(section, 'h2', title(group));
    add(section, 'div').id = group;
    draft[group].forEach(item => entry(group, item));
    button(section, '+ Add entry', () => entry(group).querySelector('input').focus());
  }

  function readProfile() {
    const profile = {contact: {}};
    for (const key of Object.keys(contacts)) {
      if (byId('include-' + key).checked) profile.contact[key] = byId(key).value.trim();
    }
    for (const key of ['name', 'headline', 'summary']) profile[key] = byId(key).value.trim();
    profile.skills = split(byId('skills').value, /[,;\n]/);
    profile.achievements = split(byId('achievements').value, /\n/);
    for (const group of Object.keys(groups)) {
      profile[group] = Array.from(byId(group).children, row => {
        const item = {};
        for (const field of row.querySelectorAll('[data-key]')) {
          const key = field.dataset.key;
          item[key] = key === 'technologies' ? split(field.value, /[,;\n]/) : field.value.trim();
        }
        return item;
      });
    }
    return profile;
  }

  function gaps() {
    const data = readProfile();
    const missing = ['name', 'headline', 'summary', 'skills', ...Object.keys(groups)]
      .filter(key => !data[key].length);
    for (const [group, fields] of Object.entries(groups)) {
      const primary = Object.keys(fields)[0];
      data[group].forEach((row, i) => {
        if (!row[primary]) missing.push(group + ' ' + (i + 1) + ' ' + primary);
      });
    }
    byId('gaps').textContent = missing.length
      ? 'Check these empty fields or sections: ' + missing.join(', ') + '. Only a display name is required.'
      : 'Check dates, descriptions and project details against the original.';
  }
  gaps();
  byId('editor').addEventListener('input', gaps);
  byId('groups').addEventListener('click', gaps);

  function showSuggestions(content) {
    const box = byId('suggestions');
    box.replaceChildren();
    for (const [key, value] of Object.entries(content)) {
      if (!value.length) continue;
      const records = groups[key] ? value : [value];
      for (const record of records) {
        const card = add(box, 'article');
        add(card, 'strong', title(key));
        const text = groups[key] ? Object.values(record).filter(Boolean).join('\n') :
          Array.isArray(record) ? record.join(key === 'skills' ? ', ' : '\n') : record;
        add(card, 'pre', text);
        button(card, groups[key] ? 'Add entry' : 'Use suggestion', () => {
          if (groups[key]) {
            entry(key, record);
          } else if (Array.isArray(record)) {
            const combined = new Set([...readProfile()[key], ...record]);
            byId(key).value = [...combined].join(key === 'skills' ? ', ' : '\n');
          } else {
            if (byId(key).value && !window.confirm('Replace the current ' + key + '?')) return;
            byId(key).value = text;
          }
          card.remove();
          gaps();
        });
      }
    }
  }

  async function post(path, data, signal) {
    const response = await fetch(path, {
      method: 'POST', signal, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(data)
    });
    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || 'Request failed. Your draft is still here.');
    }
    return response;
  }

  function askAI(excerpt, providers, primary, signal) {
    return post('/suggest', {
      excerpt, providers, primary, consent: true, ticket: byId('ticket').value
    }, signal);
  }

  function applySections(content) {
    const changed = [];
    for (const key of ['headline', 'summary', 'skills', 'achievements', ...Object.keys(groups)]) {
      const value = content[key];
      if (!value?.length) continue;
      if (groups[key]) {
        byId(key).replaceChildren();
        value.forEach(item => entry(key, item));
      } else {
        byId(key).value = Array.isArray(value) ? value.join(key === 'skills' ? ', ' : '\n') : value;
      }
      changed.push(key);
    }
    gaps();
    return changed;
  }

  const choice = byId('parse-choice');
  if (choice && typeof choice.showModal === 'function') {
    const run = byId('use-groq');
    const status = byId('draft-status');
    const progress = byId('parse-progress');
    const text = byId('primary-text');
    let controller;
    let replaced = [];
    byId('use-local').onclick = () => choice.close();
    choice.addEventListener('close', () => controller?.abort());
    run.onclick = async () => {
      const excerpt = text.value.trim();
      if (!excerpt) {
        progress.textContent = 'Add text to share or continue locally.';
        text.focus();
        return;
      }
      run.disabled = true;
      text.readOnly = true;
      byId('excerpt').value = excerpt;
      progress.textContent = 'Groq is preparing your draft. You can still continue locally.';
      controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 25000);
      try {
        const response = await askAI(excerpt, ['groq'], true, controller.signal);
        const data = await response.json();
        if (!choice.open) return;
        if (data.provider === 'groq') replaced = applySections(data.content);
        if (replaced.length) {
          status.textContent = 'Groq prepared ' + replaced.join(', ') +
            '. Other sections use local results. Check the details before downloading.';
          byId('restore').hidden = false;
        } else {
          status.textContent = 'No verified Groq fields were available. Your local draft is ready.';
        }
      } catch (error) {
        if (choice.open) status.textContent = 'Groq was unavailable. Your local draft is ready.';
      } finally {
        clearTimeout(timer);
        if (choice.open) choice.close();
      }
    };
    byId('restore').onclick = () => {
      if (!window.confirm('Replace your edits in ' + replaced.join(', ') + ' with the original local values?')) return;
      for (const key of replaced) {
        if (groups[key]) byId(key).replaceChildren();
        else byId(key).value = '';
      }
      applySections(Object.fromEntries(replaced.map(key => [key, draft[key]])));
      byId('restore').hidden = true;
      status.textContent = 'Local sections restored.';
    };
    choice.showModal();
  }

  byId('assist')?.addEventListener('click', async () => {
    const notice = byId('notice');
    const providers = [...document.querySelectorAll('[name=provider]:checked')].map(el => el.value);
    const excerpt = byId('excerpt').value.trim();
    if (!providers.length || !excerpt) {
      notice.textContent = 'Enter an excerpt and choose at least one provider.';
      return;
    }
    byId('assist').disabled = true;
    notice.textContent = 'Looking for suggestions. You can keep editing.';
    byId('suggestions').replaceChildren();
    try {
      const response = await askAI(excerpt, providers, false);
      const data = await response.json();
      notice.textContent = data.provider ? 'Suggestions from ' + title(data.provider) +
        '. Only add missing details. Check each suggestion against the source.' :
        'No usable suggestions. Continue with your local draft.';
      showSuggestions(data.content);
    } catch (e) {
      notice.textContent = e.message;
    } finally {
      byId('assist').disabled = false;
    }
  });

  const modal = byId('template-preview');
  modal.querySelector('button').onclick = () => modal.close();
  byId('editor').addEventListener('submit', async event => {
    event.preventDefault();
    const action = event.submitter?.value || 'render';
    const status = byId('status');
    status.textContent = 'Preparing portfolio…';
    try {
      const result = await post('/' + action, {template: byId('theme').value, profile: readProfile()});
      if (action === 'render') {
        modal.querySelector('iframe').srcdoc = await result.text();
        modal.showModal();
        status.textContent = '';
      } else {
        const link = document.createElement('a');
        link.href = URL.createObjectURL(await result.blob());
        link.download = 'portfolio.zip';
        link.click();
        setTimeout(() => URL.revokeObjectURL(link.href), 30000);
        status.textContent = 'ZIP ready. Keep portfolio.html and style.css together.';
      }
    } catch (e) {
      status.textContent = e.message;
    }
  });
})();
