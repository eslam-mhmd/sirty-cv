/* Sirty worker: static page + demo images + one-time activation codes.
   Codes and the admin password are stored only as PBKDF2 hashes in a
   single Durable Object (strongly consistent, so a used code is marked
   used immediately everywhere). A code works once, on one device,
   and grants 7 days of downloads in that browser. */
const HTML_GZ_B64 = "__SIRTY_HTML_GZ_B64__";
let htmlPromise = null;
function getHtml() {
  if (!htmlPromise) {
    const bytes = Uint8Array.from(atob(HTML_GZ_B64), c => c.charCodeAt(0));
    const stream = new Blob([bytes]).stream()
      .pipeThrough(new DecompressionStream("gzip"));
    htmlPromise = new Response(stream).text();
  }
  return htmlPromise;
}

const CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"; /* no I, L, O, 0, 1 */
const CODE_RE = /^SRT-[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{6}$/;
const SESSION_TTL = 12 * 60 * 60;          /* admin session: 12 hours */
const ACTIVATION_DAYS = 7;
const RATE_LIMIT = 10;                     /* failed tries per IP ... */
const RATE_WINDOW = 15 * 60;               /* ... per 15 minutes */

function json(data, status, extraHeaders) {
  return new Response(JSON.stringify(data), {
    status: status || 200,
    headers: Object.assign({
      "content-type": "application/json; charset=utf-8",
      "cache-control": "no-store",
      "x-content-type-options": "nosniff"
    }, extraHeaders || {})
  });
}
function hex(bytes) {
  return Array.from(new Uint8Array(bytes))
    .map(b => b.toString(16).padStart(2, "0")).join("");
}
function randomHex(n) {
  const a = new Uint8Array(n);
  crypto.getRandomValues(a);
  return hex(a);
}
async function sha256Hex(text) {
  return hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)));
}
async function pbkdf2Hex(text, saltHex, iterations) {
  const key = await crypto.subtle.importKey(
    "raw", new TextEncoder().encode(text), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g).map(h => parseInt(h, 16)));
  const bits = await crypto.subtle.deriveBits(
    { name: "PBKDF2", hash: "SHA-256", salt: salt, iterations: iterations },
    key, 256);
  return hex(bits);
}
function timingSafeEqual(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}
/* Codes are high-entropy; a fixed salt keeps lookup deterministic while
   PBKDF2 makes a leaked KV dump expensive to brute-force. */
async function codeHash(code) {
  return pbkdf2Hex(code, "73697274792d636f64652d7631", 60000);
}
function generateCode() {
  const a = new Uint8Array(6);
  let out = "";
  while (out.length < 6) {
    crypto.getRandomValues(a);
    for (const b of a) {
      if (b < 248 && out.length < 6) out += CODE_ALPHABET[b % CODE_ALPHABET.length];
    }
  }
  return "SRT-" + out;
}

async function rateLimited(store, bucket, ip) {
  const key = "sys:rl:" + bucket + ":" + (await sha256Hex(ip)).slice(0, 32);
  const raw = await store.get(key);
  if (!raw) return false;
  try {
    const rec = JSON.parse(raw);
    return rec.count >= RATE_LIMIT && rec.reset > Date.now();
  } catch (e) { return false; }
}
async function recordFailure(store, bucket, ip) {
  const key = "sys:rl:" + bucket + ":" + (await sha256Hex(ip)).slice(0, 32);
  const raw = await store.get(key);
  let rec = { count: 0, reset: Date.now() + RATE_WINDOW * 1000 };
  if (raw) {
    try {
      const old = JSON.parse(raw);
      if (old.reset > Date.now()) rec = old;
    } catch (e) {}
  }
  rec.count += 1;
  await store.put(key, JSON.stringify(rec));
}

