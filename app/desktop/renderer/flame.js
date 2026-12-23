// Draws the 16x16 flame as square LED cells on a canvas.
let data = null;
const loading = fetch("assets/flame-frames.json").then((r) => r.json()).then((d) => { data = d; });

const reduceMotion = matchMedia("(prefers-reduced-motion: reduce)");

export function makeFlame(size, mood = "content") {
  const canvas = document.createElement("canvas");
  const ratio = window.devicePixelRatio || 1;
  canvas.width = size * ratio;
  canvas.height = size * ratio;
  canvas.style.width = size + "px";
  canvas.style.height = size + "px";
  const ctx = canvas.getContext("2d");
  const cell = size / 16;
  let frame = 0;
  let timer = null;
  let current = mood;

  function draw() {
    if (!data) return;
    const frames = data.moods[current];
    const text = frames[frame % frames.length];
    ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
    ctx.clearRect(0, 0, size, size);
    const gap = cell >= 8 ? 1 : 0;
    for (let i = 0; i < 256; i++) {
      const color = data.palette[data.alphabet.indexOf(text[i])];
      const x = (i % 16) * cell;
      const y = Math.floor(i / 16) * cell;
      ctx.fillStyle = color;
      ctx.fillRect(x + gap / 2, y + gap / 2, cell - gap, cell - gap);
    }
  }

  function start() {
    stop();
    draw();
    if (reduceMotion.matches) return;
    timer = setInterval(() => { frame++; draw(); }, 140);
  }

  function stop() {
    if (timer) clearInterval(timer);
    timer = null;
  }

  loading.then(start);
  return {
    canvas,
    setMood(name) {
      if (name === current) return;
      current = name;
      frame = 0;
      draw();
    },
    destroy: stop,
  };
}
