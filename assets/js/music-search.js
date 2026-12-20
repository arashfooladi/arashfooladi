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
  const picks = document.querySelector('.picks');
  const offsite = [...picks.querySelectorAll('a[href^="https://"]')].map(a => ({
    item: a.parentElement, key: normalize(a.textContent + ' ' + a.dataset.aliases)
  }));
  const albums = new Map();
  const categories = [...document.querySelectorAll('.category')].map(section => {
    const games = [...section.querySelectorAll('.albums li')].map(li => {
      const name = li.querySelector('h3');
      const game = name.querySelector('bdi').textContent;
      const editions = [...li.querySelectorAll('a')].map(a => {
        albums.set(a.pathname.split('/').at(-2), {a, game});
        return {a, key: normalize(a.dataset.search + ' ' + a.textContent)};
      });
      return {li, key: normalize(name.textContent + ' ' + li.dataset.aliases), editions};
    });
    return {section, games, number: section.querySelector('summary small')};
  });
  let trackIndex, fetching, matches = [], shown = 0, beforeSearch;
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
    if (q && !beforeSearch) beforeSearch = new Set(categories.filter(c => c.section.open));
    for (const category of categories) {
      const {section, games, number: counter} = category;
      let n = 0;
      const wholeSection = normalize(section.querySelector('summary span').textContent).includes(q);
      for (const {li, key, editions} of games) {
        const wholeGame = wholeSection || key.includes(q);
        let visible = 0;
        for (const {a, key} of editions) {
          a.hidden = !wholeGame && !key.includes(q);
          if (!a.hidden) visible++;
        }
        li.hidden = !visible;
        n += visible;
      }
      section.hidden = !n;
      counter.textContent = number(n) + ' آلبوم';
      if (q) section.open = !!n;
      else if (beforeSearch) section.open = beforeSearch.has(category);
      total += n;
    }
    if (!q) {
      beforeSearch = null;
      if (trackIndex === null) trackIndex = undefined;
    }
    const showExternal = q && offsite.some(({key}) => key.includes(q));
    picks.hidden = !!q && !showExternal;
    for (const li of picks.querySelectorAll('li')) {
      li.hidden = !!showExternal && !offsite.some(({item, key}) => item === li && key.includes(q));
    }
    matches = q.length >= 2 && trackIndex ? trackIndex.filter(t => t.key.includes(q)) : [];
    const pending = q.length >= 2 && trackIndex === undefined && !fetching;
    if (pending) {
      // Keep the track catalogue off the initial page load.
      fetching = fetch('/assets/data/music-tracks.json?v=20261220')
        .then(response => {
          if (!response.ok) throw new Error(response.status);
          return response.json();
        })
        .then(data => {
          trackIndex = [];
          for (const [slug, titles] of Object.entries(data)) {
            const entry = albums.get(slug);
            if (!entry) continue;
            const {a, game} = entry;
            const album = game + ' · ' + a.querySelector('bdi').textContent;
            titles.forEach((title, i) => trackIndex.push({
              title, key: normalize(title), url: a.pathname + '#track-' + (i + 1), album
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
    empty.hidden = !!(total || matches.length || showExternal);
    empty.textContent = fetching ? 'در حال جست‌وجوی ترک‌ها…' :
      trackIndex === null ? 'آلبومی پیدا نشد. جست‌وجوی ترک‌ها در دسترس نیست.' : 'چیزی با این نام پیدا نکردم.';
  }

  function openCategory() {
    const section = document.getElementById(location.hash.slice(1));
    if (!section?.classList.contains('category')) return;
    field.value = '';
    filter();
    section.open = true;
    section.scrollIntoView();
  }
  field.parentElement.hidden = false;
  field.addEventListener('input', filter);
  more.addEventListener('click', showMore);
  window.addEventListener('hashchange', openCategory);
  window.addEventListener('pageshow', event => {
    filter();
    if (!event.persisted) openCategory();
  });
})();
