// A session reference is public. Only a token already held in this tab can resume it.
const storageKey = 'kelid-tab-sessions';
let known = new Map();
try { known = new Map(JSON.parse(sessionStorage.getItem(storageKey) || '[]')); } catch { /* memory only */ }

export function tabSessions(entries) {
  const local = [];
  const retained = new Map();
  for (const row of entries) {
    const id = row.session_id || known.get(row.session_ref);
    if (!id) continue;
    retained.set(row.session_ref, id);
    local.push({ ...row, session_id: id });
  }
  known = retained;
  try { sessionStorage.setItem(storageKey, JSON.stringify([...known])); } catch { /* memory only */ }
  return local;
}

export function idleGuard(api, current) {
  let timeout = 900;
  let lastSent = -Infinity;
  let timer;
  let deadline = 0;

  function leave() {
    document.body.hidden = true;
    document.querySelectorAll('dialog[open]').forEach(dialog => dialog.close());
    window.location.reload();
  }

  function schedule(remaining) {
    clearTimeout(timer);
    deadline = Date.now() + remaining * 1000;
    timer = setTimeout(check, Math.max(100, Math.min(15000, remaining * 1000 + 100)));
  }

  async function check() {
    const id = current();
    if (!id) return;
    if (Date.now() >= deadline) document.body.hidden = true;
    try {
      const result = await api('/api/sessions/list', undefined, id);
      if (id !== current()) return;
      const own = result.sessions.find(row => row.session_id === id);
      if (!own) return leave();
      document.body.hidden = false;
      schedule(own.idle_remaining);
    } catch {
      if (id !== current()) return;
      if (Date.now() >= deadline) return leave();
      clearTimeout(timer);
      timer = setTimeout(check, Math.min(3000, deadline - Date.now()));
    }
  }

  function activity(event) {
    const id = current();
    const now = performance.now();
    if (!id || !event.isTrusted || document.hidden || now - lastSent < Math.min(20000, timeout * 100)) return;
    lastSent = now;
    api('/api/sessions/activity', {}, id).then(() => {
      if (id === current()) schedule(timeout);
    }).catch(() => { /* API errors never extend the deadline. */ });
  }

  for (const type of ['pointerdown', 'keydown', 'input', 'wheel']) {
    document.addEventListener(type, activity, {capture:true, passive:true});
  }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) check(); });
  window.addEventListener('focus', check);
  window.addEventListener('pageshow', event => { if (event.persisted) check(); });

  return (seconds, entries) => {
    timeout = seconds;
    const own = entries.find(row => row.session_id === current());
    if (own) schedule(own.idle_remaining);
    else if (current()) leave();
  };
}
