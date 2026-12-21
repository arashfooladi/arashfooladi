(() => {
  const field = document.querySelector('#album-search');
  const count = document.querySelector('#result-count');
  const empty = document.querySelector('#no-albums');
  const results = document.querySelector('#track-results');
  const list = results.querySelector('ul');
  const more = results.querySelector('button');
  const normalize = value => value.normalize('NFKD').toLowerCase()
    .replace(/[يى]/g, 'ی').replace(/ك/g, 'ک')
    .replace(/[۰-۹٠-٩]/g, digit => digit.charCodeAt(0) % 16)
    .replace(/[^\p{L}\p{N}]+/gu, '');
  const category = document.querySelector('#category');
  const letters = document.querySelector('.letters');
  const albums = new Map();
  for (const row of document.querySelectorAll('.albums li')) {
    const a = row.querySelector('a');
    const album = row.querySelector('.release').textContent;
    albums.set(a.pathname.split('/').at(-2), {
      row, album, path: a.pathname, key: normalize(row.dataset.search + ' ' + a.textContent)
    });
  }
  let letter = '';
  let trackIndex, fetching, matches = [], shown = 0;
  const number = n => n.toLocaleString('fa-IR');

  function showMore() {
    for (const {title, url, album} of matches.slice(shown, shown + 12)) {
      const li = document.createElement('li');
      const a = document.createElement('a');
      const label = document.createElement('small');
      a.href = url;
      label.textContent = album;
      a.append(title, label);
      li.append(a);
      list.append(li);
      shown++;
    }
    more.hidden = shown >= matches.length;
  }

  function filter() {
    const q = normalize(field.value);
    let total = 0;
    for (const {row, key, album} of albums.values()) {
      row.hidden = !key.includes(q) || !album.toUpperCase().startsWith(letter)
        || !!category.value && category.value !== row.dataset.category;
      if (!row.hidden) total++;
    }
    if (!q && trackIndex === null) trackIndex = undefined;
    matches = q.length >= 2 && trackIndex ? trackIndex.filter(t =>
      t.key.includes(q) && (!category.value || t.category === category.value)) : [];
    const pending = q.length >= 2 && trackIndex === undefined && !fetching;
    if (pending) {
      // Keep the track catalogue off the initial page load.
      fetching = fetch('/assets/data/music-tracks.json?v=20261221')
        .then(response => {
          if (!response.ok) throw new Error(response.status);
          return response.json();
        })
        .then(data => {
          trackIndex = [];
          for (const [slug, titles] of Object.entries(data)) {
            const entry = albums.get(slug);
            if (!entry) continue;
            const {path, album, row} = entry;
            titles.forEach((title, i) => trackIndex.push({
              title, key: normalize(title), url: path + '#track-' + (i + 1), album, category: row.dataset.category
            }));
          }
        })
        .catch(() => { trackIndex = null; })
        .finally(() => { fetching = null; filter(); });
      trackIndex = [];
    }
    list.replaceChildren();
    shown = 0;
    results.hidden = !matches.length;
    if (matches.length) showMore();
    count.textContent = number(total) + ' آلبوم' + (matches.length ? ' · ' + number(matches.length) + ' ترک' : '');
    empty.hidden = !!(total || matches.length);
    empty.textContent = fetching ? 'در حال جست‌وجوی ترک‌ها…' :
      trackIndex === null ? 'آلبومی پیدا نشد. جست‌وجوی ترک‌ها در دسترس نیست.' : 'چیزی با این نام پیدا نکردم.';
  }

  function chooseLetter(value) {
    letter = value;
    for (const button of letters.querySelectorAll('button')) {
      button.setAttribute('aria-pressed', String(button.dataset.letter === value));
    }
  }

  // Keep existing links such as music.html#indie usable.
  function readCategory() {
    category.value = location.hash.slice(1);
    if (category.selectedIndex < 0) category.value = '';
    filter();
  }

  document.querySelector('.tools').hidden = letters.hidden = false;
  field.addEventListener('input', () => {
    chooseLetter('');
    filter();
  });
  category.addEventListener('change', () => {
    history.replaceState(null, '', location.pathname + location.search + (category.value ? '#' + category.value : ''));
    chooseLetter('');
    filter();
  });
  letters.addEventListener('click', event => {
    const button = event.target.closest('button');
    if (!button) return;
    field.value = '';
    chooseLetter(button.dataset.letter);
    filter();
  });
  more.addEventListener('click', showMore);
  window.addEventListener('hashchange', readCategory);
  window.addEventListener('pageshow', readCategory);
})();
