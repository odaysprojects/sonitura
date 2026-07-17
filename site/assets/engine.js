/* ============================================================
   THE ENGRAVING ROOM
   Procedural ornament for Glance: guilloché rosettes, damped
   harmonograph fleurons, and a seismograph wave strip — drawn
   in ink on ivory, fresh for every visitor. No images anywhere.
   ============================================================ */
(() => {
  "use strict";

  const TAU = Math.PI * 2;
  const REDUCED = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const INK = "34,29,18"; /* rgb of --ink */

  /* ---------- seeded randomness: this visit's impression ---------- */
  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0; a = (a + 0x6D2B79F5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }
  const SEED = crypto.getRandomValues(new Uint32Array(1))[0] >>> 0;
  const IMPRESSION = 1000 + (SEED % 9000); /* Nº of this impression */

  function roman(n) {
    const M = [[1000,"M"],[900,"CM"],[500,"D"],[400,"CD"],[100,"C"],[90,"XC"],
               [50,"L"],[40,"XL"],[10,"X"],[9,"IX"],[5,"V"],[4,"IV"],[1,"I"]];
    let out = "";
    for (const [v, s] of M) while (n >= v) { out += s; n -= v; }
    return out;
  }

  /* ---------- a synthetic speaking voice (amplitude only) ---------- */
  class Speech {
    constructor(rnd) { this.r = rnd || Math.random; this.env = 0; this.t = 0;
                       this.target = 0; this.until = 0; this.syll = 0; }
    tick(dt) {
      this.t += dt;
      if (this.t >= this.until) {
        this.syll++;
        if (this.syll % 9 === 0) {            /* breath between phrases */
          this.target = 0.03; this.until = this.t + 0.24 + 0.3 * this.r();
        } else if (this.target > 0.3) {       /* consonant gap */
          this.target = 0.05 + 0.1 * this.r(); this.until = this.t + 0.04 + 0.08 * this.r();
        } else {                              /* a voiced syllable */
          this.target = 0.45 + 0.5 * this.r(); this.until = this.t + 0.09 + 0.13 * this.r();
        }
      }
      this.env += (this.target - this.env) * Math.min(1, dt * 16);
      return this.env;
    }
  }

  /* ============================================================
     THE ROSETTE — a banknote-engine sun.
     mode "sun":  half-risen over the horizon (hero, console).
     mode "disc": full circle (seals, small ornaments).
     ============================================================ */
  class Rosette {
    constructor(canvas, opts = {}) {
      this.c = canvas;
      this.mode = opts.mode || "sun";
      this.rand = mulberry32(opts.seed ?? SEED);
      this.phase = this.rand() * TAU;
      this.angle = 0;              /* idle rotation of the baked plate */
      this.env = 0;                /* listening amplitude 0..1 */
      this.listening = false;
      this.speech = new Speech(this.rand);
      this.revealT = REDUCED ? 1 : 0;   /* draw-in progress */
      this._raf = null;
      this._last = performance.now();
      this._buffer = document.createElement("canvas");
      this._resize();
      if ("ResizeObserver" in window) {
        let to = null;
        new ResizeObserver(() => { clearTimeout(to); to = setTimeout(() => this._resize(), 120); })
          .observe(canvas);
      }
      this._loop();
    }

    _resize() {
      const dpr = Math.min(2.5, devicePixelRatio || 1);
      const w = this.c.clientWidth || 600;
      const h = this.c.clientHeight || (this.mode === "sun" ? w * 0.56 : w);
      this.w = w; this.h = h; this.dpr = dpr;
      this.c.width = Math.round(w * dpr);
      this.c.height = Math.round(h * dpr);
      this._buffer.width = this.c.width;
      this._buffer.height = this.c.height;
      if (this.mode === "sun") { this.cx = w / 2; this.cy = h;
        this.scale = Math.min(h * 0.98, w * 0.49) / 640; this.small = false; }
      else { this.cx = w / 2; this.cy = h / 2;
        this.small = Math.min(w, h) < 230;   /* seals & medallions: zoom to the heart */
        this.scale = (Math.min(w, h) / 2) / (this.small ? 475 : 640); }
      this.bands = this._compose();
      this._bake();
    }

    /* The plate: bands of the engine-turned pattern, inside out. */
    _compose() {
      const B = [];
      const px = this.scale;                 /* one plate unit in css px */
      const detail = this.scale > 0.30 ? 3 : (this.scale > 0.055 ? 2 : 1);
      const rr = mulberry32((SEED ^ 0x9E3779B9) >>> 0);

      /* engraved ground — concentric guides */
      const guideStep = detail === 3 ? 24.5 : detail === 2 ? 49 : 98;
      for (let r = 72; r <= 556; r += guideStep)
        B.push({ kind: "circle", r, a: 0.13 });

      /* the heart: eight-petal engine work */
      for (let k = 0; k < 4; k++)
        B.push({ waves: [[8, 34 - 4 * k]], r: 98 + k * 13, a: 0.46, ph: k * 0.62, g: 0.7 });
      if (detail >= 2)
        for (let k = 0; k < 3; k++)
          B.push({ waves: [[16, 9 - k]], r: 118 + k * 9, a: 0.32, ph: 0.3 + k * 0.4, g: 0.9 });

      /* inner lace */
      if (detail >= 2)
        for (let k = 0; k < (detail === 3 ? 9 : 5); k++)
          B.push({ waves: [[27, 7], [9, 3]], r: 172 + k * 6.5, a: 0.26, ph: k * 0.22, g: 1.6 });

      /* cable braid A — two strands crossing */
      for (const s of [1, -1])
        for (let k = 0; k < (detail === 3 ? 3 : 2); k++)
          B.push({ waves: [[24, s * (11 - 2 * k)]], r: 262 + k * 5, a: 0.40, ph: 0, g: 1.1 });

      /* mid lace band */
      if (detail >= 2)
        for (let k = 0; k < (detail === 3 ? 12 : 6); k++)
          B.push({ waves: [[42, 6.2], [14, 2.2]], r: 334 + k * 5.4, a: 0.24, ph: k * 0.19, g: 2.1 });

      /* cable braid B */
      for (const s of [1, -1])
        for (let k = 0; k < (detail === 3 ? 3 : 2); k++)
          B.push({ waves: [[30, s * (9 - 1.6 * k)]], r: 430 + k * 4.6, a: 0.34, ph: 0.5, g: 1.3 });

      /* outer lace, finest work */
      if (detail === 3)
        for (let k = 0; k < 10; k++)
          B.push({ waves: [[48, 4.6]], r: 488 + k * 4.4, a: 0.20, ph: k * 0.31, g: 2.6 });

      /* the rim */
      B.push({ kind: "circle", r: 538, a: 0.52 });
      B.push({ kind: "circle", r: 543, a: 0.28 });

      /* seals show only the heart of the plate, re-rimmed */
      let bands = B;
      if (this.small) {
        bands = B.filter(b => b.r <= 445);
        bands.push({ kind: "circle", r: 458, a: 0.5 }, { kind: "circle", r: 464, a: 0.26 });
      }
      /* per-visit variance: each band leans slightly its own way */
      for (const b of bands) b.drift = (rr() - 0.5) * 0.8;
      /* radial order for the draw-in bloom */
      bands.sort((a, b2) => a.r - b2.r);
      void px;
      return bands;
    }

    _paintPlate(ctx, phase, env, reveal) {
      const N = this.bands.length;
      ctx.clearRect(0, 0, this.w, this.h);
      ctx.save();
      ctx.translate(this.cx, this.cy);
      ctx.lineWidth = Math.max(0.55, 0.72 * Math.min(1, this.scale * 2.4));
      const segs = this.scale > 0.30 ? 440 : 300;
      const half = this.mode === "sun";
      const a0 = half ? Math.PI : 0, a1 = half ? TAU : TAU;

      /* rays of the risen sun */
      if (this.mode === "sun" && reveal > 0.85) {
        const rayA = Math.min(1, (reveal - 0.85) / 0.15);
        ctx.strokeStyle = `rgba(${INK},${0.09 * rayA})`;
        ctx.beginPath();
        for (let d = 0; d <= 180; d += 1.5) {
          const t = Math.PI + (d / 180) * Math.PI;
          const r1 = 556 * this.scale, r2 = (d % 15 === 0 ? 634 : 604) * this.scale;
          ctx.moveTo(Math.cos(t) * r1, Math.sin(t) * r1);
          ctx.lineTo(Math.cos(t) * r2, Math.sin(t) * r2);
        }
        ctx.stroke();
        ctx.strokeStyle = `rgba(${INK},${0.16 * rayA})`;
        ctx.beginPath();
        for (let d = 0; d <= 180; d += 15) {
          const t = Math.PI + (d / 180) * Math.PI;
          ctx.moveTo(Math.cos(t) * 556 * this.scale, Math.sin(t) * 556 * this.scale);
          ctx.lineTo(Math.cos(t) * 634 * this.scale, Math.sin(t) * 634 * this.scale);
        }
        ctx.stroke();
      }

      for (let i = 0; i < N; i++) {
        if (i / N > reveal) break;              /* the bloom, inside out */
        const b = this.bands[i];
        ctx.strokeStyle = `rgba(${INK},${b.a})`;
        ctx.beginPath();
        if (b.kind === "circle") {
          ctx.arc(0, 0, b.r * this.scale, a0, a1);
        } else {
          const swell = 1 + env * (b.g || 1) * 0.75;
          const ph = phase * (1 + b.drift) + (b.ph || 0);
          for (let s = 0; s <= segs; s++) {
            const t = a0 + (s / segs) * (a1 - a0);
            let r = b.r;
            for (const [n, A] of b.waves) r += A * swell * Math.sin(n * t + ph);
            const x = Math.cos(t) * r * this.scale, y = Math.sin(t) * r * this.scale;
            s === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
          }
        }
        ctx.stroke();
      }
      ctx.restore();
    }

    _bake() {
      const bctx = this._buffer.getContext("2d");
      bctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
      this._paintPlate(bctx, this.phase, this.env, this.revealT >= 1 ? 1 : this.revealT);
    }

    _blit(rotation) {
      const ctx = this.c.getContext("2d");
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, this.c.width, this.c.height);
      ctx.save();
      ctx.translate(this.cx * this.dpr, this.cy * this.dpr);
      ctx.rotate(rotation);
      ctx.translate(-this.cx * this.dpr, -this.cy * this.dpr);
      ctx.drawImage(this._buffer, 0, 0);
      ctx.restore();
    }

    listen(on) {
      if (REDUCED) return;
      this.listening = on;
      if (on) this.speech = new Speech(this.rand);
    }

    _loop() {
      const step = (now) => {
        const dt = Math.min(0.05, (now - this._last) / 1000);
        this._last = now;

        if (this.revealT < 1) {                       /* the engraving arrives */
          this.revealT = Math.min(1, this.revealT + dt / 1.4);
          this._bake(); this._blit(0);
        } else if (this.listening || this.env > 0.012) {
          const target = this.listening ? this.speech.tick(dt) : 0;
          this.env += (target - this.env) * Math.min(1, dt * (this.listening ? 14 : 5));
          this.phase += dt * 1.5;
          const ctx = this.c.getContext("2d");
          ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
          this._paintPlate(ctx, this.phase, this.env, 1);
        } else if (!REDUCED) {                        /* at rest: barely turning */
          this.env = 0;
          this.angle += dt * 0.0026;                  /* ≈ one turn in 40 minutes */
          this._blit(this.angle);
        }
        this._raf = requestAnimationFrame(step);
      };
      this._raf = requestAnimationFrame(step);
    }
  }

  /* ============================================================
     FLEURON — a damped harmonograph flourish, unique per visit.
     ============================================================ */
  function fleuron(canvas, seed) {
    const r = mulberry32((seed ?? SEED) >>> 0);
    const dpr = Math.min(2.5, devicePixelRatio || 1);
    const w = canvas.clientWidth || 220, h = canvas.clientHeight || 56;
    canvas.width = w * dpr; canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const f1 = 2, f2 = 6 + (r() - 0.5) * 0.08, f3 = 3 + (r() - 0.5) * 0.06;
    const p1 = r() * TAU, p2 = r() * TAU, p3 = r() * TAU;
    const d1 = 0.055 + r() * 0.03, d2 = 0.10 + r() * 0.05, d3 = 0.06 + r() * 0.03;
    const pts = [];
    for (let t = 0; t < 26; t += 0.012) {
      const x = w / 2 + (w * 0.42) * Math.sin(f1 * t + p1) * Math.exp(-d1 * t)
                     + (w * 0.055) * Math.sin(f2 * t + p2) * Math.exp(-d2 * t);
      const y = h / 2 + (h * 0.40) * Math.sin(f3 * t + p3) * Math.exp(-d3 * t);
      pts.push([x, y]);
    }
    const draw = (upTo) => {
      ctx.clearRect(0, 0, w, h);
      ctx.strokeStyle = `rgba(${INK},0.62)`;
      ctx.lineWidth = 0.8;
      ctx.beginPath();
      for (let i = 0; i < upTo; i++)
        i === 0 ? ctx.moveTo(pts[0][0], pts[0][1]) : ctx.lineTo(pts[i][0], pts[i][1]);
      ctx.stroke();
    };
    if (REDUCED || !("IntersectionObserver" in window)) { draw(pts.length); return; }
    draw(0);
    const io = new IntersectionObserver((es) => {
      if (!es.some(e => e.isIntersecting)) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (now) => {
        const k = Math.min(1, (now - t0) / 1100);
        draw(Math.floor(pts.length * (1 - Math.pow(1 - k, 3))));
        if (k < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }, { threshold: 0.4 });
    io.observe(canvas);
  }

  /* ============================================================
     WAVE STRIP — the question, as an instrument records it.
     ============================================================ */
  class WaveStrip {
    constructor(canvas) {
      this.c = canvas;
      const dpr = this.dpr = Math.min(2.5, devicePixelRatio || 1);
      this.w = canvas.clientWidth || 520; this.h = canvas.clientHeight || 56;
      canvas.width = this.w * dpr; canvas.height = this.h * dpr;
      this.ctx = canvas.getContext("2d");
      this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      this.clear();
    }
    clear() {
      const { ctx, w, h } = this;
      ctx.clearRect(0, 0, w, h);
      ctx.strokeStyle = `rgba(${INK},0.28)`;
      ctx.lineWidth = 0.7;
      ctx.beginPath(); ctx.moveTo(0, h / 2); ctx.lineTo(w, h / 2); ctx.stroke();
      this.x = 6;
    }
    tick(env, dt) {
      if (this.x > this.w - 6) return;
      const { ctx, h } = this;
      const up = 3 + env * (h * 0.40), dn = 2 + env * (h * 0.26);
      ctx.strokeStyle = `rgba(${INK},0.62)`;
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      ctx.moveTo(this.x, h / 2 - up); ctx.lineTo(this.x, h / 2 + dn);
      ctx.stroke();
      this.x += Math.max(1.1, 96 * dt);
    }
    end() {                                  /* the diamond full stop */
      const { ctx, h } = this, x = this.x + 3, y = h / 2, s = 3.2;
      ctx.fillStyle = "rgba(112,47,33,0.85)"; /* oxblood */
      ctx.beginPath();
      ctx.moveTo(x, y - s); ctx.lineTo(x + s, y); ctx.lineTo(x, y + s); ctx.lineTo(x - s, y);
      ctx.closePath(); ctx.fill();
    }
  }

  /* ---------- the typewriter (Courier lines arrive as typed) ---------- */
  function typewrite(el, text, cps = 46) {
    if (REDUCED) { el.textContent = text; return Promise.resolve(); }
    el.textContent = "";
    return new Promise((res) => {
      let i = 0, last = performance.now(), acc = 0;
      const step = (now) => {
        acc += (now - last) / 1000; last = now;
        const want = Math.min(text.length, Math.floor(acc * cps));
        if (want > i) { el.textContent = text.slice(0, want); i = want; }
        i < text.length ? requestAnimationFrame(step) : res();
      };
      requestAnimationFrame(step);
    });
  }

  window.Engrave = { Rosette, fleuron, WaveStrip, Speech, typewrite,
                     roman, mulberry32, SEED, IMPRESSION, REDUCED };
})();
