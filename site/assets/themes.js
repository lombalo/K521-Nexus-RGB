const gallery = document.querySelector('.themes');
const photo = gallery.querySelector('img');
const choices = [...gallery.querySelectorAll('[data-file]')];
const play = gallery.querySelector('.play');
let index = 0, timer, start;
function show(n) {
  index = (n + choices.length) % choices.length;
  const choice = choices[index];
  photo.src = new URL(choice.dataset.file + '.png', photo.src);
  photo.alt = 'K521 Nexus RGB · ' + choice.title;
  gallery.querySelector('strong').textContent = choice.title;
  choices.forEach((item,i) => item.setAttribute('aria-pressed', i === index));
}
function running(on) {
  clearInterval(timer);
  timer = on ? setInterval(() => show(index+1), 5000) : null;
  play.textContent = on ? 'Ⅱ' : '▶';
  play.setAttribute('aria-label', on ? play.dataset.pause : play.dataset.start);
}
function select(n) { running(false); show(n); }
choices.forEach((item,i) => item.onclick = () => select(i));
play.onclick = () => running(!timer);
gallery.onkeydown = e => {
  if (['ArrowLeft','ArrowRight'].includes(e.key)) {
    e.preventDefault();
    select(index + (e.key === 'ArrowLeft' ? -1 : 1));
    choices[index].focus();
  }
};
photo.ontouchstart = e => start = e.touches[0].clientX;
photo.ontouchend = e => {
  const dx = start - e.changedTouches[0].clientX;
  if (Math.abs(dx)>45) select(index + Math.sign(dx));
};
running(!matchMedia('(prefers-reduced-motion: reduce)').matches);