async function makeSession(store) {
  const token = randomHex(32);
  const key = "sys:session:" + (await sha256Hex(token));
  await store.put(key, JSON.stringify({ exp: Date.now() + SESSION_TTL * 1000 }));
  return "sirty_admin=" + token + "; Path=/; Max-Age=" + SESSION_TTL +
    "; HttpOnly; Secure; SameSite=Strict";
}
async function isAdmin(request, store) {
  const cookie = request.headers.get("cookie") || "";
  const m = /(?:^|;\s*)sirty_admin=([0-9a-f]{64})/.exec(cookie);
  if (!m) return false;
  const key = "sys:session:" + (await sha256Hex(m[1]));
  const raw = await store.get(key);
  if (!raw) return false;
  try {
    if (JSON.parse(raw).exp > Date.now()) return true;
  } catch (e) {}
  await store.delete(key);
  return false;
}
async function readJson(request) {
  try { return await request.json(); } catch (e) { return {}; }
}

async function handleActivate(request, store) {
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (await rateLimited(store, "activate", ip))
    return json({ ok: false, error: "rate" }, 429);
  const body = await readJson(request);
  const code = String(body.code || "").trim().toUpperCase().replace(/\s+/g, "");
  if (!CODE_RE.test(code)) {
    await recordFailure(store, "activate", ip);
    return json({ ok: false, error: "invalid" }, 400);
  }
  const key = "sys:code:" + (await codeHash(code));
  const raw = await store.get(key);
  if (!raw) {
    await recordFailure(store, "activate", ip);
    return json({ ok: false, error: "invalid" }, 404);
  }
  const rec = JSON.parse(raw);
  if (rec.usedAt) return json({ ok: false, error: "used" }, 409);
  rec.usedAt = Date.now();
  await store.put(key, JSON.stringify(rec));
  return json({ ok: true, expiresAt: Date.now() + ACTIVATION_DAYS * 24 * 60 * 60 * 1000 });
}

async function handleAdmin(request, store, path) {
  const ip = request.headers.get("cf-connecting-ip") || "unknown";
  if (path === "/api/admin/state") {
    const admin = await store.get("sys:admin");
    return json({ setup: !!admin, authed: await isAdmin(request, store) });
  }
  if (path === "/api/admin/setup" && request.method === "POST") {
    if (await store.get("sys:admin"))
      return json({ ok: false, error: "already_setup" }, 409);
    const body = await readJson(request);
    const password = String(body.password || "");
    if (password.length < 8)
      return json({ ok: false, error: "weak" }, 400);
    const salt = randomHex(16);
    const hash = await pbkdf2Hex(password, salt, 100000);
    await store.put("sys:admin",
      JSON.stringify({ salt: salt, hash: hash, created: Date.now() }));
    return json({ ok: true }, 200, { "set-cookie": await makeSession(store) });
  }
  if (path === "/api/admin/login" && request.method === "POST") {
    if (await rateLimited(store, "admin", ip))
      return json({ ok: false, error: "rate" }, 429);
    const raw = await store.get("sys:admin");
    if (!raw) return json({ ok: false, error: "not_setup" }, 409);
    const admin = JSON.parse(raw);
    const body = await readJson(request);
    const hash = await pbkdf2Hex(String(body.password || ""), admin.salt, 100000);
    if (!timingSafeEqual(hash, admin.hash)) {
      await recordFailure(store, "admin", ip);
      return json({ ok: false, error: "invalid" }, 401);
    }
    return json({ ok: true }, 200, { "set-cookie": await makeSession(store) });
  }
  if (!(await isAdmin(request, store)))
    return json({ ok: false, error: "unauthorized" }, 401);

  if (path === "/api/admin/logout" && request.method === "POST") {
    const cookie = request.headers.get("cookie") || "";
    const m = /(?:^|;\s*)sirty_admin=([0-9a-f]{64})/.exec(cookie);
    if (m) await store.delete("sys:session:" + (await sha256Hex(m[1])));
    return json({ ok: true }, 200,
      { "set-cookie": "sirty_admin=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Strict" });
  }
  if (path === "/api/admin/codes" && request.method === "POST") {
    for (let attempt = 0; attempt < 5; attempt++) {
      const code = generateCode();
      const key = "sys:code:" + (await codeHash(code));
      if (await store.get(key)) continue;
      const rec = { created: Date.now(), usedAt: null, hint: code.slice(-2) };
      await store.put(key, JSON.stringify(rec));
      return json({ ok: true, code: code, created: rec.created });
    }
    return json({ ok: false, error: "collision" }, 500);
  }
  if (path === "/api/admin/codes" && request.method === "GET") {
    const entries = await store.list({ prefix: "sys:code:" });
    const codes = [];
    for (const [name, raw] of entries) {
      const rec = JSON.parse(raw);
      codes.push({
        id: name.slice("sys:code:".length),
        hint: rec.hint || "",
        created: rec.created,
        usedAt: rec.usedAt || null
      });
    }
    codes.sort((a, b) => b.created - a.created);
    return json({ ok: true, codes: codes.slice(0, 100) });
  }
  if (path === "/api/admin/codes/revoke" && request.method === "POST") {
    const body = await readJson(request);
    const id = String(body.id || "");
    if (!/^[0-9a-f]{64}$/.test(id))
      return json({ ok: false, error: "invalid" }, 400);
    const key = "sys:code:" + id;
    const raw = await store.get(key);
    if (!raw) return json({ ok: false, error: "not_found" }, 404);
    if (JSON.parse(raw).usedAt)
      return json({ ok: false, error: "used" }, 409);
    await store.delete(key);
    return json({ ok: true });
  }
  return json({ ok: false, error: "not_found" }, 404);
}

