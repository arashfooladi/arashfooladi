(() => {
  const field = document.querySelector('#album-search');
  const count = document.querySelector('.heading span');
  const empty = document.querySelector('#no-albums');
  const normalize = value => value.normalize('NFKC').toLowerCase()
    .replace(/[يى]/g, 'ی').replace(/ك/g, 'ک')
    .replace(/[۰-۹٠-٩]/g, digit => digit.charCodeAt(0) % 16)
    .replace(/[^\p{L}\p{N}]+/gu, '');
  const cards = [...document.querySelectorAll('.albums li')].map(card =>
    [card, normalize(card.textContent)]);
  function filter() {
    const query = normalize(field.value);
    let matches = 0;
    for (const [card, title] of cards) {
      card.hidden = !title.includes(query);
      if (!card.hidden) matches++;
    }
    count.textContent = matches.toLocaleString('fa-IR') + ' آلبوم';
    empty.hidden = matches !== 0;
  }
  field.hidden = false;
  field.addEventListener('input', filter);
  window.addEventListener('pageshow', filter);
  filter();
})();
