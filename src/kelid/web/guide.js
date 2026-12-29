import { getLanguage, savedLanguage, setLanguage } from './i18n.js';

const $ = id => document.getElementById(id);

// Only the Markdown subset used by the bundled guide. No HTML or external URLs.
function inline(parent, source) {
  const tokens = /`([^`]+)`|\*\*([^*]+)\*\*|\[([^\]]+)\]\(([a-z]+\.md)\)/g;
  let offset = 0;
  for (const match of source.matchAll(tokens)) {
    parent.append(source.slice(offset, match.index));
    const node = document.createElement(match[1] ? 'code' : match[2] ? 'strong' : 'a');
    if (match[2]) inline(node, match[2]);
    else node.textContent = match[1] || match[3];
    if (match[4]) node.href = '/help/' + match[4];
    parent.append(node);
    offset = match.index + match[0].length;
  }
  parent.append(source.slice(offset));
}

function render(reader, markdown) {
  reader.replaceChildren();
  let list = null;
  for (const line of markdown.split('\n')) {
    const [, prefix, text] = line.match(/^(#{1,2} |\d+\. |- |> )?(.*)$/);
    const kind = prefix === '- ' ? 'ul' : /^\d/.test(prefix) ? 'ol' : '';
    if (!kind) list = null;
    if (!text) continue;
    if (kind && list?.localName !== kind) {
      list = document.createElement(kind);
      reader.append(list);
    }
    const tag = {'# ':'h1', '## ':'h2', '> ':'blockquote'}[prefix];
    const block = document.createElement(kind ? 'li' : tag || 'p');
    if (prefix === '> ') block.className = 'warn';
    inline(block, text);
    (list || reader).append(block);
  }
  reader.scrollTop = 0;
}

export function installGuide(L, number, saveLanguage) {
  const dialog = $('guide-dialog'), reader = $('guide-reader'), welcome = $('first-run');
  const next = $('guide-next'), previous = $('guide-previous'), contents = $('guide-contents');
  let generation = 0;
  async function open(topic, tour = false) {
    const requested = ++generation;
    const root = getLanguage() === 'en' ? '/help/en/' : '/help/';
    if (!dialog.open) dialog.showModal();
    reader.replaceChildren();
    $('guide-title').textContent = L('راهنما');
    previous.hidden = next.hidden = true;
    contents.hidden = topic === 'start.md';
    try {
      const response = await fetch(root + topic);
      if (!response.ok) throw new Error();
      const source = (await response.text()).replaceAll('\r\n', '\n');
      if (!dialog.open || requested !== generation) return;
      const steps = source.split('\n## ').slice(1);
      function step(index) {
        if (index >= steps.length) return dialog.close();
        $('guide-title').textContent = `${L('راهنمای گام‌به‌گام')} · ${number(index + 1)} / ${number(steps.length)}`;
        render(reader, '# ' + steps[index]);
        contents.hidden = false;
        previous.hidden = index === 0;
        previous.onclick = () => step(index - 1);
        next.textContent = L(index === steps.length - 1 ? 'پایان' : 'گام بعدی');
        next.onclick = () => step(index + 1);
      }
      next.hidden = false;
      if (tour) step(0);
      else {
        render(reader, source);
        next.textContent = L('راهنمای گام‌به‌گام');
        next.onclick = () => open('start.md', true);
      }
    } catch {
      if (requested === generation) reader.textContent = L('راهنما پیدا نشد.');
    }
  }
  document.addEventListener('click', event => {
    const link = event.target.closest('a[href^="/help/"]');
    if (!link || !/^\/help\/[a-z]+\.md$/.test(link.pathname)) return;
    event.preventDefault();
    open(link.pathname.slice(6));
  });
  contents.onclick = () => open('start.md');
  $('guide-close').onclick = () => dialog.close();
  const choices = welcome.querySelectorAll('[data-language]');
  function update() {
    for (const choice of choices) {
      const selected = getLanguage() === choice.dataset.language;
      choice.classList.toggle('button-primary', selected);
      choice.classList.toggle('button-outline', !selected);
      choice.setAttribute('aria-pressed', String(selected));
    }
  }
  function finish(tour) {
    welcome.close();
    saveLanguage();
    if (tour) open('start.md', true);
  }
  for (const choice of choices) choice.onclick = () => { setLanguage(choice.dataset.language); update(); };
  $('first-skip').onclick = () => finish(false);
  $('first-tour').onclick = () => finish(true);
  welcome.oncancel = event => { event.preventDefault(); finish(false); };
  if (savedLanguage) return;
  update();
  welcome.showModal();
}
