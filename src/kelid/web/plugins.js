// The browser handles presentation only. The local API validates every operation.
import { getLanguage } from './i18n.js';
const $ = id => document.getElementById(id);
const operations = {
  encode: 'کدگذاری', decode: 'بازگردانی', inspect: 'بررسی', apply: 'تبدیل', count: 'شمارش',
};
const labels = {
  install: 'نصب', enable: 'فعال‌سازی', disable: 'غیرفعال‌سازی', remove: 'حذف',
  run: 'اجرا', edit: 'ویرایش', export: 'خروجی',
};
const messages = {
  install: 'نصب شد. برای اجرا، افزونه را فعال کنید.', enable: 'افزونه فعال شد.',
  disable: 'افزونه غیرفعال شد.', remove: 'افزونه از این حساب حذف شد.',
  'disable-all': 'همهٔ افزونه‌های حساب غیرفعال شدند.',
  'install-local': 'افزونهٔ شخصی نصب شد.', update: 'نسخهٔ جدید نصب شد. برای اجرا دوباره فعال کنید.',
};

export function createPluginPanel({api, searchKey, clearFile, errorText, askConfirm, element, faNumber, fileToBase64, saveBlob, toast}) {
  const list = $('plugin-list');
  const editor = $('plugin-editor'), review = $('plugin-review'), runner = $('plugin-runner');
  const warning = review.querySelector('.warning-box');
  let view = null, catalog = [], config, draft, selected, lastResult = null;
  let inputVersion = 0;
  const request = (action, data = {}) => api('/api/plugins/' + action, data, view.session);
  const describeSteps = steps => steps.map(step => config.steps[step]).join(' ← ');
  const permitted = plugin => plugin.operations.filter(op => plugin.grants.includes(config.permissions[op].id));

  async function perform(control, errorId, task) {
    const current = view;
    if (!current || control.disabled) return;
    $(errorId).textContent = '';
    control.disabled = true;
    try {
      await task(current);
    } catch (error) {
      if (current === view) $(errorId).textContent = errorText(error);
    } finally {
      control.disabled = false;
    }
  }

  function render() {
    const query = searchKey($('plugin-search').value);
    const filter = $('plugin-filter').value;
    const visible = catalog.filter(p => {
      const match = filter === 'all' || (filter === 'local' ? p.source === 'local' : p[filter]);
      return match && (p.id.includes(query) || searchKey(p.name).includes(query));
    });
    const enabled = catalog.filter(p => p.enabled).length;
    $('plugin-summary').textContent = faNumber(visible.length) + ' افزونه در فهرست · ' + faNumber(enabled) + ' فعال در حساب';
    $('plugin-disable-all').disabled = !enabled;
    list.replaceChildren();
    if (!visible.length) list.append(element('p', 'empty-state', 'افزونه‌ای با این مشخصات پیدا نشد.'));
    for (const p of visible) {
      const local = p.source === 'local';
      const card = element('article', 'surface-card plugin-card');
      card.dataset.plugin = p.id;
      const header = element('div', 'plugin-meta');
      const badge = element('span', 'quick-icon');
      const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
      svg.setAttribute('class', 'icon');
      svg.setAttribute('viewBox', '0 0 24 24');
      svg.setAttribute('aria-hidden', 'true');
      const use = document.createElementNS(svg.namespaceURI, 'use');
      use.setAttribute('href', '#i-' + (local ? 'plugins' : p.operations[0]));
      svg.append(use);
      badge.append(svg);
      const status = !p.installed ? 'آمادهٔ نصب' : p.enabled ? 'فعال' : 'غیرفعال';
      header.append(badge, element('span', p.enabled ? 'ok' : 'muted', status));
      const name = element('h3', '', p.name);
      name.dir = 'auto';
      const source = element('small', 'muted', (local ? 'شخصی' : 'داخلی') + ' · نسخهٔ ' + faNumber(p.version) + ' · ');
      source.append(element('bdi', '', p.id));
      card.append(header, name, source, element('p', 'micro-note', local ? describeSteps(p.steps) : p.description));
      if (p.installed) {
        const scopes = permitted(p).map(op => config.permissions[op].label);
        card.append(element('small', 'muted', scopes.length ? 'مجوز فعال · ' + scopes.join('، ') : 'بدون مجوز فعال'));
      }
      const bar = element('div', 'plugin-actions');
      const actions = p.installed ? (p.enabled ? ['run', 'disable'] : ['enable']) : ['install'];
      if (local) actions.push('edit', 'export');
      if (p.installed) actions.push('remove');
      for (const action of actions) {
        const button = element('button', 'button button-small ' + (bar.childElementCount ? 'button-quiet' : 'button-primary'), labels[action]);
        button.type = 'button';
        button.dataset.action = action;
        button.setAttribute('aria-label', labels[action] + ' ' + p.name);
        bar.append(button);
      }
      card.append(bar);
      list.append(card);
    }
  }

  async function refresh(current) {
    const revision = ++current.revision;
    const result = await request('list');
    if (view !== current || revision !== current.revision) return;
    catalog = result.plugins;
    render();
  }

  async function change(action, data, current) {
    if (current !== view) return;
    await request(action, data);
    if (current !== view) return;
    if (action === 'enable') review.close();
    if (action === 'install-local' || action === 'update') {
      review.close();
      if (editor.open) editor.close();
      $('plugin-filter').value = 'all';
      $('plugin-search').value = '';
    }
    toast(messages[action]);
    await refresh(current);
  }

  list.addEventListener('click', event => {
    const button = event.target.closest('[data-action]');
    if (!button) return;
    const id = button.closest('[data-plugin]').dataset.plugin;
    const plugin = catalog.find(p => p.id === id);
    const action = button.dataset.action;
    if (action === 'enable') return consent(plugin, view);
    if (action === 'run') return openRunner(plugin);
    if (action === 'edit') return openEditor(plugin);
    perform(button, 'plugin-error', async current => {
      if (action === 'remove' && !await askConfirm('حذف افزونه', '«' + plugin.name + '» از این حساب حذف شود؟')) return;
      if (action === 'export') {
        const {manifest} = await request(action, {id});
        if (current === view) await saveBlob(new Blob([manifest], {type:'application/json'}), id + '.kelidplugin', 'plugin-save-status', false);
        return;
      }
      await change(action, {id}, current);
    });
  });
  $('plugin-search').addEventListener('input', render);
  $('plugin-filter').addEventListener('change', render);
  $('plugin-disable-all').onclick = async () => {
    const current = view;
    if (!await askConfirm('غیرفعال‌سازی همه', 'مجوزهای همهٔ افزونه‌های این حساب لغو شوند؟ تعریف آن‌ها حفظ می‌شود.')) return;
    try { await change('disable-all', {}, current); }
    catch (error) { if (view === current) $('plugin-error').textContent = errorText(error); }
  };

  function showSteps() {
    const root = $('plugin-steps');
    root.replaceChildren();
    draft.steps.forEach((value, i) => {
      const row = element('div', 'plugin-step');
      const select = element('select');
      select.setAttribute('aria-label', 'گام ' + faNumber(i + 1));
      for (const [step, label] of Object.entries(config.steps)) select.add(new Option(label, step));
      select.value = value;
      select.onchange = () => { draft.steps[i] = select.value; };
      row.append(select);
      for (const [title, symbol, offset] of [['بالا', '↑', -1], ['پایین', '↓', 1], ['حذف', '×', 0]]) {
        const btn = element('button', 'button button-outline button-small', symbol);
        btn.type = 'button';
        btn.setAttribute('aria-label', title + '، گام ' + faNumber(i + 1));
        const target = i + offset;
        btn.disabled = target < 0 || target >= draft.steps.length || (!offset && draft.steps.length === 1);
        btn.onclick = () => {
          const [step] = draft.steps.splice(i, 1);
          if (offset) draft.steps.splice(target, 0, step);
          showSteps();
          root.children[Math.min(target, draft.steps.length - 1)].firstChild.focus();
        };
        row.append(btn);
      }
      root.append(row);
    });
    $('plugin-add-step').disabled = draft.steps.length >= config.limits.steps;
  }

  function openEditor(plugin) {
    draft = {version: plugin ? plugin.version + 1 : 1, steps: plugin ? [...plugin.steps] : ['trim']};
    $('plugin-editor-title').textContent = plugin ? 'ویرایش افزونه' : 'ساخت افزونه';
    $('plugin-name').value = plugin?.name || '';
    $('plugin-slug').value = plugin ? plugin.id.slice(6) : '';
    $('plugin-slug').disabled = Boolean(plugin);
    $('plugin-editor-error').textContent = '';
    showSteps();
    editor.showModal();
  }
  $('plugin-build').onclick = () => openEditor();
  $('plugin-add-step').onclick = () => {
    draft.steps.push(Object.keys(config.steps).find(step => !draft.steps.includes(step)) || 'trim');
    showSteps();
    $('plugin-steps').lastChild.firstChild.focus();
  };
  $('plugin-form').onsubmit = event => {
    event.preventDefault();
    const raw = JSON.stringify({...draft, schema: config.schema, name: $('plugin-name').value.trim(), id: 'local.' + $('plugin-slug').value});
    perform($('plugin-preview'), 'plugin-editor-error', current => preview(raw, current, draft));
  };
  $('plugin-import').onclick = () => $('plugin-upload').click();
  $('plugin-upload').onchange = event => {
    const file = event.target.files[0];
    event.target.value = '';
    if (!file) return;
    perform($('plugin-import'), 'plugin-error', async current => {
      if (file.size > config.limits.manifest) throw new Error('فایل تعریف افزونه بیش از حد بزرگ است.');
      const bytes = await file.arrayBuffer();
      if (view !== current) return;
      let raw;
      try { raw = new TextDecoder('utf-8', {fatal:true}).decode(bytes); }
      catch { throw new Error('فایل باید متن UTF-8 معتبر باشد.'); }
      await preview(raw, current);
    });
  };

  function consent(plugin, current) {
    $('plugin-review-title').textContent = 'انتخاب مجوزهای افزونه';
    const details = $('plugin-review-details');
    details.replaceChildren(element('strong', '', plugin.name), element('bdi', '', plugin.id),
      element('span', 'muted', 'نسخهٔ ' + faNumber(plugin.version)),
      element('p', 'micro-note', plugin.description || describeSteps(plugin.steps)));
    warning.textContent = 'فقط ورودی انتخابی شما پردازش می‌شود. با غیرفعال‌سازی یا تغییر نسخه، مجوزها لغو می‌شوند.';
    const accept = $('plugin-accept');
    accept.textContent = 'اجازه و فعال‌سازی';
    accept.disabled = true;
    const inputs = plugin.operations.map(op => {
      const permission = config.permissions[op];
      const label = element('label', 'check-row');
      const box = element('input');
      box.type = 'checkbox';
      box.value = permission.id;
      box.onchange = () => { accept.disabled = !inputs.some(input => input.checked); };
      label.append(box, element('span', '', permission.label));
      details.append(label);
      return box;
    });
    accept.onclick = () => perform(accept, 'plugin-review-error', async () => {
      const grant = inputs.filter(box => box.checked).map(box => box.value).join(',');
      for (const box of inputs) box.disabled = true;
      try {
        await change('enable', {id: plugin.id, version: String(plugin.version), grant}, current);
      } finally {
        for (const box of inputs) box.disabled = false;
      }
    });
    $('plugin-review-error').textContent = '';
    review.showModal();
  }

  async function preview(raw, current, source) {
    const {manifest, installed_version: installed} = await request('preview', {manifest:raw});
    if (current !== view || (source && (draft !== source || !editor.open))) return;
    if (installed !== null && installed >= manifest.version) throw new Error('این شناسه نصب است. نگارش بالاتر یا شناسهٔ دیگری انتخاب کنید.');
    $('plugin-review-title').textContent = 'بررسی افزونه';
    warning.textContent = 'فقط ورودی انتخابی شما پردازش می‌شود. با غیرفعال‌سازی یا تغییر نسخه، مجوزها لغو می‌شوند.';
    const details = $('plugin-review-details');
    const version = installed === null ? '' : faNumber(installed) + ' ← ';
    details.replaceChildren(element('strong', '', manifest.name), element('bdi', '', manifest.id),
      element('span', 'muted', 'نسخهٔ ' + version + faNumber(manifest.version)));
    const steps = element('ol');
    for (const key of manifest.steps) steps.append(element('li', '', config.steps[key]));
    details.append(steps);
    const action = installed === null ? 'install-local' : 'update';
    const accept = $('plugin-accept');
    accept.disabled = false;
    accept.textContent = installed === null ? 'نصب' : 'به‌روزرسانی';
    accept.onclick = () => perform(accept, 'plugin-review-error',
      () => change(action, {manifest:raw}, current));
    $('plugin-review-error').textContent = '';
    review.showModal();
  }

  function clearResult() {
    inputVersion++;
    lastResult = null;
    $('plugin-output').value = '';
    $('plugin-result').hidden = true;
    $('plugin-reuse').hidden = true;
    $('plugin-copy-status').textContent = '';
    $('plugin-run-error').textContent = '';
  }
  function renderInputLabel() {
    const label = $('plugin-input-label');
    const op = $('plugin-operation').value;
    label.htmlFor = op === 'inspect' ? 'plugin-file' : 'plugin-text';
    const limit = op === 'inspect' ? config.limits.binary : op === 'decode' ? config.limits.encoded : config.limits.text;
    label.textContent = (op === 'inspect' ? 'فایل' : 'متن') + ' · حداکثر ' + faNumber(limit) + ' بایت';
  }
  function updateOperation() {
    clearResult();
    renderInputLabel();
  }
  function openRunner(plugin) {
    clearFile($('plugin-file'));
    $('plugin-text').value = '';
    selected = plugin;
    $('plugin-run-title').textContent = plugin.name;
    $('plugin-description').textContent = plugin.description || describeSteps(plugin.steps);
    const select = $('plugin-operation');
    select.replaceChildren(...permitted(plugin).map(op => new Option(operations[op], op)));
    select.hidden = plugin.operations.length === 1;
    $('plugin-file').hidden = select.value !== 'inspect';
    $('plugin-text').hidden = select.value === 'inspect';
    updateOperation();
    runner.showModal();
  }
  function formatResult(result) {
    if ('text' in result) return result.text;
    const en = getLanguage() === 'en';
    if ('sha256' in result) return faNumber(result.size) + (en ? ' bytes\n' : ' بایت\n') + result.sha256;
    const units = en
      ? {characters:'characters', words:'words', lines:'lines', bytes:'bytes'}
      : {characters:'نویسه', words:'واژه', lines:'سطر', bytes:'بایت'};
    return Object.entries(units).map(([field, label]) => faNumber(result[field]) + ' ' + label).join('\n');
  }
  $('plugin-text').oninput = clearResult;
  $('plugin-file').onchange = clearResult;
  $('plugin-operation').onchange = updateOperation;
  $('plugin-run').onclick = event => perform(event.target, 'plugin-run-error', async current => {
    clearResult();
    const version = inputVersion;
    const body = {id: selected.id, operation: $('plugin-operation').value};
    try {
      if (body.operation === 'inspect') {
        const file = $('plugin-file').files[0];
        if (!file) throw new Error('یک فایل انتخاب کنید.');
        if (file.size > config.limits.binary) throw new Error('حجم فایل از سقف افزونه بیشتر است.');
        body.data = await fileToBase64(file);
      } else {
        body.text = $('plugin-text').value;
        const max = body.operation === 'decode' ? config.limits.encoded : config.limits.text;
        if (new TextEncoder().encode(body.text).length > max) throw new Error('متن از سقف این عملیات بلندتر است.');
      }
      if (current !== view || inputVersion !== version) return;
      const result = await request('run', body);
      if (current !== view || inputVersion !== version || !runner.open) return;
      lastResult = result;
      $('plugin-output').value = formatResult(result);
      if (selected.id === 'persian-encoder' && permitted(selected).length === 2) {
        $('plugin-reuse').hidden = false;
        $('plugin-reuse').textContent = body.operation === 'encode' ? 'آماده‌سازی برای بازگردانی' : 'آماده‌سازی برای کدگذاری';
      }
      $('plugin-result').hidden = false;
      $('plugin-output').focus();
    } catch (error) {
      if (version === inputVersion) throw error;
    }
  });
  $('plugin-reuse').onclick = () => {
    if ($('plugin-result').hidden || $('plugin-reuse').hidden || selected?.id !== 'persian-encoder') return;
    $('plugin-text').value = $('plugin-output').value;
    const operation = $('plugin-operation');
    operation.value = operation.value === 'encode' ? 'decode' : 'encode';
    updateOperation();
    $('plugin-run').focus();
  };
  $('plugin-copy').onclick = async () => {
    const version = inputVersion;
    try {
      await navigator.clipboard.writeText($('plugin-output').value);
      if (version === inputVersion) $('plugin-copy-status').textContent = 'نتیجه کپی شد.';
    } catch {
      if (version !== inputVersion) return;
      $('plugin-output').select();
      $('plugin-copy-status').textContent = 'متن را با گزینهٔ کپی مرورگر بردارید.';
    }
  };
  for (const dialog of [review, runner, editor]) {
    dialog.querySelector('[data-dismiss]').onclick = () => dialog.close();
  }
  // A queued close event can arrive after the next preview has already opened.
  review.onclose = () => {
    if (review.open) return;
    $('plugin-accept').onclick = null;
    $('plugin-review-details').replaceChildren();
  };
  editor.onclose = () => {
    if (editor.open) return;
    draft = null;
    $('plugin-form').reset();
    $('plugin-steps').replaceChildren();
  };
  runner.onclose = () => {
    if (runner.open) return;
    selected = null;
    clearResult();
    clearFile($('plugin-file'));
    $('plugin-text').value = '';
  };

  async function setPage(name, session) {
    if (name !== 'plugins') {
      view = null;
      catalog = [];
      list.replaceChildren();
      return;
    }
    const current = view = {session, revision:0};
    $('plugin-error').textContent = $('plugin-save-status').textContent = '';
    $('plugin-summary').textContent = 'در حال دریافت افزونه‌ها…';
    $('plugin-search').value = '';
    $('plugin-filter').value = 'all';
    $('plugin-build').disabled = $('plugin-import').disabled = $('plugin-disable-all').disabled = true;
    try {
      const capabilities = await request('capabilities');
      if (current !== view) return;
      config = capabilities;
      await refresh(current);
      if (current === view) $('plugin-build').disabled = $('plugin-import').disabled = false;
    } catch (error) {
      if (current === view) {
        $('plugin-summary').textContent = '';
        $('plugin-error').textContent = errorText(error);
      }
    }
  }
  function refreshLanguage() {
    if (!view) return;
    render();
    if (runner.open && config) {
      renderInputLabel();
      if (lastResult && !('text' in lastResult)) $('plugin-output').value = formatResult(lastResult);
    }
  }

  return {setPage, refreshLanguage};
}
