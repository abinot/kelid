// Only a single part crosses the loopback API at a time. Paths stay in the browser.
import { numLocale } from './i18n.js';
const $ = id => document.getElementById(id);
const manifest = 'manifest.kelid';
const partName = i => 'part-' + String(i).padStart(5, '0') + '.kelid';
const number = n => n.toLocaleString(numLocale());
const cancelled = () => new DOMException('لغو انتقال', 'AbortError');

async function verify(blob, size, expected) {
  if (blob.size !== size) throw new Error('اندازهٔ دادهٔ ذخیره‌شده درست نیست.');
  const digest = await crypto.subtle.digest('SHA-256', await blob.arrayBuffer());
  const hex = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
  if (hex !== expected) throw new Error('وارسی دادهٔ ذخیره‌شده ناموفق بود. از خروجی استفاده نکنید.');
}

async function savePart(folder, name, part) {
  const handle = await folder.getFileHandle(name, {create: true});
  const writer = await handle.createWritable();
  try {
    await writer.write(part.blob);
    await writer.close();
    await verify(await handle.getFile(), part.blob.size, part.hash);
  } catch (error) {
    await writer.abort().catch(() => {});
    throw error;
  }
}

async function readPart(folder, name) {
  const file = await (await folder.getFileHandle(name)).getFile();
  if (!file.size || file.size > 70 * 1024 * 1024) throw new Error('اندازهٔ بخش معتبر نیست.');
  return file;
}

function requestFor(job, token) {
  return async (action, data = null, index = 0) => {
    const start = action === 'start';
    const headers = {
      'X-Kelid-Token': token, 'X-Kelid-Session': job.sid,
      'Content-Type': start ? 'application/json' : 'application/octet-stream',
    };
    if (job.id) headers['X-Kelid-Transfer'] = job.id;
    if (index) headers['X-Kelid-Part'] = String(index);
    const response = await fetch('/api/large/' + action, {
      method: 'POST', headers, cache: 'no-store', body: start ? JSON.stringify(data) : data,
      signal: action === 'cancel' ? undefined : job.controller.signal,
      keepalive: action === 'cancel',
    });
    if (!response.ok) {
      const result = await response.json();
      if (result.session_locked && job.current()) {
        document.body.hidden = true;
        location.reload();
      }
      throw new Error(result.error || 'انتقال انجام نشد.');
    }
    if (action === 'cancel') return;
    if (start) {
      const info = await response.json();
      job.id = info.transfer;
      return info;
    }
    if (action === 'finish') job.id = '';
    if (response.headers.get('Content-Type') === 'application/octet-stream') {
      return {blob: await response.blob(), hash: response.headers.get('X-Kelid-SHA256')};
    }
    return response.json();
  };
}

async function encrypt(job, input, options) {
  const parent = await window.showDirectoryPicker({mode: 'readwrite'});
  job.check();
  const info = await job.request('start', {direction: 'encrypt', filename: input.name,
    size: String(input.size), ...options});
  job.check();
  options.password = $('file-password').value = $('file-password-confirm').value = '';
  const folder = await parent.getDirectoryHandle('Kelid-' + crypto.randomUUID(), {create: true});
  job.partial = folder.name;
  for (let i = 1; i <= info.count; i++) {
    job.check();
    job.progress(i - 1, info.count, 'رمزنگاری');
    const part = await job.request('part', input.slice((i - 1) * info.part_size, i * info.part_size), i);
    job.check();
    await savePart(folder, partName(i), part);
  }
  job.check();
  job.progress(info.count, info.count, 'وارسی فهرست');
  const index = await job.request('finish');
  job.check();
  job.commit();
  await savePart(folder, manifest, index);
  return number(info.count) + ' بخش و فهرست آن‌ها ذخیره و بازخوانی شد. پوشهٔ ' + folder.name;
}

function chooseTarget(job, info) {
  const save = $('save-large');
  const signature = info.signed ? 'امضای معتبر با اثرانگشت ' + info.fingerprint +
    ' ـ هویت فرستنده را جداگانه بررسی کنید.' : 'بدون امضا';
  job.status('⁨' + info.filename + '⁩ · ' + number(info.size) + ' بایت · ' + number(info.count)
    + ' بخش\n' + signature + '\nتا دو دقیقه مقصدی بیرون از پوشهٔ بخش‌ها انتخاب کنید.');
  save.classList.remove('hidden');
  return new Promise((resolve, reject) => {
    const signal = job.controller.signal;
    const abort = () => reject(cancelled());
    signal.addEventListener('abort', abort, {once: true});
    const timer = setTimeout(() => reject(new Error('مهلت انتخاب مقصد پایان یافت. پوشه را دوباره باز کنید.')), 120000);
    save.onclick = () => {
      save.classList.add('hidden');
      resolve(window.showSaveFilePicker({suggestedName: info.filename}));
    };
    job.clearPicker = () => {
      clearTimeout(timer);
      signal.removeEventListener('abort', abort);
      save.onclick = null;
      save.classList.add('hidden');
    };
  }).finally(() => job.clearPicker());
}

