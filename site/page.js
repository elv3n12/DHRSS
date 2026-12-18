// Both downloads remain available, including when JavaScript is off.
const platform = navigator.userAgentData?.platform || navigator.platform;
document.documentElement.classList.toggle("pc", /^win/i.test(platform));

// A still ribbon of points, sampled at the current display resolution.
const canvas = document.querySelector("canvas");
const context = canvas.getContext("2d");
const dark = matchMedia("(prefers-color-scheme: dark)");

function drawSignal() {
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  const scale = Math.min(3, devicePixelRatio);
  canvas.width = width * scale;
  canvas.height = height * scale;
  context.scale(scale, scale);
  context.fillStyle = getComputedStyle(canvas).getPropertyValue("--beam");
  const spacing = Math.max(4, Math.min(7, width / 212));
  const rows = Math.max(12, Math.round(height / 7));
  for (let col = 0; col <= width / spacing; col++) {
    const x = col * spacing;
    const t = x / width;
    const u = (t - .5) * 2;
    const strength = Math.exp(-(((Math.abs(u) - .42) * 3.2) ** 2));
    const wave = u * 10 + Math.sin(u * 7) * .55;
    for (let row = 0; row <= rows; row++) {
      const v = 2 * row / rows - 1;
      const twist = Math.sin(wave + v * 1.55 + .22);
      const envelope = .08 + .19 * strength;
      const y = .5 + twist * envelope + v * (.106 + .065 * strength)
        + .045 * Math.cos(2.9 * wave - v * .6);
      context.globalAlpha = (.22 + strength * .7) * (.96 - .63 * Math.abs(v));
      context.beginPath();
      context.arc(x + 2.4 * v * spacing, height * y, spacing * (.14 + .058 * strength), 0, Math.PI * 2);
      context.fill();
    }
  }
}

if (context) {
  new ResizeObserver(drawSignal).observe(canvas);
  dark.addEventListener("change", drawSignal);
}
