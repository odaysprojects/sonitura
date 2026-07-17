/* ============================================================
   THE ENGRAVING ROOM
   Procedural ornament for Glance: engine-turned guilloché in
   the manner of banknote lathe-work — dense, self-crossing,
   two-frequency trochoids, tone from line density and burin
   swell, never from grey. Drawn in ink on ivory, fresh for
   every visitor. No images anywhere.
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

  function roman(n) {
    const M = [[1000,"M"],[900,"CM"],[500,"D"],[400,"CD"],[100,"C"],[90,"XC"],
               [50,"L"],[40,"XL"],[10,"X"],[9,"IX"],[5,"V"],[4,"IV"],[1,"I"]];
    let out = "";
    for (const [v, s] of M) while (n >= v) { out += s; n -= v; }
    return out;
  }

  /* the hour this impression was pulled — a true serial, not a counterfeit */
  function stamp() {
    const d = new Date();
    const day = d.getDate();
    const suf = (day % 10 === 1 && day !== 11) ? "st"
              : (day % 10 === 2 && day !== 12) ? "nd"
              : (day % 10 === 3 && day !== 13) ? "rd" : "th";
    const months = ["January","February","March","April","May","June","July",
                    "August","September","October","November","December"];
    const hh = String(d.getHours()).padStart(2, "0");
    const mm = String(d.getMinutes()).padStart(2, "0");
    return `${hh}:${mm} on the ${day}${suf} of ${months[d.getMonth()]}, ${roman(d.getFullYear())}`;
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
     THE ROSETTE — engine-turning, as a lathe would cut it.
     mode "sun":  half-risen over the horizon (hero).
     mode "disc": full medallion (seals, the console).
     The plate is built in units of a 486-unit radius.
     ============================================================ */
  class Rosette {
    constructor(canvas, opts = {}) {
      this.c = canvas;
      this.mode = opts.mode || "sun";
      this.offsetX = opts.offsetX ?? 0.5;
      this.rand = mulberry32(opts.seed ?? SEED);
      this.phase = this.rand() * TAU;
      this.angle = 0;              /* idle rotation of the baked plate */
      this.env = 0;                /* listening pressure 0..1 */
      this.listening = false;
      this.speech = new Speech(this.rand);
      this.revealT = REDUCED ? 1 : 0;   /* draw-in progress */
      this._last = performance.now();
      this._buffer = document.createElement("canvas");
      this._resize();
      if ("ResizeObserver" in window) {
        let to = null;
        new ResizeObserver(() => { clearTimeout(to); to = setTimeout(() => this._resize(), 120); })
          .observe(canvas);
      }
      if (!REDUCED) this._loop();   /* under reduced motion the plate is printed once */
    }

    _resize() {
      const dpr = Math.min(2.5, devicePixelRatio || 1);
      const w = this.c.clientWidth || 600;
      const h = this.c.clientHeight || (this.mode === "sun" ? w * 0.5 : w);
      this.w = w; this.h = h; this.dpr = dpr;
      this.c.width = Math.round(w * dpr);
      this.c.height = Math.round(h * dpr);
      this._buffer.width = this.c.width;
      this._buffer.height = this.c.height;
      if (this.mode === "sun") {
        this.cx = w * this.offsetX; this.cy = h;
        this.scale = Math.min(h * 0.99, w * 0.49) / 490; this.small = false;
      } else {
        this.cx = w / 2; this.cy = h / 2;
        this.small = Math.min(w, h) < 230;   /* seals show the heart alone */
        this.scale = (Math.min(w, h) / 2) / (this.small ? 180 : 490);
      }
      this.bands = this._compose();
      this._bake();
      this._blit(0);
    }

    /* The plate. Three turned bands, separated by plain rings —
       every wave a two-frequency trochoid, amplitude under a tenth
       of its radius, phases stepped so crests nest into troughs. */
    _compose() {
      const B = [];
      const rr = mulberry32((SEED ^ 0x9E3779B9) >>> 0);
      const p0 = rr() * TAU, p1 = rr() * TAU, p2 = rr() * TAU;
      /* small plates take a coarser cut, so the lattice never mushes */
      const fine = this.scale > 0.26;
      const nHeart = fine ? 48 : 36, nMid = fine ? 60 : 42, nOut = fine ? 84 : 56;
      this.maxN = nOut;

      /* the boss — a quiet centre no burin touches */
      B.push({ kind: "circle", r: 46, a: 0.45, w: 0.5 });
      B.push({ kind: "circle", r: 51, a: 0.7, w: 0.6 });

      /* the heart — a rosette lattice with air between the cuts */
      for (let k = 0; k < 13; k++) {
        const R = 59 + k * 7;
        B.push({ r: R, waves: [[nHeart, R * 0.058, p0 + k * 0.42], [7, R * 0.045, -k * 0.26]],
                 a1: 0.55, a2: 0.84 });
      }
      B.push({ kind: "circle", r: 158, a: 0.75, w: 0.6 });
      B.push({ kind: "circle", r: 162.5, a: 0.6, w: 0.5 });

      /* the wide band — an open weave; paper does half the work */
      for (let k = 0; k < 22; k++) {
        B.push({ r: 172 + k * 6.8, waves: [[nMid, 7.4, p1 + k * 0.72], [11, 4.0, -k * 0.5]],
                 a1: 0.48, a2: 0.78 });
      }
      B.push({ kind: "circle", r: 338, a: 0.75, w: 0.6 });
      B.push({ kind: "circle", r: 343, a: 0.6, w: 0.5 });

      /* the outer band — finer, sparser cut */
      for (let k = 0; k < 16; k++) {
        B.push({ r: 352 + k * 6.9, waves: [[nOut, 5.4, p2 - k * 0.62], [13, 3.2, k * 0.4]],
                 a1: 0.44, a2: 0.72 });
      }

      /* the rim */
      let bands = B;
      if (this.small) {              /* seals: the heart alone, cleanly re-rimmed */
        bands = B.filter(b => b.r <= 165);
        bands.push({ kind: "circle", r: 171, a: 0.8, w: 0.7 },
                   { kind: "circle", r: 176, a: 0.55, w: 0.5 });
      } else {
        bands.push({ kind: "circle", r: 478, a: 0.8, w: 0.7 },
                    { kind: "circle", r: 483.5, a: 0.8, w: 0.5 });
      }

      for (const b of bands) b.drift = (rr() - 0.5) * 0.3;
      bands.sort((a, b2) => a.r - b2.r);
      return bands;
    }

    /* Two passes per ring: the full hairline, then the burin swell —
       arcs where the cut deepens, giving thick-and-thin without grey. */
    _paintPlate(ctx, phase, env, reveal) {
      const N = this.bands.length;
      ctx.clearRect(0, 0, this.w, this.h);
      ctx.save();
      ctx.translate(this.cx, this.cy);
      const lw = Math.max(0.42, 0.55 * Math.min(1, this.scale * 2.6));
      /* sample the highest cut at ≥9 points per period — a sine, not a chevron */
      const segs = Math.min(940, Math.max(300, (this.maxN || 60) * 9.5) | 0);
      const half = this.mode === "sun";
      const a0 = half ? Math.PI : 0, a1 = TAU;
      const swellAmp = 1 + env * 0.16;          /* the lathe does not inflate */
      const cut = 0.52 - env * 0.22;            /* pressure widens the burin  */

      for (let i = 0; i < N; i++) {
        if (i / N > reveal) break;              /* the bloom, inside out */
        const b = this.bands[i];
        if (b.kind === "circle") {
          ctx.strokeStyle = `rgba(${INK},${b.a})`;
          ctx.lineWidth = (b.w || 0.5);
          ctx.beginPath();
          ctx.arc(0, 0, b.r * this.scale, a0, a1);
          ctx.stroke();
          continue;
        }
        const ph = phase * (1 + b.drift);
        /* pass 1 — the hairline */
        ctx.strokeStyle = `rgba(${INK},${b.a1})`;
        ctx.lineWidth = lw;
        ctx.beginPath();
        for (let s = 0; s <= segs; s++) {
          const t = a0 + (s / segs) * (a1 - a0);
          let r = b.r;
          for (const [n, A, w0] of b.waves) r += A * swellAmp * Math.sin(n * t + w0 + ph);
          const x = Math.cos(t) * r * this.scale, y = Math.sin(t) * r * this.scale;
          s === 0 ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.stroke();
        /* pass 2 — the swell, on the deep side of the low-frequency wave */
        const [nLo, , wLo] = b.waves[1];
        ctx.strokeStyle = `rgba(${INK},${b.a2})`;
        ctx.lineWidth = lw * 1.75;
        ctx.beginPath();
        let pen = false;
        for (let s = 0; s <= segs; s++) {
          const t = a0 + (s / segs) * (a1 - a0);
          const deep = Math.sin(nLo * t + wLo + ph * 0.6);
          if (deep > cut) {
            let r = b.r;
            for (const [n, A, w0] of b.waves) r += A * swellAmp * Math.sin(n * t + w0 + ph);
            const x = Math.cos(t) * r * this.scale, y = Math.sin(t) * r * this.scale;
            pen ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
            pen = true;
          } else pen = false;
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
          this._settled = false;
        } else if (this.listening || this.env > 0.012) {
          const target = this.listening ? this.speech.tick(dt) : 0;
          this.env += (target - this.env) * Math.min(1, dt * (this.listening ? 14 : 5));
          this.phase += dt * (0.12 + this.env * 0.5); /* the lathe turns faster, not fatter */
          const ctx = this.c.getContext("2d");
          ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
          this._paintPlate(ctx, this.phase, this.env, 1);
          this._settled = false;
        } else {                                      /* at rest */
          this.env = 0;
          if (!this._settled) {                       /* one clean print, then stillness */
            this._settled = true;
            this._bake(); this._blit(this.mode === "disc" ? this.angle : 0);
          }
          if (this.mode === "disc") {                 /* medallions barely turn */
            this.angle += dt * 0.0026;                /* ≈ one turn in 40 minutes */
            if (Math.abs(this.angle - (this._shownAngle || 0)) > 0.0018) {
              this._shownAngle = this.angle;
              this._blit(this.angle);
            }
          }
          /* the sun holds still: a printed plate does not tilt off its horizon */
        }
        requestAnimationFrame(step);
      };
      requestAnimationFrame(step);
    }
  }

  /* ============================================================
     FLEURON — a linear run of the same lathe: crossing strands
     between two lozenges. Seeded per visit, drawn on arrival.
     ============================================================ */
  function fleuron(canvas, seed) {
    const r = mulberry32((seed ?? SEED) >>> 0);
    const dpr = Math.min(2.5, devicePixelRatio || 1);
    const w = canvas.clientWidth || 300, h = canvas.clientHeight || 22;
    canvas.width = w * dpr; canvas.height = h * dpr;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const strands = [];
    for (let s = 0; s < 6; s++) {
      const dir = s % 2 ? 1 : -1;
      strands.push({
        A: h * (0.26 + 0.1 * r()),
        f: TAU / (22 + r() * 8),
        ph: r() * TAU + s * 0.9,
        f2: TAU / (90 + r() * 60),
        ph2: r() * TAU,
        dir,
      });
    }
    const pad = 12;
    const yAt = (st, x) => h / 2 + st.dir * st.A * Math.sin(x * st.f + st.ph)
                          + 1.6 * Math.sin(x * st.f2 + st.ph2);

    const draw = (upToX) => {
      ctx.clearRect(0, 0, w, h);
      ctx.strokeStyle = `rgba(${INK},0.6)`;
      ctx.lineWidth = 0.6;
      for (const st of strands) {
        ctx.beginPath();
        for (let x = pad; x <= Math.min(upToX, w - pad); x += 1.4) {
          const y = yAt(st, x);
          x === pad ? ctx.moveTo(x, y) : ctx.lineTo(x, y);
        }
        ctx.stroke();
      }
      /* the lozenges at each end */
      ctx.fillStyle = `rgba(${INK},0.8)`;
      for (const x of [4.5, w - 4.5]) {
        ctx.beginPath();
        ctx.moveTo(x, h / 2 - 3.4); ctx.lineTo(x + 3.4, h / 2);
        ctx.lineTo(x, h / 2 + 3.4); ctx.lineTo(x - 3.4, h / 2);
        ctx.closePath(); ctx.fill();
      }
    };
    draw(w);   /* fully inked at once — print and full-page captures included */
    if (REDUCED || !("IntersectionObserver" in window)) return;
    const io = new IntersectionObserver((es) => {
      if (!es.some(e => e.isIntersecting)) return;
      io.disconnect();
      const t0 = performance.now();
      const tick = (now) => {
        const k = Math.min(1, (now - t0) / 1000);
        draw(pad + (w - pad * 2) * (1 - Math.pow(1 - k, 3)));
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
      this._rasterize();
      if ("ResizeObserver" in window) {
        let to = null;
        new ResizeObserver(() => {
          clearTimeout(to);
          to = setTimeout(() => { this._rasterize(); }, 150);
        }).observe(canvas);
      }
    }
    _rasterize() {
      const canvas = this.c;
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
                     roman, stamp, mulberry32, SEED, REDUCED };
})();
