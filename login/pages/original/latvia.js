// The site's mark falls apart into dots, and they become Latvia. Salikums: what is put together.
const figure = document.querySelector(".latvia");
const image = figure.querySelector("img");
const canvas = figure.querySelector("canvas");

const WIDTH = 1275;
const HEIGHT = 762;
const RIGA = [555, 365];
const HOLD = 350;
const FLIGHT = 1300;
const LATEST_START = 700;
// The five bars of the mark in its own 32 × 32 square: left, top, width, height.
const BARS = [
  [3, 3, 18, 5],
  [3, 8, 5, 13],
  [11, 11, 18, 5],
  [24, 16, 5, 8],
  [11, 24, 18, 5],
];

const easeOut = (t) => 1 - 2 ** (-10 * t);
const mix = (from, to, t) => from + (to - from) * t;

/** Evenly spread places inside the mark, in the middle of the picture. */
function placesInMark(count) {
  const size = HEIGHT * 0.62;
  const scale = size / 32;
  const area = BARS.reduce((sum, [, , w, h]) => sum + w * h, 0);
  const step = Math.sqrt(area / count);
  const places = [];
  for (const [left, top, width, height] of BARS)
    for (let y = top + step / 2; y < top + height; y += step)
      for (let x = left + step / 2; x < left + width; x += step)
        places.push([
          (WIDTH - size) / 2 + x * scale,
          (HEIGHT - size) / 2 + y * scale,
        ]);
  return places;
}

/** Every dot of the picture with the place in the mark it comes from. */
async function readDots() {
  const text = await (await fetch(image.src)).text();
  const circles = [...text.matchAll(/cx="(.+?)" cy="(.+?)" r="(.+?)"/g)];
  const dots = circles.map(([, x, y, r]) => ({ x: +x, y: +y, r: +r }));
  const places = placesInMark(dots.length);
  const farthest = WIDTH - RIGA[0];
  dots.sort((a, b) => a.x + a.y - b.x - b.y);
  places.sort(([ax, ay], [bx, by]) => ax + ay - bx - by);
  return dots.map((dot, i) => {
    const [fromX, fromY] =
      places[Math.floor((i / dots.length) * places.length)];
    const distance = Math.hypot(dot.x - RIGA[0], dot.y - RIGA[1]) / farthest;
    return { ...dot, fromX, fromY, start: HOLD + distance * LATEST_START };
  });
}

function draw(context, dots, elapsed) {
  context.clearRect(0, 0, WIDTH, HEIGHT);
  context.beginPath();
  for (const { x, y, r, fromX, fromY, start } of dots) {
    const t = easeOut(Math.min(1, Math.max(0, (elapsed - start) / FLIGHT)));
    const nowX = mix(fromX, x, t);
    const nowY = mix(fromY, y, t);
    const radius = mix(3.4, r, t);
    context.moveTo(nowX + radius, nowY);
    context.arc(nowX, nowY, radius, 0, 2 * Math.PI);
  }
  context.fill();
}

function play(dots) {
  const context = canvas.getContext("2d");
  const pixels = figure.clientWidth * Math.min(devicePixelRatio, 2);
  canvas.width = pixels;
  canvas.height = (pixels * HEIGHT) / WIDTH;
  context.scale(pixels / WIDTH, pixels / WIDTH);
  context.fillStyle = "#1d6b55";
  canvas.hidden = false;
  figure.dataset.moving = "";
  const began = performance.now();
  requestAnimationFrame(function frame(now) {
    const elapsed = Math.max(0, now - began);
    draw(context, dots, elapsed);
    if (elapsed < HOLD + LATEST_START + FLIGHT) requestAnimationFrame(frame);
    else rest();
  });
}

/** The picture itself takes over; it stays sharp at every size. */
function rest() {
  delete figure.dataset.moving;
  canvas.hidden = true;
}

const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const failed = document.querySelector('[aria-invalid="true"]');
if (!calm && !failed) readDots().then(play).catch(rest);