async function decrypt(job) {
  const folder = await window.showDirectoryPicker();
  const index = await readPart(folder, manifest);
  job.check();
  await job.request('start', {direction: 'decrypt', password: $('decrypt-password').value});
  job.check();
  $('decrypt-password').value = '';
  const info = await job.request('manifest', index);
  job.check();
  const handle = await chooseTarget(job, info);
  if (await folder.resolve(handle) !== null) throw new Error('مقصد را بیرون از پوشهٔ بخش‌ها انتخاب کنید.');
  job.check();
  const writer = await handle.createWritable();
  const checks = [];
  try {
    for (let i = 1; i <= info.count; i++) {
      job.check();
      job.progress(i - 1, info.count, 'بازیابی');
      const part = await job.request('part', await readPart(folder, partName(i)), i);
      job.check();
      await verify(part.blob, part.blob.size, part.hash);
      await writer.write(part.blob);
      checks.push({size: part.blob.size, hash: part.hash});
    }
    job.check();
    await job.request('finish');
    job.check();
    job.commit();
    await writer.close();
  } catch (error) {
    await writer.abort().catch(() => {});
    throw error;
  }
  const saved = await handle.getFile();
  if (saved.size !== info.size) throw new Error('اندازهٔ پرونده بازیابی‌شده نادرست است.');
  let offset = 0;
  for (const [i, check] of checks.entries()) {
    job.progress(i, info.count, 'بازخوانی از دیسک');
    await verify(saved.slice(offset, offset + check.size), check.size, check.hash);
    offset += check.size;
  }
  return 'پرونده ⁨' + saved.name + '⁩ بازیابی و بازخوانی شد. ' + number(offset) + ' بایت';
}

export function installLargeTransfers(context) {
  const triggers = ['encrypt-large', 'decrypt-large', 'encrypt-files', 'decrypt-container'].map($);
  let active;
  window.addEventListener('pagehide', () => {
    if (active?.id) active.request('cancel').catch(() => {});
    active?.controller.abort();
  });

  async function run(direction) {
    if (active) return;
    const box = $('large-' + direction);
    const meter = box.querySelector('progress');
    const cancel = box.querySelector('button');
    const status = text => { box.querySelector('p').textContent = text; };
    const encoding = direction === 'encrypt';
    box.classList.remove('hidden');
    cancel.classList.add('hidden');
    if (!window.showDirectoryPicker || (!encoding && !window.showSaveFilePicker)) {
      return status('این مرورگر دسترسی پوشه ندارد. از Chromium دسکتاپ یا فرمان ' +
        direction + '-large-file استفاده کنید.');
    }
    const files = context.files();
    let options;
    if (encoding) {
      if (files.length !== 1 || files[0].webkitRelativePath) return status('فقط یک پرونده انتخاب کنید.');
      if ($('file-public-note').value || $('file-private-note').value) return status('برای بخش‌بندی، یادداشت‌ها را پاک کنید.');
      options = context.prepare();
      if (!options) return box.classList.add('hidden');
    }
    const version = context.revision();
    const job = {
      sid: context.session(), controller: new AbortController(), status,
      current: () => job.sid === context.session(),
      check() {
        if (!job.current() || job.controller.signal.aborted) throw cancelled();
        if (encoding && context.revision() !== version) throw new Error('ورودی تغییر کرد. دوباره آغاز کنید.');
      },
      progress(done, total, label) {
        meter.classList.remove('hidden');
        meter.max = total;
        meter.value = done;
        status(label + ' · ' + number(done) + ' از ' + number(total) + ' بخش');
      },
      commit() { cancel.classList.add('hidden'); },
    };
    active = job;
    job.request = requestFor(job, context.token);
    triggers.forEach(button => { button.disabled = true; });
    cancel.classList.remove('hidden');
    cancel.onclick = () => job.controller.abort();
    status('در انتظار انتخاب پوشه…');
    try {
      const result = encoding ? await encrypt(job, files[0], options) : await decrypt(job);
      if (job.current()) status(result);
    } catch (error) {
      let message = error.name === 'AbortError' ? 'انتقال لغو شد.' :
        error.name === 'NotFoundError' ? 'فهرست یا یکی از بخش‌ها پیدا نشد.' :
        error.name === 'NotAllowedError' ? 'اجازهٔ دسترسی به پرونده یا پوشه داده نشد.' :
        context.errorText(error);
      if (job.partial) message += ' پوشهٔ ناقص را استفاده نکنید. ' + job.partial;
      if (job.current()) status(message);
    } finally {
      if (job.id) await job.request('cancel').catch(() => {});
      active = null;
      meter.classList.add('hidden');
      cancel.classList.add('hidden');
      cancel.onclick = null;
      triggers.forEach(button => { button.disabled = false; });
    }
  }
  $('encrypt-large').onclick = () => run('encrypt');
  $('decrypt-large').onclick = () => run('decrypt');
}
