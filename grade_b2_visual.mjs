// B2（五重塔の雪景色）の「見た目」の採点。index.html を本物のブラウザ（Chromium）で開き、
// キーを押して、描画中の three.js のシーンと画面の色を調べる。人が目で見る代わりに使う。
//
// 例:  node grade_b2_visual.mjs ~/work/b2-glimmer-low
//      node grade_b2_visual.mjs ~/work/b2-glimmer-low --shots shots/glimmer-low   # 画面の画像も残す
// 準備（最初の1回）: npm install && npx playwright install --with-deps chromium
//
// 環境変数 THREE_DIR に three のフォルダを渡すと、CDN の代わりにそれを使う（ネットなしで動かすとき）。
import fs from "node:fs";
import http from "node:http";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";

const args = process.argv.slice(2);
const opt = n => { const i = args.indexOf(n); return i >= 0 ? args.splice(i, 2)[1] : null; };
const shots = opt("--shots");
const dir = path.resolve((args[0] || "").replace(/^~/, os.homedir()));
if (!args[0] || !fs.existsSync(path.join(dir, "index.html"))) {
  console.log("使い方: node grade_b2_visual.mjs <作業フォルダ> [--shots <画像の保存先>]"); process.exit(2);
}
let chromium;
try { ({ chromium } = createRequire(import.meta.url)("playwright")); }
catch { console.log("判定不能: playwright がありません（npm install && npx playwright install --with-deps chromium）"); process.exit(3); }