const ADMIN_HTML = `<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>أدمن سيرتي</title>
<style>
body{font-family:Tahoma,Arial,sans-serif;background:#f6f1e7;color:#222;margin:0;padding:24px 16px}
main{max-width:640px;margin:0 auto}
h1{font-size:24px;color:#14301f}
.panel{background:#fff;border:1px solid #ddd3bd;border-radius:8px;padding:18px;margin-bottom:16px}
label{display:block;font-weight:700;margin-bottom:6px}
input{width:100%;box-sizing:border-box;padding:11px;border:1px solid #c9c0a8;border-radius:6px;font-size:16px;font-family:inherit}
button{background:#1d5c38;color:#fff;border:0;border-radius:6px;padding:11px 20px;font-size:16px;font-weight:700;cursor:pointer;font-family:inherit;margin-top:12px}
button.ghost{background:#fff;color:#1d5c38;border:1.5px solid #1d5c38}
button.small{padding:6px 12px;font-size:14px;margin:0}
.msg{min-height:24px;margin-top:10px}
.err{color:#b3542e;font-weight:700}
.ok{color:#1d5c38;font-weight:700}
.new-code{font-size:30px;font-weight:800;letter-spacing:2px;direction:ltr;text-align:center;
  background:#f1ebdb;border:1px dashed #c9c0a8;border-radius:8px;padding:16px;margin:12px 0}
table{width:100%;border-collapse:collapse;font-size:14.5px}
th,td{border-bottom:1px solid #e5dcc4;padding:8px 6px;text-align:right;vertical-align:top}
.hint{color:#666;font-size:13px}
</style>
</head>
<body>
<main>
<h1>أدمن سيرتي — أكواد التفعيل</h1>

<div class="panel" id="setupPanel" style="display:none">
  <h2>أول مرة: عيّن كلمة مرور الأدمن</h2>
  <p>الكلمة دي هتفتح الصفحة دي بعد كده. اختار كلمة قوية 8 حروف على الأقل واحفظها عندك، لأن مفيش استرجاع لها من الموقع.</p>
  <label for="setupPass">كلمة المرور</label>
  <input id="setupPass" type="password" autocomplete="new-password">
  <label for="setupPass2" style="margin-top:12px">اكتبها تاني</label>
  <input id="setupPass2" type="password" autocomplete="new-password">
  <button id="setupBtn">عيّن كلمة المرور وادخل</button>
  <p class="msg" id="setupMsg"></p>
</div>

<div class="panel" id="loginPanel" style="display:none">
  <h2>دخول الأدمن</h2>
  <label for="loginPass">كلمة المرور</label>
  <input id="loginPass" type="password" autocomplete="current-password">
  <button id="loginBtn">ادخل</button>
  <p class="msg" id="loginMsg"></p>
</div>

<div id="adminPanel" style="display:none">
  <div class="panel">
    <h2>كود تفعيل جديد</h2>
    <p>ولّد كود بعد ما تستلم إثبات الدفع، وابعته للعميل واتساب. الكود بيشتغل مرة واحدة على جهاز العميل لمدة 7 أيام، وبيظهر هنا مرة واحدة بس فانسخه قبل ما تقفل.</p>
    <button id="genBtn">ولّد كود جديد</button>
    <div id="newCodeBox" style="display:none">
      <div class="new-code" id="newCode"></div>
      <button class="ghost" id="copyBtn">انسخ الكود</button>
      <span class="msg ok" id="copyMsg"></span>
    </div>
    <p class="msg" id="genMsg"></p>
  </div>
  <div class="panel">
    <h2>الأكواد الأخيرة</h2>
    <table>
      <thead><tr><th>الكود</th><th>اتعمل</th><th>الحالة</th><th></th></tr></thead>
      <tbody id="codesBody"></tbody>
    </table>
    <p class="hint">الأكواد متخزنة مهشّمة، فاللي ظاهر آخر حرفين بس عشان تعرف تميّزها. الإلغاء بيشتغل على كود لسه ما اتستخدمش.</p>
    <button class="ghost" id="refreshBtn">حدّث القائمة</button>
    <button class="ghost" id="logoutBtn">خروج</button>
  </div>
</div>
</main>
<script>
"use strict";
function $(id){ return document.getElementById(id); }
function api(path, body){
  var opts = {method: body ? "POST" : "GET", headers:{}};
  if(body){ opts.headers["content-type"] = "application/json"; opts.body = JSON.stringify(body); }
  return fetch(path, opts).then(function(res){
    return res.json().catch(function(){ return {}; }).then(function(data){
      return {status:res.status, data:data};
    });
  });
}
function fmtDate(ts){
  return new Date(ts).toLocaleString("ar-EG", {dateStyle:"medium", timeStyle:"short"});
}
function show(id){
  ["setupPanel","loginPanel","adminPanel"].forEach(function(x){
    $(x).style.display = (x === id) ? "block" : "none";
  });
}
function loadCodes(){
  api("/api/admin/codes").then(function(r){
    if(r.status !== 200){ show("loginPanel"); return; }
    var rows = r.data.codes.map(function(c){
      var status = c.usedAt ? ("اتستخدم " + fmtDate(c.usedAt)) : "لسه ما اتستخدمش";
      var action = c.usedAt ? "" :
        '<button class="ghost small" data-revoke="' + c.id + '">إلغاء</button>';
      return "<tr><td dir='ltr'>SRT-••••" + c.hint + "</td><td>" + fmtDate(c.created) +
        "</td><td>" + status + "</td><td>" + action + "</td></tr>";
    }).join("");
    $("codesBody").innerHTML = rows || "<tr><td colspan='4'>لسه مفيش أكواد.</td></tr>";
  });
}
function enterAdmin(){ show("adminPanel"); loadCodes(); }

api("/api/admin/state").then(function(r){
  if(r.data.authed) enterAdmin();
  else if(r.data.setup) show("loginPanel");
  else show("setupPanel");
}).catch(function(){
  document.body.insertAdjacentHTML("beforeend",
    "<p class='err' style='text-align:center'>السيرفر ما ردش. حدّث الصفحة وجرّب تاني.</p>");
});

$("setupBtn").addEventListener("click", function(){
  var p1 = $("setupPass").value, p2 = $("setupPass2").value;
  if(p1.length < 8){ $("setupMsg").textContent = "كلمة المرور لازم 8 حروف على الأقل."; $("setupMsg").className = "msg err"; return; }
  if(p1 !== p2){ $("setupMsg").textContent = "الكلمتين مش زي بعض."; $("setupMsg").className = "msg err"; return; }
  api("/api/admin/setup", {password:p1}).then(function(r){
    if(r.status === 200) enterAdmin();
    else { $("setupMsg").textContent = "ما اتعيّنتش. حدّث الصفحة وجرّب تاني."; $("setupMsg").className = "msg err"; }
  });
});
$("loginBtn").addEventListener("click", function(){
  api("/api/admin/login", {password:$("loginPass").value}).then(function(r){
    if(r.status === 200) enterAdmin();
    else if(r.data.error === "rate"){ $("loginMsg").textContent = "محاولات كتير غلط. استنى ربع ساعة."; $("loginMsg").className = "msg err"; }
    else { $("loginMsg").textContent = "كلمة المرور مش مظبوطة."; $("loginMsg").className = "msg err"; }
  });
});
$("loginPass").addEventListener("keydown", function(e){ if(e.key === "Enter") $("loginBtn").click(); });
$("genBtn").addEventListener("click", function(){
  $("genBtn").disabled = true;
  api("/api/admin/codes", {}).then(function(r){
    $("genBtn").disabled = false;
    if(r.status === 200){
      $("newCode").textContent = r.data.code;
      $("newCodeBox").style.display = "block";
      $("copyMsg").textContent = "";
      loadCodes();
    }else{
      $("genMsg").textContent = "الكود ما اتولّدش. حدّث الصفحة وجرّب تاني.";
      $("genMsg").className = "msg err";
    }
  }).catch(function(){ $("genBtn").disabled = false; });
});
$("copyBtn").addEventListener("click", function(){
  var code = $("newCode").textContent;
  function done(){ $("copyMsg").textContent = "اتنسخ"; }
  if(navigator.clipboard && navigator.clipboard.writeText)
    navigator.clipboard.writeText(code).then(done, function(){ $("copyMsg").textContent = "انسخه يدوي"; });
  else $("copyMsg").textContent = "انسخه يدوي";
});
$("refreshBtn").addEventListener("click", loadCodes);
$("logoutBtn").addEventListener("click", function(){
  api("/api/admin/logout", {}).then(function(){ show("loginPanel"); });
});
document.addEventListener("click", function(e){
  var id = e.target.getAttribute && e.target.getAttribute("data-revoke");
  if(!id) return;
  if(!confirm("تلغي الكود ده؟ العميل مش هيقدر يستخدمه بعد كده.")) return;
  api("/api/admin/codes/revoke", {id:id}).then(loadCodes);
});
</script>
</body>
</html>`;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const path = url.pathname;
    if (path.startsWith("/demo/")) {
      const img = await env.DEMO.get(path.slice(6), { type: "arrayBuffer" });
      if (!img) return new Response("not found", { status: 404 });
      return new Response(img, { headers: {
        "content-type": "image/webp",
        "cache-control": "public, max-age=86400"
      }});
    }
    if (path.startsWith("/api/")) {
      const stub = env.CODES.get(env.CODES.idFromName("main"));
      return stub.fetch(request);
    }
    if (path === "/admin") {
      return new Response(ADMIN_HTML, { headers: {
        "content-type": "text/html; charset=utf-8",
        "cache-control": "no-store",
        "x-content-type-options": "nosniff",
        "x-robots-tag": "noindex, nofollow"
      }});
    }
    return new Response(await getHtml(), { headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "public, max-age=300"
    }});
  }
};

/* Single instance: every activation/admin operation is serialized
   through here, so marking a code used is immediate and race-free. */
export class SirtyCodes {
  constructor(state, env) {
    this.store = state.storage;
  }
  async fetch(request) {
    const path = new URL(request.url).pathname;
    if (path === "/api/activate" && request.method === "POST")
      return handleActivate(request, this.store);
    if (path.startsWith("/api/admin/"))
      return handleAdmin(request, this.store, path);
    return json({ ok: false, error: "not_found" }, 404);
  }
}
