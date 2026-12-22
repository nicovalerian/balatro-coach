import { useEffect, useRef } from "react";

// The moving backdrop: marbled bands of paint, drawn at a fifth of the screen size and scaled up
// with hard pixels. `mood` shifts the paint: calm (red and blue), win (gold), lose (red).
const FRAGMENT = `
precision mediump float;
uniform vec2 size; uniform float t; uniform vec3 a; uniform vec3 b;
void main() {
  vec2 p = (gl_FragCoord.xy - 0.5 * size) / size.y * 2.2;
  float r = length(p);
  float turn = 1.6 / (0.6 + r) + t * 0.05;
  p = mat2(cos(turn), -sin(turn), sin(turn), cos(turn)) * p;
  for (int i = 0; i < 4; i++) {
    float k = float(i) + 1.0;
    p += 0.42 / k * vec2(sin(p.y * k * 1.7 + t * 0.21 + k), cos(p.x * k * 1.5 - t * 0.17 + k * 2.0));
  }
  float v = 0.5 + 0.5 * sin(p.x * 1.6 + p.y * 1.1);
  float w = 0.5 + 0.5 * sin(p.y * 1.9 - p.x * 0.7 + 1.5);
  v = floor(v * 7.0) / 7.0;
  w = floor(w * 5.0) / 5.0;
  vec3 ink = vec3(0.045, 0.055, 0.085);
  vec3 c = mix(ink, a, smoothstep(0.35, 1.0, v) * 0.85);
  c = mix(c, b, smoothstep(0.45, 1.0, w) * 0.75);
  c *= 1.0 - 0.28 * smoothstep(0.6, 1.5, r);
  gl_FragColor = vec4(c, 1.0);
}`;

const MOODS = {
  calm: [[0.47, 0.12, 0.15], [0.05, 0.26, 0.44]],
  win: [[0.62, 0.38, 0.08], [0.42, 0.14, 0.12]],
  lose: [[0.56, 0.09, 0.1], [0.22, 0.07, 0.17]],
};

const SCALE = 5;

export default function Swirl({ mood = "calm" }) {
  const canvasRef = useRef(null);
  const moodRef = useRef(mood);
  const redrawRef = useRef(() => {});
  moodRef.current = mood;

  useEffect(() => {
    redrawRef.current();
  }, [mood]);

  useEffect(() => {
    const canvas = canvasRef.current;
    const gl = canvas.getContext("webgl", { antialias: false, alpha: false, powerPreference: "low-power" });
    if (!gl) return undefined; // the CSS gradient behind it stays

    const compile = (type, source) => {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      return shader;
    };
    const program = gl.createProgram();
    gl.attachShader(program, compile(gl.VERTEX_SHADER, "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }"));
    gl.attachShader(program, compile(gl.FRAGMENT_SHADER, FRAGMENT));
    gl.linkProgram(program);
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      canvas.style.display = "none";
      return undefined;
    }
    gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0);
    gl.bindAttribLocation(program, 0, "p");
    gl.vertexAttribPointer(gl.getAttribLocation(program, "p"), 2, gl.FLOAT, false, 0, 0);
    const at = Object.fromEntries(["size", "t", "a", "b"].map((name) => [name, gl.getUniformLocation(program, name)]));

    const still = window.matchMedia("(prefers-reduced-motion: reduce)");
    const paint = MOODS[moodRef.current].map((colour) => [...colour]);
    let frame = 0;
    let last = 0;

    const draw = (now) => {
      const target = MOODS[moodRef.current];
      const ease = still.matches ? 1 : 0.06;
      paint.forEach((colour, i) => colour.forEach((value, j) => (colour[j] = value + (target[i][j] - value) * ease)));
      gl.uniform2f(at.size, canvas.width, canvas.height);
      gl.uniform1f(at.t, still.matches ? 12 : 12 + now / 1000);
      gl.uniform3fv(at.a, paint[0]);
      gl.uniform3fv(at.b, paint[1]);
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    };
    const loop = (now) => {
      frame = requestAnimationFrame(loop);
      if (now - last < 48) return;
      last = now;
      draw(now);
    };
    const start = () => {
      cancelAnimationFrame(frame);
      if (still.matches || document.hidden) draw(performance.now());
      else frame = requestAnimationFrame(loop);
    };
    const resize = () => {
      canvas.width = Math.max(1, Math.ceil(window.innerWidth / SCALE));
      canvas.height = Math.max(1, Math.ceil(window.innerHeight / SCALE));
      gl.viewport(0, 0, canvas.width, canvas.height);
      draw(performance.now());
    };
    redrawRef.current = () => {
      if (still.matches) draw(0);
    };
    const lost = () => {
      cancelAnimationFrame(frame);
      canvas.style.display = "none";
    };

    resize();
    start();
    window.addEventListener("resize", resize);
    document.addEventListener("visibilitychange", start);
    still.addEventListener("change", start);
    canvas.addEventListener("webglcontextlost", lost);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", start);
      still.removeEventListener("change", start);
      canvas.removeEventListener("webglcontextlost", lost);
    };
  }, []);

  return <canvas ref={canvasRef} className="swirl" aria-hidden="true" />;
}
