import { idleGuard, tabSessions } from './sessions.js';
import { createPluginPanel } from './plugins.js';
import { installGuide } from './guide.js';
import { installLargeTransfers } from './large.js';
import { initI18n, getLanguage, toggleLanguage, t, numLocale } from './i18n.js';

(() => {
  'use strict';

  const TOKEN = document.querySelector('meta[name="kelid-token"]').content;
  const $ = (id) => document.getElementById(id);
  function L(value) { return getLanguage() === 'en' ? t(value) : value; }
  function faNumber(value, digits = 0) {
    if (value == null) return '—';
    return Number(value).toLocaleString(numLocale(), {
      minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
  }
  let serviceStatus = 'unknown';

  let state = null;
  let pluginPanel;
  let displayedAccount = null;
  let displayedKey = null;
  let lastMessageMode = null;
  let wizardStep = 1;
  let unlockReminder = '';
  let selectedContainer = null;
  let decryptInputVersion = 0;
  const inputVersion = { message: 0, file: 0 };
  let lastMessageArmor = '';
  let lastMessageBytes = '';
  let lastFileContainer = null;
  let fileEntries = [];
  let lastDecrypted = null;
  let sessions = [];
  let unlockAccountUuid = '';
  let fileOutputDirectory = null;
  let operationTimer = null;
  let operationStarted = 0;
  let operationSamples = [];
  let operationInputBytes = 0;
  let operationPollBusy = false;
  let lastActionControl = '';
  let sessionId = '';
  try { sessionId = sessionStorage.getItem('abinot-kelid-session') || ''; } catch { /* private browsing can disable storage */ }

  function freshSessionId() {
    if (window.crypto?.randomUUID) return window.crypto.randomUUID().replaceAll('-', '');
    const bytes = crypto.getRandomValues(new Uint8Array(24));
    return [...bytes].map(value => value.toString(16).padStart(2, '0')).join('');
  }
  function setSessionId(value) {
    sessionId = value || freshSessionId();
    try { sessionStorage.setItem('abinot-kelid-session', sessionId); } catch { /* memory-only session id */ }
  }
  setSessionId(sessionId || freshSessionId());

  function updateServiceStatus(status) {
    serviceStatus = status === 'online' || status === 'offline' ? status : 'unknown';
    const box = $('service-status'), text = $('service-status-text');
    if (box) box.dataset.state = serviceStatus;
    const labels = {
      online: 'وضعیت سرویس: آنلاین',
      offline: 'وضعیت سرویس: آفلاین',
      unknown: 'وضعیت سرویس: نامشخص',
    };
    if (text) text.textContent = L(labels[serviceStatus]);
    const values = { online: 'آنلاین', offline: 'آفلاین', unknown: 'نامشخص' };
    const states = { online: 'ok', offline: 'bad', unknown: 'unknown' };
    const sec = $('sec-service'), sys = $('sys-service');
    if (sec) { sec.textContent = L(values[serviceStatus]); sec.dataset.state = states[serviceStatus]; }
    if (sys) sys.textContent = L(values[serviceStatus]);
    const card = sec?.closest('.indicator'); if (card) card.dataset.state = states[serviceStatus];
    const detail = $('sec-service-detail');
    if (detail) detail.textContent = L(serviceStatus === 'online' ? 'سرویس محلی در دسترس است.' : serviceStatus === 'offline' ? 'سرویس محلی پاسخ نداد.' : 'در انتظار پاسخ سرویس');
  }

  async function api(path, body, requestSession = sessionId) {
    const headers = { 'X-Kelid-Token': TOKEN, 'X-Kelid-Session': requestSession };
    if (body !== undefined) headers['Content-Type'] = 'application/json';
    const response = await fetch(path, {
      method: body === undefined ? 'GET' : 'POST', headers,
      body: body === undefined ? undefined : JSON.stringify(body), cache: 'no-store',
    }).catch(() => {
      updateServiceStatus('offline');
      throw new Error('ارتباط با کلید قطع شد. اجرای برنامه را روی این دستگاه بررسی کنید.');
    });
    updateServiceStatus('online');
    let payload;
    try { payload = await response.json(); } catch { throw new Error('پاسخ برنامه قابل‌خواندن نیست.'); }
    if (!response.ok) {
      if (payload.session_locked && requestSession === sessionId && displayedAccount) {
        document.body.hidden = true;
        window.location.reload();
      }
      throw new Error(payload.error || 'عملیات انجام نشد.');
    }
    return payload;
  }

  function showInlineError(message, target = null) {
    // Prefer the open form: errors must never be attached behind a modal.
    const root = target || document.querySelector('dialog[open] .modal-content') || (document.body.classList.contains('locked-view') ? document.querySelector('.welcome-panel') : document.querySelector('.page-section.active'));
    if (!root) return;
    let box = root.querySelector(':scope > .inline-system-error');
    if (!box) {
      box = document.createElement('div');
      box.className = 'inline-system-error field-error';
      box.setAttribute('role', 'alert');
      const heading = root.querySelector(':scope > h1, :scope > h2, :scope > .section-intro, :scope > .card-heading');
      if (heading) heading.insertAdjacentElement('afterend', box); else root.prepend(box);
    }
    box.textContent = message;
  }

  function showFieldError(inputId, message) {
    const input = $(inputId);
    if (!input) return showInlineError(message);
    input.classList.add('field-invalid');
    const wrapper = input.closest('.password-field, .input-with-button, .file-picker, .drop-zone, .slug-field') || input;
    let slot = wrapper.parentElement.querySelector(`:scope > .field-error[data-for="${inputId}"]`);
    if (!slot) {
      slot = document.createElement('div');
      slot.className = 'field-error'; slot.dataset.for = inputId; slot.setAttribute('role', 'alert');
      wrapper.insertAdjacentElement('afterend', slot);
    }
    slot.textContent = message;
    input.setAttribute('aria-invalid', 'true');
    slot.id = inputId + '-error';
    input.setAttribute('aria-errormessage', slot.id);
    input.focus();
  }

  function routeInlineError(message) {
    const text = String(message || 'عملیات انجام نشد.');
    const lower = text.toLocaleLowerCase('fa');
    const has = (id) => !!$(id) && !$(id).closest('.hidden');
    const openDialog = document.querySelector('dialog[open]');

    if (openDialog?.id === 'restore-dialog') return showInlineError(text);
    if (openDialog?.id === 'unlock-dialog') return showFieldError('unlock-password', text);
    if (openDialog?.id === 'create-dialog') {
      const step = Number(openDialog.querySelector('.wizard-panel.active')?.dataset.step || 1);
      if (step === 1 && (lower.includes('نام') || lower.includes('یادآور'))) return showFieldError('account-reminder', text);
      if (step === 2) return showFieldError(lower.includes('یکسان') || lower.includes('تکرار') ? 'account-password-confirm' : 'account-password', text);
      return showInlineError(text, openDialog.querySelector('.wizard-panel.active') || openDialog.querySelector('.modal-content'));
    }
    if (openDialog?.id === 'rename-keyset-dialog') {
      const slot = $('rename-keyset-error'); if (slot) slot.textContent = text; else showInlineError(text, openDialog.querySelector('.modal-content'));
      return;
    }

    const page = document.querySelector('.page-section.active')?.id || '';
    const passwordError = lower.includes('گذرواژه') || lower.includes('رمز عبور');
    if (page === 'page-message') {
      if (passwordError && has('message-password-confirm')) return showFieldError(lower.includes('یکسان') ? 'message-password-confirm' : 'message-password', text);
      if (lower.includes('پیام') || lower.includes('خالی')) return showFieldError('message-text', text);
    } else if (page === 'page-files') {
      if (passwordError && has('file-password')) return showFieldError(lower.includes('یکسان') ? 'file-password-confirm' : 'file-password', text);
      if (lower.includes('نام') || lower.includes('فایل') || lower.includes('پرونده')) return showFieldError(has('file-output-name') ? 'file-output-name' : 'file-input', text);
    } else if (page === 'page-decrypt') {
      if (passwordError) return showFieldError('decrypt-password', text);
      if (lower.includes('فایل') || lower.includes('پرونده') || lower.includes('بسته') || lower.includes('متن') || lower.includes('نوشته')) return showFieldError(selectedContainer ? 'decrypt-file' : 'decrypt-text', text);
    } else if (page === 'page-contacts') {
      if (lower.includes('نام') || lower.includes('یادآور')) return showFieldError('contact-reminder', text);
      if (lower.includes('کلید') || lower.includes('فایل') || lower.includes('پرونده')) return showFieldError('contact-key-file', text);
    } else if (page === 'page-groups') {
      if (lower.includes('نام') || lower.includes('گروه')) return showFieldError('group-name', text);
    } else if (page === 'page-keys') {
      if (passwordError) return showFieldError('import-private-password', text);
      if (lower.includes('یادآور') || lower.includes('نام')) return showFieldError(lastActionControl === 'rotate-keyset' ? 'rotate-key-reminder' : 'new-key-reminder', text);
      if (lower.includes('دلیل') || lower.includes('بیانیه')) return showFieldError('transition-reason', text);
    } else if (page === 'page-backup') {
      if (lower.includes('گذرواژهٔ فعلی') || lower.includes('گذرواژه فعلی')) return showFieldError('old-password', text);
      if (lower.includes('گذرواژهٔ تازه') || lower.includes('گذرواژه جدید')) return showFieldError('new-password', text);
      if (passwordError) {
        if (lastActionControl === 'import-backup') return showFieldError('backup-import-password', text);
        if (lastActionControl === 'change-password') return showFieldError('old-password', text);
        return showInlineError(text);
      }
    }
    showInlineError(text);
  }

  function clearInlineErrors() {
    document.querySelectorAll('.inline-system-error, .field-error[data-for]').forEach(node => node.remove());
    document.querySelectorAll('.field-invalid').forEach(clearFieldError);
  }

  function clearFieldError(input) {
    input.classList.remove('field-invalid');
    input.removeAttribute('aria-invalid');
    input.removeAttribute('aria-errormessage');
    $(input.id + '-error')?.remove();
  }

  function toast(message, type = 'success') {
    if (type === 'error') { routeInlineError(L(message)); return; }
    clearInlineErrors();
    const node = document.createElement('div');
    node.className = 'toast'; node.textContent = L(message);
    $('toast-region').appendChild(node);
    setTimeout(() => node.remove(), 3600);
  }

  function setBusy(button, busy, text = 'در حال انجام…') {
    if (!button) return;
    if (busy) {
      button.dataset.original = button.textContent;
      button.textContent = text;
      button.disabled = true;
    } else {
      button.textContent = button.dataset.original || button.textContent;
      button.disabled = false;
    }
  }

  function fileToBase64(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error('خواندن پرونده شکست خورد.'));
      reader.onload = () => {
        const bytes = new Uint8Array(reader.result);
        let binary = '';
        const chunk = 0x8000;
        for (let i = 0; i < bytes.length; i += chunk) {
          binary += String.fromCharCode(...bytes.subarray(i, Math.min(i + chunk, bytes.length)));
        }
        resolve(btoa(binary));
      };
      reader.readAsArrayBuffer(file);
    });
  }

  function base64ToBlob(value, type = 'application/octet-stream') {
    const binary = atob(value);
    const chunks = [];
    for (let i = 0; i < binary.length; i += 1024 * 1024) {
      const part = binary.slice(i, i + 1024 * 1024);
      const bytes = new Uint8Array(part.length);
      for (let j = 0; j < part.length; j++) bytes[j] = part.charCodeAt(j);
      chunks.push(bytes);
    }
    return new Blob(chunks, { type });
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url; anchor.download = filename;
    document.body.appendChild(anchor); anchor.click(); anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 30000);
  }

  function safeKelidName(value) {
    let name = String(value || 'file.kelid').replace(/[\\/\0-\x1f]/g, '_').trim();
    name = name.replace(/\.(?:kelid|kpub|kkey|kstatement|kbackup)$/i, '');
    if (!name) name = 'file';
    return `${name}.kelid`;
  }

  function safePlainName(value) {
    let name = String(value || 'restored-file').replace(/[\\/\0-\x1f]/g, '_').trim();
    return name && name !== '.' && name !== '..' ? name : 'restored-file';
  }

  async function blobMatches(saved, expected) {
    if (saved.size !== expected.size) return false;
    const [left, right] = await Promise.all([saved.arrayBuffer(), expected.arrayBuffer()]);
    if (window.crypto?.subtle) {
      const [a, b] = await Promise.all([crypto.subtle.digest('SHA-256', left), crypto.subtle.digest('SHA-256', right)]);
      return [...new Uint8Array(a)].every((value, index) => value === new Uint8Array(b)[index]);
    }
    const a = new Uint8Array(left), b = new Uint8Array(right);
    return a.length === b.length && a.every((value, index) => value === b[index]);
  }

  async function saveBlob(blob, filename, statusId = 'output-location', asKelid = true) {
    const finalName = asKelid ? safeKelidName(filename) : safePlainName(filename);
    const status = $(statusId);
    if (status) status.textContent = `آماده‌سازی ذخیره: ${finalName}`;
    try {
      if (fileOutputDirectory && typeof fileOutputDirectory.getFileHandle === 'function') {
        const existing = await fileOutputDirectory.getFileHandle(finalName).catch(error => {
          if (error.name === 'NotFoundError') return null;
          throw error;
        });
        if (existing) {
          if (!await askConfirm('بازنویسی پرونده', `پروندهٔ ${finalName} از پیش در پوشهٔ گزیده‌شده وجود دارد. بازنویسی شود؟`)) throw new Error('ذخیره لغو شد.');
        }
        const handle = existing || await fileOutputDirectory.getFileHandle(finalName, { create: true });
        const writable = await handle.createWritable({ keepExistingData: false });
        try { await writable.write(blob); await writable.close(); }
        catch (error) { try { await writable.abort(); } catch {} throw error; }
        const saved = await handle.getFile();
        if (!await blobMatches(saved, blob)) throw new Error('بازبینی محتوای پروندهٔ ذخیره‌شده ناموفق بود.');
        if (status) status.textContent = `ذخیره و بازبینی شد: ${fileOutputDirectory.name}/${finalName} · ${saved.size.toLocaleString(numLocale())} بایت`;
        return true;
      }
      if (window.showSaveFilePicker) {
        const options = { suggestedName: finalName };
        if (asKelid) options.types = [{ description: 'پروندهٔ کلید', accept: { 'application/octet-stream': ['.kelid'] } }];
        const handle = await window.showSaveFilePicker(options);
        const writable = await handle.createWritable();
        try { await writable.write(blob); await writable.close(); }
        catch (error) { try { await writable.abort(); } catch {} throw error; }
        const saved = await handle.getFile();
        if (!await blobMatches(saved, blob)) throw new Error('بازبینی محتوای پروندهٔ ذخیره‌شده ناموفق بود.');
        if (status) status.textContent = `ذخیره و بازبینی شد: ${saved.name} · ${saved.size.toLocaleString(numLocale())} بایت؛ مرورگر نشانی کامل را پنهان می‌کند.`;
        return true;
      }
      downloadBlob(blob, finalName);
      if (status) status.textContent = `درخواست دریافت ${finalName} به مرورگر سپرده شد؛ نشانی و ماندگاری پرونده روی دیسک از این راه قابل بازبینی نیست.`;
      return false;
    } catch (error) {
      if (status) status.textContent = `ذخیره انجام نشد: ${errorText(error)}`;
      throw error;
    }
  }

  async function downloadApiFile(endpoint, body) {
    const result = await api(endpoint, body);
    const blob = base64ToBlob(result.data);
    return await saveBlob(blob, result.filename || 'export.kelid');
  }

  const watchIdle = idleGuard(api, () => displayedAccount ? sessionId : '');

  async function refreshState() {
    const requested = sessionId;
    const response = await api('/api/state', undefined, requested);
    if (requested !== sessionId) return;
    state = response.state; sessions = tabSessions(response.sessions);
    $('idle-policy').textContent = `نشست‌های این برگه پس از ${faNumber(response.idle_seconds / 60)} دقیقه بی‌کاری جداگانه قفل می‌شوند. متن ذخیره‌نشده پاک می‌شود.`;
    if (!$('account-reminder').value) $('account-reminder').value = response.reminder_suggestion;
    if (!$('new-key-reminder').value) $('new-key-reminder').value = response.reminder_suggestion;
    renderState();
    if (state.unlocked) watchIdle(response.idle_seconds, response.sessions);
  }

  function startOperation(stage, inputBytes) {
    stopOperation();
    operationStarted = performance.now(); operationInputBytes = Math.max(0, Number(inputBytes) || 0); operationSamples = [];
    operationPollBusy = false;
    $('operation-stage').textContent = stage;
    $('operation-data').textContent = `دادهٔ ورودیِ سنجیده‌شده: ${operationInputBytes.toLocaleString(numLocale())} بایت`;
    $('operation-throughput').textContent = 'بار پردازه: در انتظار سنجهٔ سرور';
    $('operation-detail').textContent = 'نمودار، بار پردازهٔ برنامه را هنگام عملیات نشان می‌دهد؛ درصد پیشرفتِ رمزنگاری تنها در صورت سنجش واقعی نمایش داده می‌شود.';
    $('operation-monitor').classList.remove('hidden');
    const tick = async () => {
      if (!operationStarted) return;
      const elapsed = (performance.now() - operationStarted) / 1000;
      $('operation-elapsed').textContent = `${faNumber(elapsed, 1)} ثانیه`;
      if (!operationPollBusy) {
        operationPollBusy = true;
        try {
          const meter = await api('/api/operations/current');
          if (meter.active) {
            $('operation-stage').textContent = meter.stage || stage;
            $('operation-data').textContent = `دادهٔ ورودی: ${Number(meter.input_bytes || 0).toLocaleString(numLocale())} بایت`;
            $('operation-throughput').textContent = `بار پردازه: ${faNumber(Number(meter.process_cpu_percent || 0), 1)}٪ · زمان پردازنده: ${faNumber(Number(meter.process_cpu_seconds || 0), 2)} ثانیه`;
            operationSamples = (meter.samples || []).slice(-70).map(value => Number(value)).filter(Number.isFinite);
            drawOperationChart();
          }
        } catch { /* polling is supplementary; the measured wall timer remains visible */ }
        finally { operationPollBusy = false; }
      }
    };
    tick(); operationTimer = setInterval(tick, 350);
  }

  function drawOperationChart() {
    const canvas = $('operation-chart'); if (!canvas) return;
    const context = canvas.getContext('2d'); if (!context) return;
    const width = canvas.clientWidth || 720; const height = 62;
    const ratio = window.devicePixelRatio || 1;
    canvas.width = Math.max(1, Math.floor(width * ratio)); canvas.height = height * ratio;
    context.scale(ratio, ratio); context.clearRect(0, 0, width, height);
    context.strokeStyle = '#242929'; context.lineWidth = 1; context.beginPath(); context.moveTo(0, height - 8); context.lineTo(width, height - 8); context.stroke();
    if (operationSamples.length < 2) return;
    const max = Math.max(...operationSamples, 1);
    context.strokeStyle = '#39FF88'; context.lineWidth = 1.5; context.beginPath();
    operationSamples.forEach((value, index) => {
      const x = index / Math.max(1, operationSamples.length - 1) * width;
      const y = height - 9 - (value / max) * (height - 20);
      if (index === 0) context.moveTo(x, y); else context.lineTo(x, y);
    }); context.stroke();
  }

  function stopOperation(outputBytes = 0) {
    if (operationTimer) clearInterval(operationTimer);
    operationTimer = null;
    if (operationStarted) {
      const elapsed = Math.max(.001, (performance.now() - operationStarted) / 1000);
      const rate = operationInputBytes / elapsed;
      $('operation-elapsed').textContent = `${faNumber(elapsed, 2)} ثانیه`;
      $('operation-data').textContent = `ورودی: ${operationInputBytes.toLocaleString(numLocale())} بایت · خروجی: ${Number(outputBytes).toLocaleString(numLocale())} بایت`;
      $('operation-throughput').textContent = `میانگین دادهٔ ورودی: ${faNumber((rate / (1024 * 1024)), 2)} مِبی‌بایت بر ثانیه`;
      $('operation-stage').textContent = 'عملیات پایان یافت؛ درصد پیشرفت محاسبه‌پذیر نبود.';
    }
    operationStarted = 0;
  }

  async function openCreateAccount() {
    clearInlineErrors();
    $('create-account-form').reset();
    $('password-strength-text').textContent = 'حداقل ۱۲ نویسه';
    $('password-strength-bar').style.width = '0';
    const response = await api('/api/state');
    $('account-reminder').value = response.reminder_suggestion;
    $('create-dialog').showModal(); setWizardStep(1);
  }

  async function openUnlock(reminder, accountUuid = '') {
    await loadSessions();
    const active = sessions.find(item => item.account_uuid === accountUuid);
    if (active) {
      setSessionId(active.session_id);
      await refreshState(); showPage('home');
      toast('به نشستِ باز حساب جابه‌جا شدی.'); return;
    }
    unlockReminder = reminder; unlockAccountUuid = accountUuid;
    clearInlineErrors();
    $('unlock-reminder-label').textContent = `حساب «⁨${reminder}⁩»`;
    $('unlock-password').value = ''; $('unlock-dialog').showModal(); $('unlock-password').focus();
  }

  function renderAccountSwitcher() {
    const switcher = $('account-switcher');
    if (!switcher) return;
    const unlocked = !!state?.unlocked;
    const selected = state?.account_uuid || '';
    const openSuffix = getLanguage() === 'en' ? ' [open]' : ' [باز]';
    switcher.replaceChildren();
    const empty = element('option', '', L(unlocked ? 'انتخاب حساب' : 'حسابی فعال نیست'));
    empty.value = ''; switcher.append(empty);
    const activeIds = new Set(sessions.map(item => item.account_uuid));
    for (const account of state?.accounts || []) {
      const suffix = activeIds.has(account.uuid) && selected !== account.uuid ? openSuffix : '';
      const option = element('option', '', `${account.reminder}${suffix}`);
      option.value = account.uuid; switcher.append(option);
    }
    switcher.value = selected;
  }

  function renderState() {
    if (!state) return;
    const unlocked = !!state.unlocked;
    const account = unlocked ? state.account_uuid : null;
    // Discard the entire previous workspace, including pending UI callbacks and file handles.
    if (displayedAccount && displayedAccount !== account) {
      document.body.hidden = true;
      window.location.replace(window.location.pathname);
      return;
    }
    if (displayedKey && displayedKey !== state.selected_keyset_uuid) {
      invalidateEncryptedOutput('message');
      invalidateEncryptedOutput('file');
    }
    displayedKey = state.selected_keyset_uuid;
    displayedAccount = account;
    document.body.classList.toggle('locked-view', !unlocked);
    if (!unlocked || $('page-home').classList.contains('active')) $('page-title').textContent = 'نمای کلی';
    const returning = Boolean(state.accounts?.length);
    $('entry-title').textContent = returning ? 'ورود به کلید' : 'به کلید خوش آمدید';
    $('entry-hint').textContent = returning ? 'برای ورود، حساب خود را انتخاب کنید.' : 'پیام‌ها و پرونده‌ها را روی همین دستگاه رمزنگاری کنید.';
    document.querySelector('.local-status').title = `کلید ${state.version} · ${location.host}`;
    $('start-create').classList.toggle('button-primary', !returning);
    $('start-create').classList.toggle('button-outline', returning);
    $('welcome-view').classList.toggle('hidden', unlocked);
    $('workspace').classList.toggle('hidden', !unlocked);
    $('lock-button').classList.toggle('hidden', !unlocked);
    $('open-palette').classList.toggle('hidden', !unlocked);
    if (!unlocked && $('command-palette').open) $('command-palette').close();
    if (state.unlocked) {
      $('account-reminder-edit').value = state.active_account_reminder || '';
      $('account-description-edit').value = state.account_description || '';
    }
    renderAccountSwitcher();
    $('account-search').classList.toggle('hidden', state.accounts.length < 4);
    $('account-search').value = '';
    $('account-no-match').classList.add('hidden');
    $('existing-accounts').replaceChildren();
    $('existing-accounts').classList.toggle('hidden', !returning);
    if (returning) {
      for (const account of state.accounts) {
        const button = element('button', 'account-choice');
        const name = userText('b', account.reminder);
        const isOpen = sessions.some(item => item.account_uuid === account.uuid);
        const label = element('small', '', isOpen ? 'ادامهٔ نشست ←' : 'ورود ←');
        const avatar = element('span', 'account-initial', Array.from(account.reminder)[0]);
        avatar.setAttribute('aria-hidden', 'true');
        button.append(avatar, name, label);
        button.addEventListener('click', () => openUnlock(account.reminder, account.uuid).catch(error => toast(errorText(error), 'error')));
        $('existing-accounts').append(button);
      }
    }
    if (!unlocked) return;
    renderDashboard();
    renderKeysets(); renderContacts(); renderGroups(); renderRecipientSelections(); renderGroupMembers();
  }

  function setIndicator(id, value, detail, stateName) {
    const valueEl = $(id), card = valueEl?.closest('.indicator');
    if (valueEl) { valueEl.textContent = value; valueEl.dataset.state = stateName; }
    if (card) card.dataset.state = stateName;
    const detailEl = $(id + '-detail');
    if (detailEl) detailEl.textContent = detail;
  }

  function renderDashboard() {
    if (!state) return;
    const unlocked = !!state.unlocked;
    updateServiceStatus(serviceStatus);
    const accountName = state.active_account_reminder || '';
    setIndicator('sec-account', unlocked ? L('باز') : L('قفل'), unlocked ? L('حساب فعال این نشست') : L('حسابی باز نیست'), unlocked ? 'ok' : 'unknown');
    setIndicator('sec-vault', unlocked ? L('باز') : L('قفل'), unlocked ? L('خزانه در حافظهٔ همین نشست باز است.') : L('در انتظار گشودن حساب'), unlocked ? 'ok' : 'unknown');
    setIndicator('sec-sessions', faNumber(sessions.length), L('نشست‌های باز قابل‌شناسایی در این برگه'), sessions.length ? 'info' : 'unknown');
    setIndicator('sec-alerts', L('نامشخص'), L('رابط محلی سنجهٔ هشدار ارائه نمی‌دهد.'), 'unknown');
    if ($('dash-account')) $('dash-account').textContent = accountName || '—';
    if ($('dash-keyset-note')) {
      const active = (state.keysets || []).filter(key => key.status === 'active').length;
      $('dash-keyset-note').textContent = L(`نسل‌های فعال: ${faNumber(active)} از ${faNumber((state.keysets || []).length)}`);
    }
    if ($('stat-keysets')) $('stat-keysets').textContent = faNumber((state.keysets || []).length);
    if ($('stat-contacts')) $('stat-contacts').textContent = faNumber((state.contacts || []).length);
    if ($('stat-groups')) $('stat-groups').textContent = faNumber((state.groups || []).length);
    if ($('stat-local-accounts')) $('stat-local-accounts').textContent = faNumber((state.local_accounts || []).length);
    if ($('sys-version')) $('sys-version').textContent = state.version || '—';
    if ($('sys-service')) $('sys-service').textContent = L(({online:'آنلاین', offline:'آفلاین', unknown:'نامشخص'})[serviceStatus]);
    if ($('sys-vault')) $('sys-vault').textContent = unlocked ? L('باز') : L('قفل');
    if ($('sys-sessions')) $('sys-sessions').textContent = faNumber(sessions.length);
  }

  let pluginSummaryKey = '';
  async function loadPluginSummary() {
    if (!state?.unlocked) { if ($('sys-plugins')) $('sys-plugins').textContent = L('نامشخص'); return; }
    const key = state.account_uuid || 'account';
    try {
      const result = await api('/api/plugins/list', {});
      if (key !== (state.account_uuid || 'account') || !state?.unlocked) return;
      pluginSummaryKey = key;
      const plugins = result.plugins || [];
      const installed = plugins.filter(item => item.installed).length;
      const enabled = plugins.filter(item => item.enabled).length;
      if ($('sys-plugins')) $('sys-plugins').textContent = L(`${faNumber(installed)} نصب‌شده · ${faNumber(enabled)} فعال`);
    } catch {
      if ($('sys-plugins')) $('sys-plugins').textContent = L('نامشخص');
    }
  }

  let recentActivityRequest = 0;
  async function loadRecentActivity() {
    const root = $('recent-activity'), status = $('recent-status');
    if (!root || !status) return;
    const request = ++recentActivityRequest;
    if (!state?.unlocked) {
      root.replaceChildren();
      status.classList.remove('hidden');
      status.textContent = L('حسابی باز نیست.');
      return;
    }
    status.classList.remove('hidden');
    status.textContent = L('در حال خواندن رویدادهای واقعی…');
    try {
      const result = await api('/api/audit/list?limit=5');
      if (request !== recentActivityRequest) return;
      root.replaceChildren();
      const events = result.events || [];
      for (const event of events) {
        const row = element('tr');
        const time = element('time', '', new Date(event.timestamp).toLocaleString(numLocale()));
        time.dir = 'ltr';
        const timeCell = element('td'); timeCell.append(time);
        const actionCell = element('td', '', operationLabel(event.operation));
        const ok = event.result === 'success';
        const resultCell = element('td', ok ? 'ok' : 'bad', ok ? L('موفق') : L('ناموفق'));
        row.append(timeCell, actionCell, resultCell);
        root.append(row);
      }
      if (!events.length) {
        status.classList.remove('hidden');
        status.textContent = L('رویدادی برای نمایش نیست.');
      } else {
        status.classList.add('hidden');
        status.textContent = '';
      }
    } catch {
      if (request !== recentActivityRequest) return;
      root.replaceChildren();
      status.classList.remove('hidden');
      status.textContent = L('خواندن رویدادها ممکن نشد.');
    }
  }

  function element(tag, className, text) {
    const el = document.createElement(tag);
    if (className) el.className = className;
    if (text !== undefined) el.textContent = text;
    return el;
  }

  // Names and notes can be identical to UI labels. Keep them verbatim in either language.
  function userText(tag, text, className = '') {
    const node = element(tag, className, text);
    node.dataset.i18nSkip = '';
    node.dir = 'auto';
    return node;
  }

  function keyStatusLabel(value) {
    return ({active:'فعال', new:'تازه', historical:'قدیمی', deprecated:'منسوخ', revoked:'باطل‌شده'})[value] || 'وضعیت ناشناخته';
  }

  function operationLabel(value) {
    const labels = {
      'ui.navigate':'رفتن به بخش', 'ui.account_switch':'جابه‌جایی حساب',
      'ui.account_create_open':'آغاز ساخت حساب', 'ui.session_lock':'قفل نشست',
      'ui.key_advanced_open':'گشودن بخش پیشرفته', 'ui.file_destination_select':'گزینش پوشهٔ برون‌داد',
      'ui.contact_open':'گشودن مخاطب', 'ui.button_click':'فشردن دکمه', 'ui.form_change':'تغییر درون‌داد',
      'api.sessions.expire':'قفل خودکار نشست', 'api.sessions.lock':'خاتمهٔ نشست', 'api.accounts.create':'ساخت حساب',
      'api.accounts.unlock':'گشودن حساب', 'api.accounts.lock':'قفل حساب',
      'api.accounts.rename':'تغییر نام یادآور', 'api.accounts.description':'ویرایش توضیحات حساب',
      'api.keysets.create':'ساخت دسته‌کلید', 'api.keysets.rotate':'گذار نسل کلید',
      'api.keysets.select':'گزینش دسته‌کلید', 'api.keysets.rename':'تغییر نام دسته‌کلید',
      'api.keysets.status':'تغییر وضعیت دسته‌کلید', 'api.contacts.key-status':'تغییر وضعیت کلید مخاطب',
      'api.keysets.export-public':'برون‌بری کلید همگانی', 'api.keysets.transition':'ساخت بیانیهٔ گذار',
      'api.keysets.transition.verify':'وارسی بیانیهٔ گذار', 'api.keysets.transition.accept':'پذیرش بیانیهٔ گذار',
      'api.keysets.export-private':'برون‌بری کلید نهانی', 'api.keysets.import-private':'درون‌بری کلید نهانی',
      'api.contacts.import':'افزودن مخاطب', 'api.contacts.delete':'برداشتن مخاطب',
      'api.groups.create':'ساخت گروه', 'api.groups.delete':'برداشتن گروه',
      'api.encrypt.message':'رمزنگاری پیام', 'api.encrypt.files':'رمزنگاری پرونده',
      'api.large.start':'آغاز انتقال پروندهٔ بزرگ', 'api.large.manifest':'بررسی فهرست پروندهٔ بزرگ',
      'api.large.part':'پردازش بخش پروندهٔ بزرگ', 'api.large.finish':'پایان پردازش پروندهٔ بزرگ',
      'api.large.cancel':'لغو انتقال پروندهٔ بزرگ',
      'api.decrypt':'گشودن رمز و وارسی امضا', 'api.inspect':'بررسی بسته',
      'api.backup.export':'ساخت پشتیبان', 'api.backup.import':'بازیابی پشتیبان',
      'api.password.change':'تغییر گذرواژه',
      'api.plugins.list':'فهرست افزونه‌ها', 'api.plugins.capabilities':'گام‌های مجاز افزونه',
      'api.plugins.install':'نصب افزونه', 'api.plugins.install-local':'نصب افزونهٔ شخصی',
      'api.plugins.enable':'فعال‌سازی افزونه', 'api.plugins.disable':'غیرفعال‌سازی افزونه',
      'api.plugins.disable-all':'غیرفعال‌سازی همهٔ افزونه‌ها', 'api.plugins.update':'به‌روزرسانی افزونه',
      'api.plugins.preview':'پیش‌نمایش افزونه', 'api.plugins.run':'اجرای افزونه',
      'api.plugins.remove':'حذف افزونه', 'api.plugins.export':'خروجی افزونه',
      'api.tools.encode':'نویسه‌گردانی', 'api.tools.decode':'بازگردانی نوشته',
      'api.tools.stats':'شمارش نوشته', 'api.tools.hash':'اثرانگشت (SHA-256)',
      'api.tools.inspect-file':'وارسی پرونده', 'api.tools.export':'نگهداری پیام با پسوند دلخواه',
    };
    return labels[value] || 'کنش فنی';
  }

  function renderKeysets() {
    const home = $('home-keysets');
    const list = $('keyset-list');
    home.replaceChildren(); list.replaceChildren();
    $('share-keyset-select').replaceChildren();
    $('transition-old').replaceChildren();
    $('transition-new').replaceChildren();
    $('rotate-old-select').replaceChildren();
    for (const key of state.keysets) {
      const row = element('div', `key-row ${key.selected ? 'selected' : ''}`);
      const main = element('div', 'key-main');
      main.append(userText('b', key.reminder));
      main.append(element('small', '', key.fingerprint));
      const created = key.created_at ? new Date(key.created_at).toLocaleString(numLocale()) : '—';
      const used = key.last_used ? new Date(key.last_used).toLocaleString(numLocale()) : '—';
      main.append(element('small', 'muted', `ساخت: ${created} · آخرین استفاده: ${used} · نسخهٔ نرم‌افزار: ${key.application_version || '—'}`));
      const actions = element('div', 'key-actions');
      const select = element('button', 'button button-outline button-small', key.selected ? 'فعال' : (key.status === 'active' ? 'انتخاب' : keyStatusLabel(key.status)));
      select.disabled = key.status !== 'active' || key.selected;
      if (!select.disabled) select.addEventListener('click', async () => {
        try {
          state = (await api('/api/keysets/select', { uuid: key.uuid })).state;
          renderState(); toast('دسته‌کلید فعال تغییر کرد.');
        } catch (error) { toast(errorText(error), 'error'); }
      });
      const pub = element('button', 'button button-quiet button-small', 'کلید عمومی');
      pub.addEventListener('click', async () => {
        try {
          const saved = await downloadApiFile('/api/keysets/export-public', { uuid: key.uuid });
          toast(saved ? 'پروندهٔ کلید عمومی ذخیره و بازبینی شد.' : 'درخواست دریافت به مرورگر سپرده شد؛ پوشهٔ دریافت‌ها را بررسی کنید.');
        } catch (error) { toast(errorText(error), 'error'); }
      });
      const rename = element('button', 'button button-quiet button-small', 'ویرایش یادآور');
      rename.addEventListener('click', () => {
        $('rename-keyset-reminder').value = key.reminder;
        $('rename-keyset-description').value = key.description || '';
        $('rename-keyset-dialog').dataset.keysetUuid = key.uuid;
        $('rename-keyset-error').textContent = '';
        $('rename-keyset-dialog').showModal();
      });
      actions.append(select, pub, rename);
      if (key.status !== 'revoked') {
        const deprecate = element('button', 'button button-quiet button-small', 'منسوخ‌کردن');
        deprecate.disabled = key.status === 'deprecated';
        deprecate.addEventListener('click', async () => {
          if (!await askConfirm('منسوخ‌کردن دسته‌کلید', `دسته‌کلید «${key.reminder}» برای رمزنگاری و امضای تازه کنار گذاشته شود؟ کلید و داده‌های تاریخی نگه داشته می‌شوند.`)) return;
          try { state = (await api('/api/keysets/status', {uuid:key.uuid, status:'deprecated'})).state; renderState(); toast('وضعیت دسته‌کلید به «منسوخ» تغییر کرد؛ داده‌های آن نگه داشته شد.'); }
          catch (error) { toast(errorText(error), 'error'); }
        });
        const revoke = element('button', 'button button-quiet button-small', 'باطل‌سازی');
        revoke.addEventListener('click', async () => {
          if (!await askConfirm('باطل‌سازی دسته‌کلید', `دسته‌کلید «${key.reminder}» باطل شود؟ این کار مانع استفادهٔ تازه می‌شود، اما کلید برای وارسی داده‌های تاریخی نگه داشته خواهد شد.`)) return;
          try { state = (await api('/api/keysets/status', {uuid:key.uuid, status:'revoked'})).state; renderState(); toast('دسته‌کلید باطل شد و برای وارسی تاریخی نگه داشته شد.'); }
          catch (error) { toast(errorText(error), 'error'); }
        });
        actions.append(deprecate, revoke);
      }
      row.append(main, actions);
      list.appendChild(row);

      const homeRow = element('div', `key-row ${key.selected ? 'selected' : ''}`);
      const homeMain = element('div', 'key-main');
      homeMain.append(userText('b', key.reminder));
      homeMain.append(element('small', '', `RSA-3072 · Ed25519 · نسل ${faNumber(key.generation)} · ${keyStatusLabel(key.status)}`));
      homeRow.appendChild(homeMain);
      home.appendChild(homeRow);

      const option = userText('option', key.reminder);
      option.value = key.uuid;
      $('share-keyset-select').appendChild(option);
      const oldOption = userText('option', key.reminder); oldOption.value = key.uuid;
      const newOption = userText('option', key.reminder); newOption.value = key.uuid;
      if (key.status === 'historical') $('transition-old').appendChild(oldOption);
      if (key.status === 'active') $('transition-new').appendChild(newOption);
      if (key.status === 'active') {
        const rotateOption = userText('option', key.reminder); rotateOption.value = key.uuid;
        $('rotate-old-select').appendChild(rotateOption);
      }
    }
    if (state.selected_keyset_uuid) {
      $('share-keyset-select').value = state.selected_keyset_uuid;
      $('rotate-old-select').value = state.selected_keyset_uuid;
      $('transition-new').value = state.selected_keyset_uuid;
    }
    if (!state.keysets.length) {
      list.append(element('div', 'empty-state', 'دسته‌کلیدی وجود ندارد.'));
      home.append(element('div', 'empty-state', 'دسته‌کلیدی وجود ندارد.'));
    }
  }

  function renderContacts() {
    const list = $('contact-list'); list.replaceChildren();
    const self = element('div', 'contact-row local-self');
    self.append(element('div', 'key-main'));
    self.firstChild.append(state.active_account_reminder ? userText('b', state.active_account_reminder) : element('b', '', 'حساب فعال'), element('small', 'tag tag-green', 'خودم'));
    list.append(self);
    for (const account of (state.local_accounts || [])) {
      const row = element('div', 'contact-row local-account');
      const main = element('div', 'key-main');
      main.append(userText('b', account.reminder));
      main.append(element('small', 'tag', 'حساب هم‌دستگاه'));
      if (account.fingerprint) main.append(element('small', 'fingerprint', account.fingerprint));
      const pick = element('button', 'button button-outline button-small', 'گزینش برای پیام');
      pick.addEventListener('click', () => { showPage('message'); const box = $('message-recipients').querySelector(`input[value="${account.uuid}"]`); if (box) { setMode('message', 'recipients'); box.checked = true; box.dispatchEvent(new Event('change', { bubbles: true })); } });
      row.append(main, pick); list.append(row);
    }
    for (const contact of state.contacts) {
      const row = element('div', 'contact-row');
      const main = element('div', 'key-main');
      main.append(userText('b', contact.reminder));
      main.append(element('small', 'fingerprint', contact.fingerprint));
      main.append(element('small', 'muted', `وضعیت کلید کنونی: ${keyStatusLabel(contact.status || 'active')}`));
      const versions = contact.key_versions?.length ? contact.key_versions : [{fingerprint:contact.fingerprint, status:contact.status || 'active', generation:contact.generation || 1}];
      for (const original of versions) {
        const version = {...original};
        if (version.fingerprint === contact.fingerprint) version.status = contact.status || 'active';
        const line = element('div', 'key-version-row');
        line.append(element('small', 'key-version', `نسل ${faNumber(version.generation)} · ${keyStatusLabel(version.status)} · ${version.fingerprint || 'اثر انگشت در دسترس نیست'}`));
        if (version.fingerprint && version.status !== 'revoked') {
          const actions = element('span', 'key-actions');
          const deprecate = element('button', 'button button-quiet button-small', 'منسوخ');
          deprecate.disabled = version.status === 'deprecated';
          deprecate.addEventListener('click', async () => {
            if (!await askConfirm('منسوخ‌کردن کلید مخاطب', `کلید ${version.fingerprint} دیگر برای پیام تازه پذیرفته نشود؟ تاریخچه برای وارسی امضا باقی می‌ماند.`)) return;
            try { state = (await api('/api/contacts/key-status', {uuid:contact.uuid, fingerprint:version.fingerprint, status:'deprecated'})).state; renderState(); toast('کلید مخاطب منسوخ شد و در تاریخچه باقی ماند.'); }
            catch (error) { toast(errorText(error), 'error'); }
          });
          const revoke = element('button', 'button button-quiet button-small', 'باطل');
          revoke.addEventListener('click', async () => {
            if (!await askConfirm('باطل‌سازی کلید مخاطب', `کلید ${version.fingerprint} باطل شود؟ این کلید حذف نمی‌شود و تنها برای وارسی پیام‌های تاریخی می‌ماند.`)) return;
            try { state = (await api('/api/contacts/key-status', {uuid:contact.uuid, fingerprint:version.fingerprint, status:'revoked'})).state; renderState(); toast('کلید مخاطب باطل شد؛ تاریخچهٔ آن نگه داشته شد.'); }
            catch (error) { toast(errorText(error), 'error'); }
          });
          actions.append(deprecate, revoke); line.append(actions);
        }
        main.append(line);
      }
      if (contact.description) main.append(userText('small', contact.description));
      const del = element('button', 'button button-quiet button-small', 'حذف مخاطب');
      del.addEventListener('click', async () => {
        if (!await askConfirm('حذف مخاطب', `کلید عمومی ${contact.reminder} از این خزانه برداشته شود؟ این کار فقط با تأیید دستی انجام می‌شود.`)) return;
        state = (await api('/api/contacts/delete', { uuid: contact.uuid })).state; renderState(); toast('مخاطب از دفترچهٔ این حساب حذف شد.');
      });
      row.append(main, del); list.append(row);
    }
  }

  function renderGroups() {
    const list = $('group-list'); list.replaceChildren();
    for (const group of state.groups) {
      const row = element('div', 'contact-row');
      const main = element('div', 'key-main');
      main.append(userText('b', group.name));
      main.append(element('small', '', `${faNumber(group.members)} عضو · اطلاعات گروه فقط در خزانهٔ همین دستگاه نگهداری می‌شود.`));
      const del = element('button', 'button button-quiet button-small', 'حذف');
      del.addEventListener('click', async () => {
        if (!await askConfirm('حذف گروه', `گروه ${group.name} حذف شود؟`)) return;
        state = (await api('/api/groups/delete', { uuid: group.uuid })).state; renderState(); toast('گروه حذف شد.');
      });
      row.append(main, del); list.appendChild(row);
    }
    if (!state.groups.length) list.append(element('div', 'empty-state', 'هنوز گروهی ساخته نشده است.'));
  }

  function searchKey(value) {
    return value.normalize('NFKC').toLowerCase()
      .replace(/[يى]/g, 'ی').replace(/ك/g, 'ک')
      .replace(/[۰-۹٠-٩]/g, digit => String(digit.charCodeAt(0) & 15))
      .replace(/[\u064B-\u065F\u0670\u0640]/g, '').replace(/[\u200C\u200D\s]+/g, ' ').trim();
  }

  function filterRecipients(prefix) {
    const query = searchKey($(prefix + '-recipient-search').value);
    const list = $(prefix + '-recipients');
    let matches = 0;
    for (const row of list.querySelectorAll('.select-row')) {
      const match = searchKey(row.textContent).includes(query);
      // A filter must never conceal who will receive the package.
      row.classList.toggle('hidden', !match && !row.querySelector('input').checked);
      if (match) matches++;
    }
    list.querySelector('.no-matches')?.remove();
    if (query && !matches) list.append(element('p', 'no-matches micro-note', 'گیرنده‌ای با این نام پیدا نشد.'));
  }

  function renderRecipientSelections() {
    for (const target of ['message-recipients', 'file-recipients']) {
      const container = $(target);
      const previous = new Set(selectedRecipients(target));
      const search = $(target.replace('-recipients', '-recipient-search'));
      search.classList.add('hidden');
      search.value = '';
      container.replaceChildren();
      const locals = state.local_accounts || [];
      if (!state.contacts.length && !state.groups.length && !locals.length) {
        if (previous.size) invalidateEncryptedOutput(target.split('-')[0]);
        container.classList.add('empty-hint');
        container.textContent = 'هنوز مخاطبی ندارید.';
        continue;
      }
      container.classList.remove('empty-hint');
      for (const account of locals) {
        const label = element('label', 'select-row');
        const input = document.createElement('input'); input.type = 'checkbox'; input.value = account.uuid;
        input.disabled = (account.key_status || 'active') !== 'active';
        label.append(input, userText('span', account.reminder), element('small', '', 'حساب هم‌دستگاه')); container.append(label);
      }
      for (const contact of state.contacts) {
        const label = element('label', 'select-row');
        const input = document.createElement('input'); input.type = 'checkbox'; input.value = contact.uuid;
        const unavailable = (contact.status || 'active') !== 'active'; input.disabled = unavailable;
        const detail = unavailable ? `کلید ${keyStatusLabel(contact.status)}` : contact.fingerprint.slice(0, 19) + '…';
        label.append(input, userText('span', contact.reminder), element('small', '', detail)); container.append(label);
      }
      for (const group of state.groups) {
        const label = element('label', 'select-row');
        const input = document.createElement('input'); input.type = 'checkbox'; input.value = group.uuid; input.dataset.group = '1';
        const groupLabel = element('span', '', 'گروه: ');
        groupLabel.append(userText('bdi', group.name));
        label.append(input, groupLabel, element('small', '', `${faNumber(group.members)} عضو`)); container.append(label);
      }
      for (const box of container.querySelectorAll('input')) {
        if (!box.disabled && previous.delete(box.value)) box.checked = true;
      }
      search.classList.toggle('hidden', container.children.length < 4);
      if (previous.size) invalidateEncryptedOutput(target.split('-')[0]);
    }
    updateRecipientGuide('message');
    updateRecipientGuide('file');
  }

  function updateRecipientGuide(prefix) {
    const count = selectedRecipients(`${prefix}-recipients`).length;
    const own = $(`${prefix}-include-self`).checked;
    const guide = $(`${prefix}-recipient-guide`);
    if (count) {
      guide.textContent = faNumber(count) + ' انتخاب از فهرست' + (own ? ' و این حساب' : '');
    } else {
      guide.textContent = own ? 'گیرندهٔ انتخابی شما همین حساب است.' : 'یک گیرنده یا همین حساب را انتخاب کنید.';
    }
    guide.classList.toggle('needs-recipient', !count && !own);
    const list = $(`${prefix}-recipients`);
    if (count || own) {
      clearFieldError(list);
    }
  }

  function validateEncryptionForm(prefix) {
    const mode = getCurrentMode(prefix);
    if (mode === 'recipients' && !selectedRecipients(`${prefix}-recipients`).length && !$(`${prefix}-include-self`).checked) {
      showFieldError(`${prefix}-recipients`, 'دست‌کم یک گیرنده یا همین حساب را انتخاب کنید.');
      return false;
    }
    if (mode === 'password') {
      const password = $(`${prefix}-password`).value;
      if (!password) { showFieldError(`${prefix}-password`, 'گذرواژهٔ بسته را وارد کنید.'); return false; }
      if (password !== $(`${prefix}-password-confirm`).value) {
        showFieldError(`${prefix}-password-confirm`, 'دو گذرواژهٔ بسته یکسان نیستند.'); return false;
      }
    }
    return true;
  }

  function focusResult(prefix) {
    const output = $(prefix + '-output');
    if (!output.closest('.page-section.active')) return;
    $(prefix + '-result-heading').focus({preventScroll:true});
    output.scrollIntoView({block:'start'});
  }

  function invalidateEncryptedOutput(prefix) {
    inputVersion[prefix]++;
    $(`${prefix}-output`).classList.add('hidden');
    if (prefix === 'message') {
      lastMessageArmor = ''; lastMessageBytes = ''; lastMessageMode = null;
      $('message-output-text').value = '';
      $('message-save-status').textContent = '';
    } else {
      lastFileContainer = null;
    }
  }

  function renderGroupMembers() {
    const container = $('group-members'); container.replaceChildren();
    if (!state.contacts.length) {
      container.classList.add('empty-hint'); container.textContent = 'ابتدا حداقل یک مخاطب وارد کنید.'; return;
    }
    container.classList.remove('empty-hint');
    for (const contact of state.contacts) {
      const label = element('label', 'select-row');
      const input = document.createElement('input'); input.type = 'checkbox'; input.value = contact.uuid;
      label.append(input, userText('span', contact.reminder)); container.append(label);
    }
  }

  function showPage(name, {focus = false} = {}) {
    if (!state?.unlocked && name !== 'home') { toast('ابتدا حساب را باز کنید.', 'error'); return; }
    $('toast-region').replaceChildren();
    document.querySelectorAll('.page-section').forEach(section => section.classList.toggle('active', section.id === `page-${name}`));
    document.querySelectorAll('.nav-item').forEach(button => button.classList.toggle('active', button.dataset.page === name));
    const titles = {home:'نمای کلی',message:'پیام امن',files:'پرونده و پوشه',decrypt:'رمزگشایی و بررسی',keys:'دسته‌کلیدها',contacts:'مخاطبان',groups:'گروه‌ها',backup:'پشتیبان‌گیری و انتقال',tools:'نوشته و اثرانگشت',plugins:'افزونه‌ها',audit:'گزارش و نشست‌ها'};
    $('page-title').textContent = L(titles[name] || 'کلید');
    if (!operationStarted) $('operation-monitor').classList.add('hidden');
    const mobileMenuOpen = $('menu-toggle').getAttribute('aria-expanded') === 'true';
    $('menu-toggle').setAttribute('aria-expanded', 'false');
    document.body.classList.remove('menu-open');
    if (mobileMenuOpen || focus) $('page-title').focus({preventScroll:true});
    document.querySelectorAll('.nav-item, [data-current-page]').forEach(button => {
      if ((button.dataset.page || button.dataset.currentPage) === name) button.setAttribute('aria-current', 'page');
      else button.removeAttribute('aria-current');
    });
    window.scrollTo(0, 0);
    pluginPanel.setPage(name, sessionId);
    if (name === 'home') { loadRecentActivity(); loadPluginSummary(); }
    if (name === 'audit') { loadSessions().then(renderSessions).catch(error => toast(errorText(error), 'error')); loadAudit().catch(error => toast(errorText(error), 'error')); }
    api('/api/audit/event', {action:'ui.navigate', section:name}).catch(() => {});
  }

  // میانبرها فقط نام بخش‌ها را می‌جویند؛ هیچ محتوایی از حساب خوانده نمی‌شود.
  // Search static navigation labels only, never account data.
  function initPalette() {
    const dialog = $('command-palette'), input = $('palette-search'), results = $('palette-results');
    let opener = null;
    const pages = [
      ['home','i-home','نمای کلی','خانه dashboard'],['message','i-message','ساخت پیام امن','متن رمزنگاری message encrypt'],
      ['files','i-files','رمزنگاری پرونده و پوشه','پرونده پیوست file folder'],['decrypt','i-decrypt','بازکردن بسته','رمزگشایی بررسی امضا decrypt open'],
      ['keys','i-keys','دسته‌کلیدها','هویت کلید key identity'],['contacts','i-contacts','مخاطبان','گیرنده contacts'],
      ['groups','i-groups','گروه‌ها','گیرندگان groups'],['backup','i-backup','پشتیبان‌گیری و انتقال','بازیابی backup restore'],
      ['tools','i-inspect','نوشته و اثرانگشت','ابزار کدگذاری نویسه‌گردانی شمارش هش hash sha256 tools base58 base64'],
      ['plugins','i-plugins','افزونه‌ها','plugin افزونه'],['audit','i-audit','گزارش و نشست‌ها','رویداد activity sessions log'],
    ];

    function render() {
      const words = searchKey(input.value).split(' ').filter(Boolean);
      const filtered = pages.filter(([, , title, aliases]) => words.every(word => searchKey(title + ' ' + aliases).includes(word)));
      results.replaceChildren();
      $('palette-count').textContent = L(filtered.length ? faNumber(filtered.length) + ' بخش پیدا شد.' : 'بخشی با این نام پیدا نشد.');
      for (const [id, iconId, title] of filtered) {
        const item = element('li'), button = element('button','palette-result');
        button.type = 'button';
        const icon = element('span','palette-icon');
        icon.setAttribute('aria-hidden','true');
        icon.innerHTML = `<svg class="icon" viewBox="0 0 24 24"><use href="#${iconId}"/></svg>`;
        button.append(icon, element('span','',title));
        button.addEventListener('click', () => { opener = null; dialog.close(); showPage(id, {focus:true}); });
        item.append(button); results.append(item);
      }
    }
    function open() {
      if (!state?.unlocked || document.querySelector('dialog[open]')) return false;
      opener = document.activeElement; input.value = ''; render(); dialog.showModal(); input.focus(); return true;
    }
    $('open-palette').addEventListener('click', open);
    $('close-palette').addEventListener('click', () => dialog.close());
    dialog.addEventListener('close', () => { input.value = ''; if (opener?.isConnected) opener.focus(); opener = null; });
    input.addEventListener('input', render);
    dialog.addEventListener('keydown', event => {
      if (event.isComposing) return;
      if (event.key === 'Escape') { event.preventDefault(); dialog.close(); return; }
      const items = [...results.querySelectorAll('button')], current = items.indexOf(document.activeElement);
      if (!items.length) return;
      if (['ArrowDown','ArrowUp'].includes(event.key)) {
        event.preventDefault();
        const target = event.key === 'ArrowDown' ? (current+1) % items.length : (current <= 0 ? items.length-1 : current-1);
        items[target].focus();
      } else if (event.key === 'Enter' && event.target === input) { event.preventDefault(); items[0].click(); }
    });
    document.addEventListener('keydown', event => {
      if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey || event.repeat) return;
      if ((event.ctrlKey || event.metaKey) && (event.code === 'KeyK' || event.key.toLowerCase() === 'k') && open()) event.preventDefault();
    });
  }

  async function loadSessions() { sessions = tabSessions((await api('/api/sessions/list')).sessions); return sessions; }
  function renderSessions() {
    const root = $('session-list'); root.replaceChildren();
    if (!sessions.length) { root.append(element('div', 'empty-state', 'نشست بازی وجود ندارد.')); return; }
    for (const item of sessions) {
      const row = element('div', 'contact-row');
      const info = element('div', 'key-main');
      info.append(item.account ? userText('b', item.account) : element('b', '', 'حساب بدون نام'));
      info.append(element('small', 'muted', item.session_id === sessionId ? 'نشست فعلی' : 'نشست باز'));
      const button = element('button', 'button button-quiet button-small', 'خاتمهٔ نشست');
      button.addEventListener('click', async () => { if (!await askConfirm('خاتمهٔ نشست', `نشست حساب «${item.account}» قفل شود؟`)) return; await api('/api/sessions/lock', {session_id:item.session_id}); await loadSessions(); renderSessions(); await refreshState(); toast('نشست انتخاب‌شده قفل شد.'); });
      row.append(info, button); root.append(row);
    }
  }
  async function loadAudit() {
    const query = encodeURIComponent($('audit-search')?.value || '');
    const result = await api(`/api/audit/list?limit=500&q=${query}`);
    const root = $('audit-list'); root.replaceChildren();
    if (!result.events?.length) { root.append(element('div', 'empty-state', 'رویدادی برای نمایش نیست.')); return; }
    for (const event of result.events) {
      const row = element('div', 'audit-event');
      const time = element('time', '', new Date(event.timestamp).toLocaleString(numLocale()));
      const operation = element('span', 'event-action');
      operation.append(element('b', '', operationLabel(event.operation)));
      operation.append(element('small', 'technical-term', `(${event.section})`));
      const resultText = element('span', `event-result ${event.result === 'success' ? 'ok' : 'bad'}`, event.result === 'success' ? 'موفق' : 'ناموفق');
      row.append(time, operation, resultText); root.append(row);
    }
  }

  function setMode(prefix, mode) {
    const root = $(`${prefix}-mode`);
    if (getCurrentMode(prefix) !== mode) invalidateEncryptedOutput(prefix);
    root.querySelectorAll('button').forEach(button => {
      const selected = button.dataset.mode === mode;
      button.classList.toggle('selected', selected);
      button.setAttribute('aria-pressed', String(selected));
    });
    $(`${prefix}-recipient-options`).classList.toggle('hidden', mode !== 'recipients');
    $(`${prefix}-password-options`).classList.toggle('hidden', mode !== 'password');
  }

  function selectedRecipients(id) {
    return [...$(id).querySelectorAll('input[type=checkbox]:checked')].map(input => input.value);
  }

  function getCurrentMode(prefix) {
    return $(`${prefix}-mode`).querySelector('button.selected')?.dataset.mode || 'recipients';
  }


  function setWizardStep(step) {
    clearInlineErrors();
    wizardStep = step;
    document.querySelectorAll('.wizard-panel').forEach(panel => panel.classList.toggle('active', Number(panel.dataset.step) === step));
    $('wizard-step').textContent = `گام ${faNumber(step)} از ۳`;
    $('wizard-progress').style.width = `${step * 33.333}%`;
    $('wizard-back').classList.toggle('hidden', step === 1);
    $('wizard-next').classList.toggle('hidden', step === 3);
    $('wizard-create').classList.toggle('hidden', step !== 3);
    const focusId = ['account-reminder', 'account-password', 'wizard-create'][step - 1];
    $(focusId).focus();
    if (step === 3) $('summary-reminder').textContent = $('account-reminder').value;
  }

  function askConfirm(title, copy) {
    return new Promise(resolve => {
      $('confirm-title').textContent = title;
      $('confirm-copy').textContent = copy;
      const dialog = $('confirm-dialog');
      const yes = $('confirm-yes'); const no = $('confirm-cancel');
      function finish(value) {
        yes.removeEventListener('click', onYes);
        no.removeEventListener('click', onNo);
        dialog.removeEventListener('cancel', onCancel);
        dialog.close();
        resolve(value);
      }
      const onYes = () => finish(true);
      const onNo = () => finish(false);
      const onCancel = event => { event.preventDefault(); finish(false); };
      yes.addEventListener('click', onYes);
      no.addEventListener('click', onNo);
      dialog.addEventListener('cancel', onCancel);
      dialog.showModal();
    });
  }

  async function getCurrentContainerBytes() {
    if (selectedContainer) {
      if (4 * Math.ceil(selectedContainer.size / 3) >= 600 * 1024 * 1024)
        throw new Error('حجم بسته از سقف وب بیشتر است. برای بازکردن آن از خط فرمان استفاده کنید.');
      return new Uint8Array(await selectedContainer.arrayBuffer());
    }
    const text = $('decrypt-text').value.trim();
    if (!text) throw new Error('پرونده یا نوشتهٔ رمزشده را انتخاب کنید.');
    if (text.startsWith('-----') || text.endsWith('-----')) return text;
    const body = text.replace(/\s/g, '');
    let binary;
    try { binary = atob(body); }
    catch { throw new Error('نوشتهٔ رمزشده معتبر نیست. پیام کامل را دوباره بچسبانید.'); }
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
    return bytes;
  }

  function containerRequest(raw) {
    if (typeof raw === 'string') return { encoding: 'text', data: raw };
    let binary = '';
    for (let i = 0; i < raw.length; i += 0x8000) binary += String.fromCharCode(...raw.subarray(i, i + 0x8000));
    return { encoding: 'base64', data: btoa(binary) };
  }

  function showInspect(result) {
    const box = $('inspect-output'); box.replaceChildren(); box.classList.remove('hidden');
    const rows = [
      ['قالب', result.format], ['روش رمزنگاری', result.mode], ['اندازهٔ بسته', `${result.file_size.toLocaleString(numLocale())} بایت`],
      ['امضا', result.signed ? (result.signature_valid ? 'معتبر' : 'نامعتبر') : 'بدون امضا'],
      ['اثر انگشت کلید امضا', result.signer_fingerprint || '—'], ['فرادادهٔ خصوصی', 'پنهان؛ بدون رمزگشایی قابل‌خواندن نیست'],
    ];
    for (const [label, value] of rows) {
      const row = element('div', 'inspect-row');
      const content = element('b', result.signed && label === 'امضا' ? (result.signature_valid ? 'ok' : 'bad') : '', value);
      if (label === 'اثر انگشت کلید امضا') content.classList.add('fingerprint');
      row.append(element('span', 'muted', label), content);
      box.append(row);
    }
    if (result.public_note) {
      const note = element('div', 'public-note-output', 'یادداشت همگانی: ');
      note.append(userText('bdi', result.public_note));
      box.append(note);
    }
  }

  function setFileList(files) {
    invalidateEncryptedOutput('file');
    fileEntries = [...files];
    if (fileEntries.length) {
      clearFieldError($('file-input'));
    }
    const box = $('selected-files'); box.replaceChildren();
    box.classList.toggle('hidden', !fileEntries.length);
    $('clear-files').classList.toggle('hidden', !fileEntries.length);
    $('file-selection-status').textContent = fileEntries.length ?
      faNumber(fileEntries.length) + ' پرونده · ' + faNumber(fileEntries.reduce((sum, file) => sum + file.size, 0) / 1048576, 2) + ' مِبی‌بایت' : 'هنوز پرونده‌ای برگزیده نشده است.';
    for (const [index, file] of fileEntries.slice(0, 60).entries()) {
      const row = element('div', 'file-line');
      const path = file.webkitRelativePath || file.name;
      const name = element('span', 'file-name');
      name.append(element('bdi', '', path));
      if (index === 0) name.append(' ', element('span','tag tag-green','پروندهٔ اصلی'));
      row.append(name, element('span', '', `${faNumber((file.size / 1024), 1)} کیبی‌بایت`));
      box.append(row);
    }
    if (fileEntries.length > 60) box.append(element('small', '', `و ${faNumber(fileEntries.length - 60)} پرونده دیگر…`));
  }

  function errorText(error) {
    if (error?.name === 'AbortError') return 'عملیات لغو شد.';
    if (error?.name === 'NotAllowedError') return 'اجازهٔ دسترسی داده نشد. مجوز مرورگر را بررسی کنید.';
    if (error?.name === 'NotFoundError') return 'پرونده یا پوشه پیدا نشد. دوباره انتخاب کنید.';
    if (error?.name === 'QuotaExceededError') return 'فضای ذخیره‌سازی کافی نیست. فضای خالی دستگاه را بررسی کنید.';
    if (error?.name === 'NotReadableError') return 'خواندن پرونده ممکن نیست. دوباره آن را انتخاب کنید.';
    if (error?.message && /\p{Script=Arabic}/u.test(error.message)) return error.message;
    return 'عملیات انجام نشد. ورودی‌ها را بررسی کنید و دوباره تلاش کنید.';
  }

  function clearFile(input) {
    input.value = '';
    input.dispatchEvent(new Event('change', {bubbles: true}));
  }

  function installPersianControls() {
    // Keep the native input for keyboard, screen reader and file picker support.
    const singleFiles = document.querySelectorAll('input[type=file]:not([multiple]):not([hidden])');
    for (const input of singleFiles) {
      const row = element('div', 'file-picker');
      const picker = element('span', 'file-picker-action', 'گزینش پرونده');
      const name = element('span', 'file-picker-name');
      const clear = element('button', 'file-picker-clear', 'حذف انتخاب');
      clear.type = 'button';
      name.id = input.id + '-name';
      name.setAttribute('role', 'status');
      input.title = 'گزینش پرونده';
      input.setAttribute('aria-describedby', name.id);
      input.before(row);
      picker.append(input);
      row.append(picker, name, clear);
      const sync = () => {
        const file = input.files[0];
        name.replaceChildren(file ? userText('bdi', file.name) : 'پرونده‌ای برگزیده نشده است');
        clear.hidden = !file;
      };
      input.addEventListener('change', sync);
      input.form?.addEventListener('reset', () => queueMicrotask(sync));
      clear.addEventListener('click', () => {
        clearFile(input);
        input.focus();
      });
      sync();
    }
    // Browser-native validation bubbles otherwise follow the OS language.
    document.addEventListener('invalid', event => {
      const input = event.target;
      if (!(input instanceof HTMLInputElement) || !input.id) return;
      event.preventDefault();
      if (input.form?.querySelector(':invalid') === input) {
        const message = input.validity.tooShort ? 'دست‌کم ' + faNumber(input.minLength) + ' نویسه وارد کنید.' :
          input.validity.valueMissing ? 'این کادر را پر کنید.' : 'مقدار این کادر را بررسی کنید.';
        showFieldError(input.id, message);
      }
    }, true);
    document.addEventListener('reset', event => {
      event.target.querySelectorAll('.field-invalid').forEach(clearFieldError);
    });
  }

  function installPasswordToggles() {
    document.querySelectorAll('input[type="password"]').forEach(input => {
      if (input.dataset.toggleReady) return;
      input.dataset.toggleReady = '1';
      const wrapper = document.createElement('div'); wrapper.className = 'password-field';
      input.parentNode.insertBefore(wrapper, input); wrapper.appendChild(input);
      const toggle = element('button', 'password-toggle', 'نمایش');
      toggle.type = 'button'; toggle.setAttribute('aria-label', 'نمایش گذرواژه');
      toggle.setAttribute('aria-controls', input.id);
      function displayPassword(visible) {
        input.type = visible ? 'text' : 'password';
        toggle.textContent = visible ? 'پنهان' : 'نمایش';
        toggle.setAttribute('aria-label', visible ? 'پنهان‌کردن گذرواژه' : 'نمایش گذرواژه');
      }
      toggle.addEventListener('click', () => displayPassword(input.type === 'password'));
      input.form?.addEventListener('reset', () => displayPassword(false));
      input.closest('dialog')?.addEventListener('close', () => {
        input.value = '';
        displayPassword(false);
      });
      wrapper.appendChild(toggle);
    });
  }

  function installTools() {
    const output = $('tool-output'), input = $('tool-input');
    let revision = 0;
    function clear() {
      revision++;
      output.value = '';
      $('tool-copy').disabled = $('tool-reuse').disabled = true;
    }
    input.oninput = $('tool-encoding').onchange = $('tool-file').onchange = clear;
    for (const button of document.querySelectorAll('[data-tool]')) {
      button.onclick = async () => {
        clear();
        const current = revision, requested = sessionId, action = button.dataset.tool;
        try {
          let body;
          if (action === 'inspect-file') {
            const file = $('tool-file').files[0];
            if (!file) throw new Error('یک پرونده انتخاب کنید.');
            if (file.size > 2 * 1024 * 1024) throw new Error('پرونده بزرگ‌تر از ۲ مِبی‌بایت است.');
            body = { data: await fileToBase64(file) };
          } else {
            body = { text: input.value };
            if (action === 'encode' || action === 'decode') body.encoding = $('tool-encoding').value;
          }
          if (requested !== sessionId || current !== revision) return;
          const result = await api('/api/tools/' + action, body, requested);
          if (requested !== sessionId || current !== revision) return;
          if (action === 'stats') {
            const units = {characters:'نویسه', words:'واژه', lines:'سطر', bytes:'بایت'};
            output.value = Object.entries(units).map(([key, unit]) => `${faNumber(result[key])} ${L(unit)}`).join('\n');
          } else if (result.sha256) {
            output.value = `${result.sha256}\n${faNumber(result.size)} ${L('بایت')}`;
            if (result.kelid) output.value += `\n${L(result.kelid.label)} · ${L('نسخه')} ${faNumber(result.kelid.version)}`;
          } else output.value = result.text;
          $('tool-copy').disabled = $('tool-reuse').disabled = !output.value;
          output.focus();
        } catch (error) {
          if (requested === sessionId && current === revision) toast(errorText(error), 'error');
        }
      };
    }
    $('tool-copy').onclick = async () => {
      try { await navigator.clipboard.writeText(output.value); toast('نتیجه کپی شد.'); }
      catch { output.select(); toast('متن را با گزینهٔ کپی مرورگر بردارید.'); }
    };
    $('tool-reuse').onclick = () => { input.value = output.value; clear(); input.focus(); };
  }

  async function init() {
    for (const option of $('message-encoding').options) $('tool-encoding').append(option.cloneNode(true));
    initI18n();
    let pendingLanguage = Promise.resolve();
    function saveLanguage() {
      const language = getLanguage();
      pendingLanguage = pendingLanguage.then(() => api('/api/preferences/language', { language }))
        .catch(() => toast('زبان برگزیده برای بار بعد نگهداری نشد.', 'error'));
    }
    installGuide(L, faNumber, saveLanguage);
    installTools();
    installPasswordToggles();
    installPersianControls();
    installLargeTransfers({
      token: TOKEN, errorText, session: () => sessionId, files: () => fileEntries,
      revision: () => inputVersion.file,
      prepare() {
        if (!validateEncryptionForm('file')) return null;
        invalidateEncryptedOutput('file');
        const mode = getCurrentMode('file');
        return { mode, recipients: mode === 'recipients' ? selectedRecipients('file-recipients') : [],
          password: mode === 'password' ? $('file-password').value : '',
          sign: $('file-sign').checked, include_self: mode === 'recipients' && $('file-include-self').checked };
      },
    });
    document.addEventListener('input', event => {
      if (event.target.classList.contains('field-invalid')) clearFieldError(event.target);
    });
    $('message-text').addEventListener('input', event => {
      let count = 0;
      for (const character of event.target.value) count++;
      $('message-count').textContent = faNumber(count) + ' نویسه';
      $('clear-message').classList.toggle('hidden', !count);
    });
    $('clear-message').addEventListener('click', async () => {
      if (!await askConfirm('پاک کردن نوشتهٔ پیام', 'متن و خروجی پیام پاک شوند؟ تنظیمات و یادداشت‌ها باقی می‌مانند.')) return;
      $('message-text').value = '';
      $('message-text').dispatchEvent(new Event('input', {bubbles:true}));
      $('message-text').focus();
    });
    $('account-search').addEventListener('input', event => {
      const query = searchKey(event.target.value);
      let matches = 0;
      for (const row of $('existing-accounts').children) {
        const match = searchKey(row.querySelector('b').textContent).includes(query);
        row.classList.toggle('hidden', !match);
        if (match) matches++;
      }
      $('account-no-match').classList.toggle('hidden', matches > 0);
    });
    $('copy-decrypted').addEventListener('click', async () => {
      const field = $('decrypted-message');
      if (!await askConfirm('رونوشت نوشتهٔ رمزگشایی‌شده', 'برنامه‌های دیگر ممکن است به محتوای حافظهٔ کپی دسترسی داشته باشند. متن کپی شود؟')) return;
      if (!field.value || $('decrypt-output').classList.contains('hidden')) return;
      try {
        await navigator.clipboard.writeText(field.value);
        toast('نوشتهٔ پیام کپی شد.');
      } catch {
        field.focus();
        field.select();
        toast('متن انتخاب شد. از گزینهٔ کپی دستگاه استفاده کنید.');
      }
    });
    $('create-account-form').addEventListener('submit', event => {
      event.preventDefault();
      if (wizardStep < 3) $('wizard-next').click();
    });
    pluginPanel = createPluginPanel({ api, searchKey, errorText, askConfirm, element, userText, faNumber, saveBlob, toast });
    initPalette();
    $('menu-toggle').addEventListener('click', () => {
      const open = $('menu-toggle').getAttribute('aria-expanded') === 'true';
      $('menu-toggle').setAttribute('aria-expanded', String(!open));
      document.body.classList.toggle('menu-open', !open);
    });
    $('lang-toggle').addEventListener('click', () => { toggleLanguage(); saveLanguage(); });
    document.addEventListener('kelid-language', () => {
      updateServiceStatus(serviceStatus);
      renderDashboard();
      renderAccountSwitcher();
      const active = document.querySelector('.page-section.active')?.id.replace('page-', '') || 'home';
      if (active === 'home') { loadRecentActivity(); loadPluginSummary(); }
      if (active === 'audit') { loadAudit().catch(() => {}); loadSessions().then(renderSessions).catch(() => {}); }
      pluginPanel?.refreshLanguage();
    });
    document.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !document.querySelector('dialog[open]') && $('menu-toggle').getAttribute('aria-expanded') === 'true') {
        $('menu-toggle').setAttribute('aria-expanded', 'false');
        document.body.classList.remove('menu-open');
        $('menu-toggle').focus();
      }
    });
    $('unlock-dialog').addEventListener('close', () => {
      $('unlock-password').value = '';
      $('account-switcher').value = state?.account_uuid || '';
    });
    document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => showPage(button.dataset.page, {focus:true})));
    document.querySelectorAll('[data-go]').forEach(button => button.addEventListener('click', () => showPage(button.dataset.go, {focus:true})));
    document.querySelectorAll('.segmented').forEach(root => root.querySelectorAll('button').forEach(button => button.addEventListener('click', () => setMode(root.id.replace('-mode',''), button.dataset.mode))));
    for (const prefix of ['message', 'file']) {
      const section = $(`page-${prefix === 'file' ? 'files' : 'message'}`);
      const form = section.querySelector('.form-layout');
      const publicNote = $(prefix + '-public-note');
      publicNote.addEventListener('input', () => {
        const summary = publicNote.closest('details').querySelector('summary');
        summary.classList.toggle('has-public-note', Boolean(publicNote.value));
        summary.textContent = publicNote.value ? 'یادداشت همگانی رمز نمی‌شود' : 'افزودن یادداشت (اختیاری)';
      });
      const search = $(prefix + '-recipient-search');
      form.addEventListener('input', event => {
        if (event.target === search) filterRecipients(prefix);
        else invalidateEncryptedOutput(prefix);
      });
      form.addEventListener('change', event => {
        if (event.target === search) return;
        if (search.value) filterRecipients(prefix);
        invalidateEncryptedOutput(prefix);
        updateRecipientGuide(prefix);
      });
    }

    $('start-create').addEventListener('click', () => openCreateAccount().catch(error => toast(errorText(error), 'error')));
    $('new-account').addEventListener('click', () => openCreateAccount().catch(error => toast(errorText(error), 'error')));
    $('account-switcher').addEventListener('change', async event => {
      const uuid = event.target.value;
      if (!uuid) return;
      const target = state.accounts.find(item => item.uuid === uuid);
      if (target) { await openUnlock(target.reminder, uuid).catch(error => toast(errorText(error), 'error')); api('/api/audit/event', {action:'ui.account_switch',section:'home'}).catch(() => {}); }
    });
    $('suggest-account-reminder').addEventListener('click', async () => { $('account-reminder').value = (await api('/api/state')).reminder_suggestion; });
    $('suggest-key-reminder').addEventListener('click', async () => { $('new-key-reminder').value = (await api('/api/state')).reminder_suggestion; });
    $('suggest-rotate-reminder').addEventListener('click', async () => { $('rotate-key-reminder').value = (await api('/api/state')).reminder_suggestion; });
    $('wizard-cancel').addEventListener('click', () => $('create-dialog').close());
    $('wizard-back').addEventListener('click', () => setWizardStep(Math.max(1, wizardStep - 1)));
    $('wizard-next').addEventListener('click', async () => {
      if (wizardStep === 1) {
        if (!$('account-reminder').value.trim()) return showFieldError('account-reminder', 'نام یادآور را وارد کنید.');
        if (!$('reminder-guide-read').checked) return showInlineError('مطالعهٔ راهنمای نام‌گذاری را تأیید کنید.', $('create-dialog').querySelector('.wizard-panel.active'));
        setWizardStep(2);
      } else if (wizardStep === 2) {
        const password = $('account-password').value;
        let check;
        try { check = await api('/api/password/check', { password }); }
        catch (error) { return showFieldError('account-password', errorText(error)); }
        if (wizardStep !== 2 || password !== $('account-password').value) return;
        if (!check.minimum_ok) return showFieldError('account-password', 'گذرواژه باید دست‌کم ۱۲ نویسه داشته باشد.');
        if (check.common) return showFieldError('account-password', 'این گذرواژه رایج است؛ گذرواژهٔ دیگری انتخاب کنید.') ;
        if (check.score < 3) return showFieldError('account-password', 'قدرت گذرواژه کافی نیست؛ عبارت طولانی‌تر و متنوع‌تری انتخاب کنید.') ;
        if (password !== $('account-password-confirm').value) return showFieldError('account-password-confirm', 'دو گذرواژه یکسان نیستند.') ;
        if (!$('remembered-password').checked) return showInlineError('تأیید کنید گذرواژه را به خاطر سپرده‌اید.', $('create-dialog').querySelector('.wizard-panel.active'));
        setWizardStep(3);
      }
    });
    $('account-password').addEventListener('input', async () => {
      const value = $('account-password').value;
      try {
        const result = await api('/api/password/check', { password: value });
        if (value !== $('account-password').value) return;
        $('password-strength-bar').style.width = `${Math.max(4, result.score * 20)}%`;
        $('password-strength-bar').style.background = result.common ? '#E35D5D' : (result.score >= 4 ? '#39FF88' : '#E8B55A');
        $('password-strength-text').textContent = `${result.label} · حداقل ۱۲ نویسه`;
      } catch { /* do not interrupt typing */ }
    });
    $('wizard-create').addEventListener('click', async () => {
      const button = $('wizard-create'); setBusy(button, true, 'در حال تولید کلیدها…');
      try {
        const nextSession = freshSessionId();
        const result = await api('/api/accounts/create', {
          reminder: $('account-reminder').value.trim(), description: $('account-description').value,
          password: $('account-password').value, password_confirmation: $('account-password-confirm').value,
          read_reminder_guide: $('reminder-guide-read').checked, remembered_password: $('remembered-password').checked,
        }, nextSession);
        setSessionId(nextSession);
        state = result.state; $('create-dialog').close(); await refreshState(); showPage('home'); toast('حساب و دسته‌کلید پیش‌فرض ساخته شد.');
        ['account-password','account-password-confirm'].forEach(id => $(id).value = '');
      } catch (error) { toast(errorText(error), 'error'); }
      finally { setBusy(button, false); }
    });
    $('unlock-cancel').addEventListener('click', () => $('unlock-dialog').close());
    $('unlock-form').addEventListener('submit', async event => {
      event.preventDefault();
      if ($('unlock-submit').disabled) return;
      const button = $('unlock-submit'); setBusy(button, true, 'در حال گشودن خزانه…');
      try {
        const nextSession = freshSessionId();
        state = (await api('/api/accounts/unlock', { reminder: unlockReminder, password: $('unlock-password').value }, nextSession)).state;
        setSessionId(nextSession);
        $('unlock-dialog').close(); $('unlock-password').value = ''; await refreshState(); showPage('home'); toast('حساب باز شد؛ نشست‌های دیگر دست‌نخورده ماندند.');
      } catch (error) { toast(errorText(error), 'error'); }
      finally { setBusy(button, false); }
    });
    $('lock-button').addEventListener('click', async () => {
      if (!await askConfirm('قفل کردن حساب', 'فرم‌ها و نتیجه‌های باز از این صفحه پاک می‌شوند. حساب قفل شود؟')) return;
      try {
        await api('/api/accounts/lock', {});
        setSessionId(freshSessionId());
        document.body.hidden = true;
        window.location.reload();
      } catch (error) { toast(errorText(error), 'error'); }
    });
    $('rename-keyset-cancel').addEventListener('click', () => $('rename-keyset-dialog').close());
    $('rename-keyset-submit').addEventListener('click', async () => {
      try {
        state = (await api('/api/keysets/rename', {uuid:$('rename-keyset-dialog').dataset.keysetUuid, reminder:$('rename-keyset-reminder').value, description:$('rename-keyset-description').value})).state;
        $('rename-keyset-dialog').close(); renderState(); toast('یادآور دسته‌کلید به‌روزرسانی شد.');
      } catch (error) { $('rename-keyset-error').textContent = errorText(error); }
    });
    $('refresh-sessions').addEventListener('click', () => loadSessions().then(renderSessions).catch(error => toast(errorText(error), 'error')));
    $('refresh-audit').addEventListener('click', () => loadAudit().catch(error => toast(errorText(error), 'error')));
    $('search-audit').addEventListener('click', () => loadAudit().catch(error => toast(errorText(error), 'error')));
    $('choose-output-dir').addEventListener('click', async () => {
      try {
        if (!window.showDirectoryPicker) throw new Error('این مرورگر گزینش مستقیم پوشه را پشتیبانی نمی‌کند؛ هنگام ذخیره از پنجرهٔ گزینش پرونده بهره ببرید.');
        fileOutputDirectory = await window.showDirectoryPicker({mode:'readwrite'});
        $('output-location').textContent = `پوشهٔ مقصد برگزیده شد: ${fileOutputDirectory.name}`;
        api('/api/audit/event', {action:'ui.file_destination_select',section:'files'}).catch(() => {});
      } catch (error) { if (error.name !== 'AbortError') toast(errorText(error), 'error'); }
    });

    $('create-keyset').addEventListener('click', async () => {
      const button = $('create-keyset'); setBusy(button, true, 'در حال تولید کلیدهای مستقل…');
      try { state = (await api('/api/keysets/create', { reminder: $('new-key-reminder').value.trim(), description: $('new-key-description').value })).state; renderState(); toast('دسته‌کلید مستقل ساخته شد.'); $('new-key-description').value = ''; $('new-key-reminder').value = ''; }
      catch (error) { toast(errorText(error), 'error'); } finally { setBusy(button, false); }
    });
    $('rotate-keyset').addEventListener('click', async () => {
      try {
        const oldId = $('rotate-old-select').value;
        const reminder = $('rotate-key-reminder').value.trim();
        if (!oldId || !reminder) throw new Error('دسته‌کلید قدیمی و نام یادآور نسل تازه را مشخص کنید.');
        if (!await askConfirm('به‌روزرسانی نسل کلید', 'نسل قبلی حفظ و برای عملیات جدید بازنشسته می‌شود. کلید تازه مستقل است و ارتباط عمومی با کلید قبلی فقط با بیانیهٔ جداگانه ایجاد خواهد شد.')) return;
        state = (await api('/api/keysets/rotate', { old_uuid: oldId, reminder, description: $('rotate-key-description').value })).state;
        renderState(); $('rotate-key-reminder').value = ''; $('rotate-key-description').value = '';
        toast('نسل تازه ساخته شد؛ نسل قبلی برای رمزگشایی و بررسی امضا حفظ شد.');
      } catch (error) { toast(errorText(error), 'error'); }
    });
    $('export-public-key').addEventListener('click', async () => {
      try { const saved = await downloadApiFile('/api/keysets/export-public', { uuid: state.selected_keyset_uuid }); toast(saved ? 'پروندهٔ کلید عمومی ذخیره و بازبینی شد.' : 'درخواست دریافت به مرورگر سپرده شد؛ پوشهٔ دریافت‌ها را بررسی کنید.'); } catch (error) { toast(errorText(error), 'error'); }
    });
    $('share-public-key').addEventListener('click', async () => {
      try { const saved = await downloadApiFile('/api/keysets/export-public', { uuid: $('share-keyset-select').value }); toast(saved ? 'پروندهٔ عمومی .kelid ذخیره و بازبینی شد.' : 'درخواست دریافت .kelid به مرورگر سپرده شد؛ پوشهٔ دریافت‌ها را بررسی کنید.'); } catch (error) { toast(errorText(error), 'error'); }
    });
    const exportDialog = $('export-dialog');
    let pendingExport = null;
    function openExport(privateKey) {
      const key = state.keysets.find(item => item.uuid === state.selected_keyset_uuid);
      if (privateKey && !key) return showInlineError('ابتدا دسته‌کلید را انتخاب کنید.');
      pendingExport = { privateKey, uuid: key?.uuid, session: sessionId };
      $('export-title').textContent = privateKey ? 'خروجی کلید خصوصی' : 'پشتیبان کامل حساب';
      $('export-target').textContent = `حساب «${state.active_account_reminder}»` +
        (privateKey ? ` · دسته‌کلید «${key.reminder}»` : ' · همهٔ دسته‌کلیدها، مخاطبان و گروه‌ها');
      $('export-error').textContent = '';
      exportDialog.showModal();
    }
    $('export-private-key').addEventListener('click', () => openExport(true));
    $('export-backup').addEventListener('click', () => openExport(false));
    $('export-cancel').addEventListener('click', () => exportDialog.close());
    exportDialog.addEventListener('close', () => {
      pendingExport = null;
      $('export-form').reset();
      $('export-error').textContent = '';
      setBusy($('export-submit'), false);
    });
    $('export-form').addEventListener('submit', async event => {
      event.preventDefault();
      const request = pendingExport;
      const button = $('export-submit');
      if (button.disabled || !request || request.session !== sessionId) return;
      setBusy(button, true, 'در حال تأیید…');
      $('export-error').textContent = '';
      try {
        const response = api(request.privateKey ? '/api/keysets/export-private' : '/api/backup/export', {
          account_password: $('export-account-password').value,
          ...(request.privateKey
            ? {uuid: request.uuid, export_password: $('export-file-password').value}
            : {backup_password: $('export-file-password').value}),
        }, request.session);
        $('export-form').reset();
        const result = await response;
        if (!exportDialog.open || request !== pendingExport || request.session !== sessionId) return;
        const saved = await saveBlob(base64ToBlob(result.data), result.filename);
        if (request !== pendingExport || request.session !== sessionId) return;
        exportDialog.close();
        toast(saved ? 'پروندهٔ رمزشده ذخیره و بازبینی شد.' : 'درخواست دریافت به مرورگر سپرده شد. پوشهٔ دریافت‌ها را بررسی کنید.');
      } catch (error) {
        if (request !== pendingExport || request.session !== sessionId) return;
        $('export-error').textContent = error.name === 'AbortError' ? 'ذخیره لغو شد.' : errorText(error);
        $('export-account-password').focus();
      } finally {
        if (request === pendingExport) setBusy(button, false);
      }
    });
    $('export-transition').addEventListener('click', async () => {
      try {
        const oldId = $('transition-old').value, newId = $('transition-new').value;
        if (!oldId || !newId || oldId === newId) throw new Error('دو دسته‌کلید متفاوت انتخاب کنید.');
        if (!await askConfirm('پیوند هویت‌ها', 'این بیانیه به‌طور عمومی ثابت می‌کند دو کلید به یک هویت تعلق دارند. فقط در صورت قصد آگاهانه ادامه دهید.')) return;
        const saved = await downloadApiFile('/api/keysets/transition', { old_uuid: oldId, new_uuid: newId, reason: $('transition-reason').value });
        toast(saved ? 'بیانیهٔ انتقال امضاشده ذخیره و بازبینی شد.' : 'درخواست دریافت بیانیه به مرورگر سپرده شد؛ پوشهٔ دریافت‌ها را بررسی کنید.');
      } catch (error) { toast(errorText(error), 'error'); }
    });
    $('verify-transition').addEventListener('click', async () => {
      const box = $('verify-transition-result'); box.replaceChildren(); box.classList.remove('hidden');
      try {
        const file = $('verify-transition-file').files[0];
        if (!file) throw new Error('پروندهٔ بیانیهٔ مهاجرت را انتخاب کنید.');
        const statementBase64 = await fileToBase64(file);
        const result = await api('/api/keysets/transition/verify', { data: statementBase64 });
        const details = result.result;
        box.append(element('b', 'ok', 'امضای کلید پیشین و اثبات مالکیت کلید تازه معتبر است.'));
        box.append(element('small', 'muted', `زمان: ${details.created_at || '—'} · اثرانگشت پیشین: ${details.old_fingerprint} · اثرانگشت تازه: ${details.new_fingerprint}`));
        box.append(element('p', '', `دلیل گذار: ${details.migration_reason || 'بیان نشده'} · نسل ${faNumber(details.old_generation)} ← ${faNumber(details.new_generation)} · ساختار ${faNumber(details.old_key_structure_version)} ← ${faNumber(details.new_key_structure_version)}`));
        const label = element('label', 'field-label', 'مخاطبی که این کلید پیشین به او تعلق دارد');
        const select = document.createElement('select');
        for (const contact of (state?.contacts || [])) {
          const option = userText('option', contact.reminder); option.value = contact.uuid;
          select.append(option);
        }
        if (!select.options.length) select.append(element('option', '', 'ابتدا کلید عمومی مخاطب را وارد کنید.'));
        box.append(label, select);
        const accept = element('button', 'button button-primary button-small', 'پذیرش دستی کلید تازه');
        accept.disabled = !select.options.length || !state.contacts.length;
        accept.addEventListener('click', async () => {
          if (!await askConfirm('پذیرش کلید تازه', 'این کار پس از تطبیق اثرانگشت کلید پیشین، کلید تازه را به همان مخاطب می‌افزاید. نسل‌های قبلی نگهداری می‌شوند و برای پیام‌های تازه به‌طور پیش‌فرض از کلید تازه استفاده می‌شود. ادامه می‌دهید؟')) return;
          try {
            state = (await api('/api/keysets/transition/accept', {contact_uuid:select.value, data:statementBase64})).state;
            renderState(); toast('کلید تازه به مخاطب افزوده شد؛ نسل‌های پیشین نگهداری شدند.');
            accept.disabled = true;
          } catch (error) { box.append(element('div', 'field-error', errorText(error))); }
        });
        box.append(accept);
      } catch (error) { box.append(element('b', 'bad', errorText(error))); }
    });
    $('import-private-key').addEventListener('click', async () => {
      try {
        const file = $('import-private-file').files[0]; if (!file) throw new Error('پروندهٔ کلید رمز‌شده را انتخاب کنید.');
        const result = await api('/api/keysets/import-private', { data: await fileToBase64(file), export_password: $('import-private-password').value, reminder: $('import-private-reminder').value });
        state = result.state; renderState(); toast('دسته‌کلید وارد شد و UUID محلی تازه گرفت.');
        clearFile($('import-private-file')); $('import-private-password').value = ''; $('import-private-reminder').value = '';
      } catch (error) { toast(errorText(error), 'error'); }
    });

    $('import-contact').addEventListener('click', async () => {
      try {
        const file = $('contact-key-file').files[0]; if (!file) throw new Error('پروندهٔ کلید عمومی را انتخاب کنید.');
        state = (await api('/api/contacts/import', { reminder: $('contact-reminder').value, description: $('contact-description').value, data: await fileToBase64(file) })).state;
        renderState(); toast('کلید عمومی مخاطب در خزانهٔ رمزنگاری‌شده ذخیره شد.');
        ['contact-reminder','contact-description'].forEach(id => $(id).value = ''); clearFile($('contact-key-file'));
      } catch (error) { toast(errorText(error), 'error'); }
    });

    $('create-group').addEventListener('click', async () => {
      try {
        const members = selectedRecipients('group-members');
        state = (await api('/api/groups/create', { name: $('group-name').value, members })).state;
        $('group-name').value = ''; renderState(); toast('گروه محلی ساخته شد.');
      } catch (error) { toast(errorText(error), 'error'); }
    });

    $('encrypt-message').addEventListener('click', async () => {
      if (!$('message-text').value.trim()) return showFieldError('message-text', 'نوشتهٔ پیام را بنویس.');
      if (!validateEncryptionForm('message')) return;
      const button = $('encrypt-message'); setBusy(button, true, 'در حال رمزنگاری…');
      invalidateEncryptedOutput('message');
      const revision = inputVersion.message, requested = sessionId;
      startOperation('رمزنگاری پیام و ساخت بسته', new TextEncoder().encode($('message-text').value).length);
      try {
        const mode = getCurrentMode('message');
        const result = await api('/api/encrypt/message', {
          message: $('message-text').value, mode, encoding: $('message-encoding').value,
          recipients: selectedRecipients('message-recipients'),
          password: $('message-password').value,
          sign: $('message-sign').checked,
          include_self: $('message-include-self').checked,
          public_note: $('message-public-note').value,
          private_notes: $('message-private-note').value ? $('message-private-note').value.split(/\n---\n/).map(x => x.trim()).filter(Boolean) : [],
        });
        if (revision !== inputVersion.message || requested !== sessionId) { stopOperation(0); return; }
        lastMessageMode = mode;
        $('armor-preview').open = false;
        lastMessageArmor = result.armor; lastMessageBytes = result.bytes; $('message-output-text').value = result.armor; stopOperation(result.size || 0);
        $('message-output').classList.remove('hidden'); $('message-password').value = ''; $('message-password-confirm').value = '';
        focusResult('message');
      } catch (error) { stopOperation(0); toast(errorText(error), 'error'); }
      finally { setBusy(button, false); }
    });
    $('copy-message').addEventListener('click', async () => {
      try { await navigator.clipboard.writeText(lastMessageArmor); toast('پیام رمزنگاری‌شده کپی شد.'); }
      catch {
        $('armor-preview').open = true;
        $('message-output-text').focus();
        $('message-output-text').select();
        toast('متن انتخاب شد. از گزینهٔ کپی دستگاه استفاده کنید.');
      }
    });
    $('open-message').addEventListener('click', async () => {
      if (!lastMessageArmor) return;
      const text = $('decrypt-text');
      const replacing = selectedContainer || (text.value.trim() && text.value.trim() !== lastMessageArmor);
      if (replacing && !await askConfirm('جایگزینی بسته', 'بستهٔ فعلی در صفحهٔ رمزگشایی با این پیام جایگزین شود؟')) return;
      text.value = lastMessageArmor;
      text.dispatchEvent(new Event('input', {bubbles:true}));
      $('decrypt-password').value = '';
      showPage('decrypt');
      $(lastMessageMode === 'password' ? 'decrypt-password' : 'decrypt-container').focus();
    });
    $('download-message').addEventListener('click', async () => {
      const format = $('message-format').value, revision = inputVersion.message, requested = sessionId;
      const mime = {txt:'text/plain', md:'text/markdown', html:'text/html', pdf:'application/pdf'};
      try {
        if (!lastMessageBytes) throw new Error('ابتدا پیام را رمزنگاری کنید.');
        const binary = format === 'kelid';
        const data = binary ? lastMessageBytes : (await api('/api/tools/export', {armor:lastMessageArmor, format})).data;
        if (requested !== sessionId || revision !== inputVersion.message) return;
        await saveBlob(base64ToBlob(data, mime[format]), 'message.' + format, 'message-save-status', binary);
      } catch (error) { toast(errorText(error), 'error'); }
    });

    $('file-input').addEventListener('change', (event) => { $('folder-input').value = ''; setFileList(event.target.files); });
    $('folder-input').addEventListener('change', (event) => { $('file-input').value = ''; setFileList(event.target.files); });
    $('clear-files').addEventListener('click', () => {
      $('file-input').value = ''; $('folder-input').value = ''; setFileList([]); $('file-input').focus();
    });
    const drop = document.querySelector('.drop-zone');
    drop.addEventListener('dragover', (event) => { event.preventDefault(); drop.style.borderColor = '#39FF88'; });
    drop.addEventListener('dragleave', () => drop.style.borderColor = '');
    drop.addEventListener('drop', (event) => { event.preventDefault(); drop.style.borderColor = ''; if (event.dataTransfer.files.length) { $('file-input').value = ''; $('folder-input').value = ''; setFileList(event.dataTransfer.files); } });
    $('encrypt-files').addEventListener('click', async () => {
      if (!fileEntries.length) { showFieldError('file-input', 'دست‌کم یک پرونده انتخاب کنید.'); return; }
      if (!validateEncryptionForm('file')) return;
      const button = $('encrypt-files'); setBusy(button, true, 'در حال خواندن و رمزنگاری پرونده‌ها…');
      invalidateEncryptedOutput('file');
      const revision = inputVersion.file, requested = sessionId;
      startOperation('رمزنگاری پرونده‌ها و ساخت بسته', fileEntries.reduce((sum, file) => sum + file.size, 0));
      try {
        if (fileEntries.length > 256 || fileEntries.reduce((n, f) => n + 4 * Math.ceil(f.size / 3), 0) >= 600 * 1024 * 1024)
          throw new Error('اندازه یا شمار پرونده‌ها از سقف بستهٔ معمولی بیشتر است. برای یک پروندهٔ بزرگ، گزینهٔ بخش‌بندی را بزنید.');
        const items = [];
        for (const file of fileEntries) {
          items.push({ name: file.webkitRelativePath || file.name, mime: file.type || 'application/octet-stream', data: await fileToBase64(file), modified: Math.floor(file.lastModified / 1000), role: items.length === 0 ? 'primary' : 'attachment' });
          if (revision !== inputVersion.file || requested !== sessionId) { stopOperation(0); return; }
        }
        const result = await api('/api/encrypt/files', {
          items, mode: getCurrentMode('file'), recipients: selectedRecipients('file-recipients'),
          password: $('file-password').value, sign: $('file-sign').checked,
          include_self: $('file-include-self').checked, public_note: $('file-public-note').value,
          private_notes: $('file-private-note').value ? $('file-private-note').value.split(/\n---\n/).map(x => x.trim()).filter(Boolean) : [],
        });
        if (revision !== inputVersion.file || requested !== sessionId) { stopOperation(0); return; }
        lastFileContainer = result.bytes;
        $('file-output-details').textContent = `${faNumber(fileEntries.length)} پرونده در یک بستهٔ رمزنگاری‌شده؛ اندازهٔ خروجی ${faNumber((result.size / (1024 * 1024)), 2)} مِبی‌بایت.`;
        $('file-output').classList.remove('hidden'); $('file-password').value = ''; $('file-password-confirm').value = ''; stopOperation(result.size || 0);
        focusResult('file');
      } catch (error) { stopOperation(0); toast(errorText(error), 'error'); }
      finally { setBusy(button, false); }
    });
    $('download-file-container').addEventListener('click', async () => {
      try { if (!lastFileContainer) throw new Error('ابتدا پرونده‌ها را رمزنگاری کنید.'); await saveBlob(base64ToBlob(lastFileContainer), $('file-output-name').value); }
      catch (error) { toast(errorText(error), 'error'); }
    });

    function clearDecryptResults() {
      for (const id of ['decrypt-file', 'decrypt-text', 'decrypt-password']) clearFieldError($(id));
      decryptInputVersion++;
      lastDecrypted = null;
      $('inspect-output').classList.add('hidden'); $('inspect-output').replaceChildren();
      $('decrypt-output').classList.add('hidden');
      $('decrypted-message').value = '';
      $('decrypt-public-note').replaceChildren();
      $('decrypt-private-notes').replaceChildren();
      $('signature-identity').replaceChildren();
      $('decrypted-files').replaceChildren();
      $('download-restored-archive').onclick = null;
    }
    $('decrypt-password').addEventListener('input', clearDecryptResults);
    $('decrypt-file').addEventListener('change', event => {
      selectedContainer = event.target.files[0] || null;
      if (selectedContainer) $('decrypt-text').value = '';
      clearDecryptResults();
    });
    $('decrypt-text').addEventListener('input', () => {
      if (selectedContainer) clearFile($('decrypt-file'));
      else clearDecryptResults();
    });
    $('inspect-container').addEventListener('click', async () => {
      try {
        const inputVersion = decryptInputVersion, requested = sessionId;
        const raw = await getCurrentContainerBytes();
        if (inputVersion !== decryptInputVersion || requested !== sessionId) return;
        const result = await api('/api/inspect', containerRequest(raw));
        if (inputVersion === decryptInputVersion && requested === sessionId) showInspect(result.result);
      } catch (error) { toast(errorText(error), 'error'); }
    });
    $('decrypt-container').addEventListener('click', async () => {
      const button = $('decrypt-container'); setBusy(button, true, 'در حال بررسی و رمزگشایی…');
      try {
        const inputVersion = decryptInputVersion, requested = sessionId;
        const raw = await getCurrentContainerBytes();
        if (inputVersion !== decryptInputVersion || requested !== sessionId) return;
        startOperation('بررسی اصالت و رمزگشایی', typeof raw === 'string' ? raw.length : raw.byteLength);
        const result = await api('/api/decrypt', { ...containerRequest(raw), password: $('decrypt-password').value });
        if (inputVersion !== decryptInputVersion || requested !== sessionId) { stopOperation(0); return; }
        lastDecrypted = result.result;
        renderDecryption(lastDecrypted);
        stopOperation(new TextEncoder().encode(lastDecrypted.message || '').length
          + lastDecrypted.files.reduce((sum, file) => sum + file.size, 0));
        $('decrypt-password').value = '';
        focusResult('decrypt');
      } catch (error) { stopOperation(0); toast(errorText(error), 'error'); }
      finally { setBusy(button, false); }
    });

    for (const id of ['start-restore', 'restore-account']) {
      $(id).addEventListener('click', () => {
        clearInlineErrors();
        $('restore-dialog').showModal();
      });
    }
    $('restore-cancel').addEventListener('click', () => $('restore-dialog').close());
    $('restore-dialog').addEventListener('close', () => $('restore-form').reset());
    $('restore-dialog').addEventListener('cancel', event => {
      if ($('import-backup').disabled) event.preventDefault();
    });
    $('restore-form').addEventListener('submit', async event => {
      event.preventDefault();
      const button = $('import-backup');
      if (button.disabled) return;
      clearInlineErrors();
      const file = $('backup-import-file').files[0];
      if (!file) return showFieldError('backup-import-file', 'پروندهٔ پشتیبان را انتخاب کنید.');
      if (!$('backup-import-password').value) return showFieldError('backup-import-password', 'گذرواژهٔ پشتیبان را وارد کنید.');
      if (!$('backup-new-reminder').value.trim()) return showFieldError('backup-new-reminder', 'نام تازه‌ای برای حساب وارد کنید.');
      if (!$('backup-new-password').value) return showFieldError('backup-new-password', 'گذرواژهٔ تازه را وارد کنید.');
      const body = {
        backup_password: $('backup-import-password').value,
        reminder: $('backup-new-reminder').value.trim(),
        new_password: $('backup-new-password').value,
      };
      setBusy(button, true, 'در حال بازیابی…');
      $('restore-cancel').disabled = true;
      try {
        const nextSession = freshSessionId();
        const result = await api('/api/backup/import', { ...body, data: await fileToBase64(file) }, nextSession);
        setSessionId(nextSession);
        $('restore-dialog').close();
        state = result.state;
        await refreshState();
        showPage('home');
        toast('حساب از پشتیبان بازیابی شد.');
      } catch (error) {
        showInlineError(errorText(error));
      } finally {
        setBusy(button, false);
        $('restore-cancel').disabled = false;
      }
    });
    $('rename-account').addEventListener('click', async () => {
      try { state = (await api('/api/accounts/rename', { reminder: $('account-reminder-edit').value })).state; renderState(); toast('نام یادآور حساب تغییر کرد.'); }
      catch (error) { toast(errorText(error), 'error'); }
    });
    $('save-account-description').addEventListener('click', async () => {
      try { state = (await api('/api/accounts/description', { description: $('account-description-edit').value })).state; renderState(); toast('توضیحات در خزانهٔ رمزنگاری‌شده ذخیره شد.'); }
      catch (error) { toast(errorText(error), 'error'); }
    });
    $('change-password').addEventListener('click', async () => {
      try {
        state = (await api('/api/password/change', { old_password: $('old-password').value, new_password: $('new-password').value, confirmation: $('new-password-confirm').value })).state;
        ['old-password','new-password','new-password-confirm'].forEach(id => $(id).value = ''); renderState(); toast('گذرواژهٔ خزانه تغییر کرد.');
      } catch (error) { toast(errorText(error), 'error'); }
    });

    await refreshState();
    document.addEventListener('click', event => {
      const button = event.target.closest('button'); if (!button) return;
      lastActionControl = button.id || 'unnamed-button';
      if (button.closest('#confirm-dialog')) return;
      api('/api/audit/event', {action:'ui.button_click',control_id:button.id || 'unnamed-button',section:document.querySelector('.page-section.active')?.id.replace('page-','') || 'home'}).catch(() => {});
    }, true);
    document.addEventListener('change', event => {
      if (event.target.matches('select,input[type="checkbox"],input[type="radio"],input:not([type="password"]),textarea')) {
        api('/api/audit/event', {action:'ui.form_change',control_id:event.target.id || 'unnamed-control',section:document.querySelector('.page-section.active')?.id.replace('page-','') || 'home'}).catch(() => {});
      }
    });
    if (!window.showDirectoryPicker && !window.showSaveFilePicker) $('choose-output-dir').title = 'این مرورگر گزینش مستقیم پوشه را پشتیبانی نمی‌کند.';
  }

  function renderDecryption(result) {
    const output = $('decrypt-output'); output.classList.remove('hidden');
    $('decrypt-signature-tag').textContent = result.signature.signed ? (result.signature.valid ? 'امضای معتبر' : 'امضای نامعتبر') : 'بدون امضا';
    $('decrypt-signature-tag').className = `tag ${result.signature.signed && result.signature.valid ? 'tag-green' : ''}`;
    const identity = $('signature-identity'); identity.replaceChildren(); identity.classList.remove('hidden', 'unknown', 'invalid');
    if (result.signature.signed && !result.signature.valid) {
      identity.classList.add('invalid'); identity.append(element('h3', 'bad', 'امضای دیجیتال نامعتبر است'), element('p', '', 'این پیام نباید به‌عنوان پیام دارای امضای معتبر پذیرفته شود.'));
    } else if (result.signature.signed && result.signature.valid && result.signature.sender) {
      const sender = result.signature.sender;
      const heading = element('h3', 'ok', 'فرستندهٔ ثبت‌شده: ');
      heading.append(userText('bdi', sender.name));
      identity.append(heading);
      identity.append(element('p', '', `هویت: ${sender.kind === 'local-account' ? 'حساب هم‌دستگاه' : sender.kind === 'self-key' ? 'کلید همین حساب' : 'مخاطب دفترچه'} · وضعیت کلید: ${keyStatusLabel(sender.key_status)} · نسل: ${faNumber(sender.generation)}`));
      identity.append(element('small', '', `اثر انگشت هویت ثبت‌شده: ${sender.identity_fingerprint || '—'}`));
      identity.append(element('small', '', `اثر انگشت کلید امضا (Ed25519): ${result.signature.fingerprint || '—'}`));
      identity.append(element('p', '', 'امضا معتبر است و کلید امضاکننده با یک هویت ثبت‌شده تطبیق دارد.'));
    } else if (result.signature.signed && result.signature.valid) {
      identity.classList.add('unknown');
      identity.append(element('h3', '', 'امضا معتبر است؛ هویت فرستنده ناشناس است'));
      identity.append(element('p', '', 'امضای دیجیتال با موفقیت بررسی شد، اما این کلید به هیچ‌یک از مخاطبین ثبت‌شده یا حساب‌های این دستگاه تعلق داده نشده است. اعتبار امضا به‌تنهایی هویت واقعی فرستنده را تأیید نمی‌کند. پیش از اعتماد، اثر انگشت را از یک کانال مستقل بررسی کنید.'));
      identity.append(element('small', '', `اثر انگشت کلید امضا (Ed25519): ${result.signature.fingerprint || '—'}`));
      identity.append(element('small', '', `کلید عمومی امضاکننده: ${result.signature.sender_public_key || 'در دسترس نیست'}`));
      const add = element('button', 'button button-outline button-small', 'رفتن به افزودن مخاطب');
      add.addEventListener('click', () => { showPage('contacts'); $('contact-reminder').focus(); }); identity.append(add);
    } else {
      identity.classList.add('unknown'); identity.append(element('h3', '', 'این پیام امضای دیجیتال ندارد'), element('p', '', 'محتوای رمزگشایی‌شده بررسی شده است، اما اصالت فرستنده با امضا اثبات نشده است.'));
    }
    const publicNote = $('decrypt-public-note');
    publicNote.classList.toggle('hidden', !result.public_note);
    publicNote.replaceChildren();
    if (result.public_note) publicNote.append('یادداشت همگانی (پیش از رمزگشایی قابل‌خواندن بود): ', userText('bdi', result.public_note));
    const message = $('decrypt-message-result');
    message.classList.toggle('hidden', result.kind !== 'message');
    $('decrypted-message').value = result.message || '';
    const notes = $('decrypt-private-notes'); notes.replaceChildren(); notes.classList.toggle('hidden', !result.private_notes?.length);
    if (result.private_notes?.length) {
      notes.append(element('h3', '', 'پانوشت‌های خصوصی'));
      for (const note of result.private_notes) notes.append(userText('div', note, 'public-note-output'));
    }
    const files = $('decrypted-files'); files.replaceChildren();
    $('download-restored-archive').classList.toggle('hidden', !result.restored_archive);
    if (result.restored_archive) {
      $('download-restored-archive').onclick = async () => { try { const saved = await saveBlob(base64ToBlob(result.restored_archive, 'application/zip'), 'restored-files.zip', 'output-location', false); toast(saved ? 'بایگانی بازیابی‌شده ذخیره و بازبینی شد.' : 'درخواست دریافت بایگانی به مرورگر سپرده شد.'); } catch (error) { toast(errorText(error), 'error'); } };
    }
    for (const file of (result.files || [])) {
      const row = element('div', 'decrypted-file');
      const info = element('div'); info.append(element('bdi', 'file-name', file.name)); info.append(element('small', '', `${file.mime} · ${file.size.toLocaleString(numLocale())} بایت · SHA-256 ${file.sha256.slice(0, 16)}…`));
      const button = element('button', 'button button-outline button-small', 'ذخیره');
      button.addEventListener('click', async () => { try { const saved = await saveBlob(base64ToBlob(file.data, file.mime), file.name.split('/').pop() || 'restored-file', 'output-location', false); toast(saved ? 'پروندهٔ بازیابی‌شده ذخیره و بازبینی شد.' : 'درخواست دریافت پرونده به مرورگر سپرده شد.'); } catch (error) { toast(errorText(error), 'error'); } });
      row.append(info, button); files.append(row);
    }
  }

  document.addEventListener('DOMContentLoaded', () => init().catch(error => toast(errorText(error), 'error')));
})();