// ---------------------------------------------------------------- 作業フォルダを配信する（読むだけ）
const MIME = { ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css", ".json": "application/json", ".png": "image/png" };
const server = http.createServer((q, r) => {
  const f = path.join(dir, decodeURIComponent(new URL(q.url, "http://x").pathname).replace(/\/$/, "/index.html"));
  if (!f.startsWith(dir + path.sep) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { r.writeHead(404).end(); return; }
  r.writeHead(200, { "content-type": (MIME[path.extname(f)] || "application/octet-stream") + "; charset=utf-8" }).end(fs.readFileSync(f));
});
await new Promise(ok => server.listen(0, "127.0.0.1", ok));
const url = `http://127.0.0.1:${server.address().port}/index.html`;

// ---------------------------------------------------------------- three.js の描画を横からのぞく差し込み
const wrapper = raw => `
import * as T from ${JSON.stringify(raw)};
export * from ${JSON.stringify(raw)};
export class WebGLRenderer extends T.WebGLRenderer {
  constructor(p = {}) {
    super({ ...p, preserveDrawingBuffer: true });
    const draw = this.render;
    const cap = globalThis.__cap = { T, renderer: this, draw, frames: 0 };
    this.render = (s, c) => { draw.call(this, s, c); if (s.isScene && c) { cap.scene = s; cap.camera = c; cap.frames++; } };
  }
}`;

function probe() {                                  // ブラウザの中で動く
  const { T, renderer, draw, scene, camera, frames } = globalThis.__cap;
  scene.updateMatrixWorld(true);
  const objs = [], singles = {};
  (function walk(o) {
    if (!o.visible) return;
    const e = o.matrixWorld.elements;
    if (o.isInstancedMesh) {
      const n = o.count, a = o.instanceMatrix.array, step = Math.max(1, Math.floor(n / 400)), ys = [];
      for (let i = 0; i < n; i += step) ys.push(e[1] * a[i * 16 + 12] + e[5] * a[i * 16 + 13] + e[9] * a[i * 16 + 14] + e[13]);
      objs.push({ id: o.uuid, n, ys });
    } else if (o.isPoints && o.geometry.attributes.position) {
      const p = o.geometry.attributes.position, n = Math.min(p.count, o.geometry.drawRange.count), step = Math.max(1, Math.floor(n / 400)), ys = [];
      for (let i = 0; i < n; i += step) ys.push(e[1] * p.getX(i) + e[5] * p.getY(i) + e[9] * p.getZ(i) + e[13]);
      const u = o.material.uniforms || {};
      objs.push({ id: o.uuid, n, ys, shader: JSON.stringify(Object.fromEntries(Object.entries(u).filter(([, v]) => typeof v.value === "number").map(([k, v]) => [k, v.value]))) });
    } else if ((o.isMesh || o.isSprite) && o.parent) {
      const g = singles[o.parent.uuid] ||= { id: "group:" + o.parent.uuid, n: 0, ys: [] };
      g.n++; g.ys.push(e[13]);
    }
    o.children.forEach(walk);
  })(scene);
  objs.push(...Object.values(singles));
  // いつも同じ位置のカメラで描き直して、画面の色を測る（自動で回るカメラの影響を消す）
  let sky = null, white = null, spread = null;
  const gl = renderer.getContext(), w = gl.drawingBufferWidth, h = gl.drawingBufferHeight;
  if (camera.isPerspectiveCamera) {
    const cam = new T.PerspectiveCamera(50, w / h, 0.1, 800);
    cam.position.set(46, 30, 62); cam.lookAt(0, 20, 0); cam.updateMatrixWorld(true);
    draw.call(renderer, scene, cam);
  }
  const px = new Uint8Array(w * h * 4);
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px);
  let cs = 0, cn = 0, wn = 0, wt = 0, m = 0, m2 = 0, t = 0;
  for (let y = 0; y < h; y += 3) for (let x = 0; x < w; x += 3) {
    const i = (y * w + x) * 4, r = px[i], g = px[i + 1], b = px[i + 2], hi = Math.max(r, g, b), lo = Math.min(r, g, b), l = (r + g + b) / 3;
    t++; m += l; m2 += l * l;
    if (y > h * 0.88) { cs += hi - lo; cn++; }                       // 上の端 = 空
    if (y < h * 0.6) { wt++; if (hi - lo < 40 && l > 110) wn++; }    // 下のほう = 庭
  }
  sky = cs / cn; white = wn / wt; spread = Math.sqrt(m2 / t - (m / t) ** 2);
  const col = c => c && c.isColor ? { chroma: (Math.max(c.r, c.g, c.b) - Math.min(c.r, c.g, c.b)) * 255, hex: c.getHexString() } : null;
  return { frames, objs, total: objs.reduce((a, o) => a + o.n, 0), sky, white, spread, fog: scene.fog ? col(scene.fog.color) : null,
    bg: col(scene.background), cam: { ortho: !!camera.isOrthographicCamera, pos: camera.position.toArray().map(v => +v.toFixed(1)) } };
}

const results = [];
const check = (name, ok, detail = "") => { results.push(ok); console.log(`${ok ? "○" : "×"} ${name}${detail ? `（${detail}）` : ""}`); };
const finish = async code => {
  console.log(`合計: ${results.filter(Boolean).length}/${results.length}`);
  await browser?.close(); server.close(); process.exit(code ?? (results.every(Boolean) ? 0 : 1));
};

let browser;
try {
  browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
} catch (e) { console.log("判定不能: ブラウザを起動できません: " + e.message.split("\n")[0]); server.close(); process.exit(3); }
const page = await browser.newPage({ viewport: { width: 640, height: 420 } });
const errors = [], netFail = [];
page.on("pageerror", e => errors.push(e.message.split("\n")[0]));
page.on("console", m => { if (m.type() === "error" && !/favicon|Failed to load resource/.test(m.text())) errors.push(m.text().split("\n")[0]); });
page.on("requestfailed", r => { if (/three/.test(r.url())) netFail.push(r.url()); });

const isCore = /\/three(@[^/]+)?\/build\/three\.module(\.min)?\.js(\?raw)?$/;
await page.route(/\/three(@[^/]+)?\//, async route => {
  const u = route.request().url();
  if (isCore.test(u) && !u.endsWith("?raw")) return route.fulfill({ contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: wrapper(u + "?raw") });
  if (process.env.THREE_DIR) {
    const f = path.join(process.env.THREE_DIR, u.replace(/\?raw$/, "").replace(/^.*?\/three(@[^/]+)?\//, ""));
    return fs.existsSync(f) ? route.fulfill({ contentType: "text/javascript", headers: { "access-control-allow-origin": "*" }, body: fs.readFileSync(f) }) : route.abort();
  }
  return route.continue();
});

const frames = () => page.evaluate(() => globalThis.__cap?.frames || 0);
async function settle(n = 3) {                       // n コマ描き終わるまで待つ
  const from = await frames(), until = Date.now() + 60000;
  while (await frames() < from + n) { if (Date.now() > until) throw new Error("描画が止まっています"); await page.waitForTimeout(50); }
}
const press = async k => { await page.keyboard.press(k); await settle(); };
const shoot = async n => { if (shots) { fs.mkdirSync(shots, { recursive: true }); await page.screenshot({ path: path.join(shots, n + ".png") }); } };

try {
  await page.goto(url, { waitUntil: "load" });
  try { await page.waitForFunction(() => globalThis.__cap?.frames >= 3, null, { timeout: 60000 }); }
  catch {
    if (netFail.length) { console.log("判定不能: three.js を取得できません: " + netFail[0]); await browser.close(); server.close(); process.exit(3); }
    check("庭が画面に表示される", false, errors[0] || "描画が始まらない");
    while (results.length < 10) results.push(false);              // 何も映らなければ、残りの項目も確認できないので×
    await finish(1);
  }
  const snowN = await page.evaluate(() => globalThis.PAGODA_SNOW?.snow?.length || 0);
  const normal = await page.evaluate(probe); await shoot("1-normal");
  check("庭が画面に表示される", normal.spread > 8 && normal.total > 1000);

  // --- 1〜3 の視点。元のコード（b2/base）のカメラ位置と比べる
  const VIEW = { 1: [0, 23, 120], 2: [120, 23, 0], 3: [0, 160, 0] };
  const views = async () => {
    let ok = true;
    for (const k of "123") { await press(k); const c = (await page.evaluate(probe)).cam; ok &&= c.ortho && c.pos.every((v, i) => Math.abs(v - VIEW[k][i]) < 2); }
    return ok;
  };
  const camNormal = await views();
  await press("0");

  // --- S: 雪景色にする
  await press("s");
  const s1 = await page.evaluate(probe); await settle(3); const s2 = await page.evaluate(probe); await shoot("2-snow");
  const before = new Set(normal.objs.map(o => o.id));
  const need = Math.max(1000, (snowN || 40000) * 0.9);
  const snowOn = p => p.total - normal.total >= need || p.white - normal.white >= 0.25;
  const pct = v => Math.round(v * 100) + "%";
  check("S キーで雪が積もる", snowOn(s1), `白い部分 ${pct(normal.white)} → ${pct(s1.white)}`);
  const falling = s1.objs.filter(o => !before.has(o.id) && o.n >= 20 && o.n <= 20000).some(o => {
    const p = s2.objs.find(x => x.id === o.id);
    if (!p) return false;
    if (o.shader && o.shader !== p.shader && o.shader !== "{}") return true;     // シェーダーで動かす雪
    const d = o.ys.map((y, i) => p.ys[i] - y);
    return d.filter(v => v < -0.001).length >= d.length * 0.7;
  });
  check("雪が舞い落ちる", falling);
  // 色味の弱さで「灰色寄り」を見る。霧の色が元から弱いことはないので、割合で比べる
  const gray = (a, b) => b <= Math.max(18, a * 0.6);
  const grayFog = p => !p.fog || !normal.fog ? false : gray(normal.fog.chroma, p.fog.chroma);
  check("空が灰色寄りになる", gray(normal.sky, s1.sky), `色味 ${normal.sky.toFixed(0)} → ${s1.sky.toFixed(0)}`);
  check("霧が灰色寄りになる", grayFog(s1), `#${normal.fog?.hex} → #${s1.fog?.hex ?? "なし"}`);

  const changed = snowOn(s1) || falling || grayFog(s1);              // 何も変わっていなければ、以降の「戻る・崩れない」も×にする
  const none = "雪景色にならない";

  // --- もう一度 S: 元に戻る
  const isNormal = p => Math.abs(p.total - normal.total) <= 5 && Math.abs(p.sky - normal.sky) <= 8 && p.fog?.hex === normal.fog?.hex;
  await press("s");
  const off = isNormal(await page.evaluate(probe));
  check("もう一度 S で元に戻る", changed && off, changed ? "" : none);

  // --- 雪景色のまま視点を切り替える
  await press("s");
  const camSnow = await views();
  check("1〜3 の視点切り替えが通常でも雪景色でも動く", camNormal && camSnow);
  await press("0");
  const back = await page.evaluate(probe); await shoot("3-back");
  const allSnow = snowOn(back) && gray(normal.sky, back.sky) && grayFog(back);
  check("視点を 0 に戻しても表示が崩れない", changed && !back.cam.ortho && (allSnow || isNormal(back)), !changed ? none : allSnow ? "雪景色のまま" : isNormal(back) ? "通常に戻る" : "雪と空がちぐはぐ");

  // --- 別の視点にいる間に S を押す
  if (allSnow) await press("s");
  await press("1"); await press("s"); await press("0");
  const mix = await page.evaluate(probe);
  const mixSnow = snowOn(mix) && gray(normal.sky, mix.sky) && grayFog(mix);
  check("別の視点で S を押しても表示が崩れない", changed && (mixSnow || isNormal(mix)), !changed ? none : mixSnow ? "雪景色" : isNormal(mix) ? "通常" : "雪と空がちぐはぐ");
  check("実行中のエラーが無い", errors.length === 0, errors[0] || "");
} catch (e) { check("最後まで動く", false, errors[0] || e.message.split("\n")[0]); }
await finish();
