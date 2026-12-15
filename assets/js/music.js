(() => {
  const panel = document.querySelector('.player');
  const audio = panel.querySelector('audio');
  const album = document.querySelector('.album');
  const links = [...document.querySelectorAll('[data-stream]')];
  if (!audio.canPlayType('audio/mpeg') || !links.length) return;

  const toggle = panel.querySelector('.toggle');
  const seek = panel.querySelector('.timeline input');
  const elapsed = panel.querySelector('.elapsed');
  const duration = panel.querySelector('.duration');
  const status = panel.querySelector('.status');
  const provider = panel.querySelector('.provider');
  const tracks = links.map(link => {
    // The original link still opens the source album without JavaScript.
    const button = document.createElement('button');
    button.type = 'button';
    const title = link.querySelector('.song').textContent;
    button.append(...link.childNodes);
    link.replaceWith(button);
    return {
      button, title,
      source: link.href,
      url: link.dataset.stream,
      time: button.querySelector('.time').textContent,
      album: link.dataset.album || album.dataset.album,
      cover: link.dataset.cover || album.dataset.cover
    };
  });

  let index = 0;
  let request = 0;
  const clock = value => Math.floor(value / 60) + ':' + String(Math.floor(value % 60)).padStart(2, '0');

  function updateButtons() {
    const playing = !audio.paused && !audio.ended;
    panel.classList.toggle('playing', playing);
    toggle.setAttribute('aria-label', playing ? 'مکث' : 'پخش');
    tracks.forEach(({button, title}, i) => {
      button.classList.toggle('playing', playing && index === i);
      button.setAttribute('aria-label', (playing && index === i ? 'مکث ' : 'پخش ') + title);
      if (i === index) button.setAttribute('aria-current', 'true');
      else button.removeAttribute('aria-current');
    });
  }

  function progress() {
    const length = audio.duration;
    const time = audio.currentTime;
    seek.disabled = !Number.isFinite(length) || length <= 0;
    seek.max = seek.disabled ? 1 : Math.ceil(length);
    seek.value = seek.disabled ? 0 : time;
    seek.style.setProperty('--played', (100 * seek.value / seek.max) + '%');
    elapsed.textContent = clock(time);
    duration.textContent = seek.disabled ? tracks[index].time : clock(Math.round(length));
    seek.setAttribute('aria-valuetext', elapsed.textContent + ' / ' + duration.textContent);
  }

  function select(i) {
    index = i;
    const track = tracks[index];
    panel.querySelector('.now img').src = track.cover;
    panel.querySelector('.now strong').textContent = track.title;
    panel.querySelector('.now span').textContent = track.album;
    provider.href = track.source;
    status.textContent = '';
    progress();
    updateButtons();
  }

  function failed() {
    status.textContent = 'پخش این قطعه ممکن نشد. دوباره امتحان کنید یا آلبوم را در KHInsider باز کنید.';
    updateButtons();
  }

  async function play(i) {
    const ticket = ++request;
    if (i !== index || !audio.src || audio.error) {
      audio.src = tracks[i].url;
      select(i);
    }
    status.textContent = 'در حال بارگذاری…';
    try {
      await audio.play();
    } catch (error) {
      if (ticket === request && error.name !== 'AbortError') failed();
    }
  }

  function activate(i) {
    if (index === i && !audio.paused) {
      ++request;
      audio.pause();
    } else {
      play(i);
    }
  }

  tracks.forEach(({button}, i) => button.addEventListener('click', () => activate(i)));
  toggle.addEventListener('click', () => activate(index));
  panel.querySelector('.previous').addEventListener('click', () => play((index + tracks.length - 1) % tracks.length));
  panel.querySelector('.next').addEventListener('click', () => play((index + 1) % tracks.length));
  seek.addEventListener('input', () => {
    audio.currentTime = Number(seek.value);
    progress();
  });

  audio.addEventListener('play', updateButtons);
  audio.addEventListener('playing', () => { status.textContent = ''; });
  audio.addEventListener('waiting', () => {
    if (!audio.paused) status.textContent = 'در حال بارگذاری…';
  });
  audio.addEventListener('pause', () => {
    if (!audio.error) status.textContent = '';
    updateButtons();
  });
  audio.addEventListener('error', failed);
  audio.addEventListener('durationchange', progress);
  audio.addEventListener('timeupdate', progress);
  audio.addEventListener('ended', () => {
    if (index < tracks.length - 1) play(index + 1);
    else updateButtons();
  });
  select(0);
  panel.hidden = false;
})();
