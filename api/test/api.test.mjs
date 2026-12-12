// Tests for the Print House API against an in-memory SQLite stand-in for D1.
// Run from the api folder: node --test test/api.test.mjs   (Node 22.5 or newer; nothing to install)
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import worker, { agreementOf, excerptFor } from "../src/index.js";
import { consensusOf } from "../src/consensus.js";

function fakeD1() {
  const db = new DatabaseSync(":memory:");
  for (const m of ["0001_init.sql", "0002_issues.sql", "0003_agreement.sql", "0004_corrections.sql", "0005_consensus.sql"]) {
    db.exec(readFileSync(new URL("../migrations/" + m, import.meta.url), "utf8"));
  }
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    first: async () => db.prepare(sql).get(...args) ?? null,
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    run: async () => ({ meta: db.prepare(sql).run(...args) }),
    _exec: () => db.prepare(sql).run(...args),
  });
  return {
    raw: db,
    prepare: (sql) => stmt(sql),
    batch: async (list) => {
      db.exec("BEGIN");
      try { list.forEach((s) => s._exec()); db.exec("COMMIT"); } catch (e) { db.exec("ROLLBACK"); throw e; }
    },
  };
}

function setup() {
  const env = { DB: fakeD1(), INVITE_CODE: "letmein", ADMIN_TOKEN: "admintoken" };
  env.DB.raw.prepare("INSERT INTO issues (id, source_pdf, pages, noisy_text) VALUES (?, ?, ?, ?)")
    .run("aaaaaaaaaaaaaaaa", "http://lib/1.pdf", 2, "Н е к р о л о г ... О б я в а");
  const ins = env.DB.raw.prepare("INSERT INTO items (id, issue_id, title, issued, rights, description, is_test, test_answer) VALUES (?, ?, ?, ?, ?, ?, ?, ?)");
  ins.run("/1/a", "aaaaaaaaaaaaaaaa", "Некролог", "1944-09-29", "CC0", "Памет за загиналите", 0, null);
  ins.run("/1/b", "aaaaaaaaaaaaaaaa", "Обява", "1925-03-01", "CC0", null, 1, '{"secret":true}');
  const call = async (method, path, { body, code } = {}) => {
    const headers = {};
    if (code) headers.Authorization = `Bearer ${code}`;
    const r = await worker.fetch(new Request("https://api.test" + path, {
      method, headers, body: body === undefined ? undefined : JSON.stringify(body),
    }), env);
    return { status: r.status, body: await r.json() };
  };
  return { env, call };
}

async function crew(call, handle) {
  const r = await call("POST", "/crews", { body: { handle, invite: "letmein" } });
  assert.equal(r.status, 201, JSON.stringify(r.body));
  return r.body.crew_code;
}

test("sign-up needs the invite and a free, valid handle", async () => {
  const { call } = setup();
  assert.equal((await call("POST", "/crews", { body: { handle: "g", invite: "letmein" } })).status, 400);
  assert.equal((await call("POST", "/crews", { body: { handle: "gee", invite: "nope" } })).status, 403);
  await crew(call, "gee");
  assert.equal((await call("POST", "/crews", { body: { handle: "gee", invite: "letmein" } })).status, 409);
});

test("crew code is not stored in the database", async () => {
  const { env, call } = setup();
  const code = await crew(call, "gee");
  const row = env.DB.raw.prepare("SELECT * FROM crews").get();
  assert.ok(!JSON.stringify(row).includes(code));
});

test("work needs a valid crew code and never leaks test answers", async () => {
  const { call } = setup();
  assert.equal((await call("GET", "/work")).status, 401);
  assert.equal((await call("GET", "/work", { code: "ph_wrong" })).status, 401);
  const code = await crew(call, "gee");
  const w = await call("GET", "/work", { code });
  assert.equal(w.status, 200);
  assert.ok(w.body.assignment_id);
  assert.ok(!JSON.stringify(w.body).includes("secret"));
  assert.ok(!("is_test" in w.body.item));
  assert.match(w.body.item.excerpt, /Н е к р о л о г/);
  assert.match(w.body.item.full_issue, /GET \/issue\?assignment_id=/);
  const full = await call("GET", "/issue?assignment_id=" + w.body.assignment_id, { code });
  assert.match(full.body.issue_text, /О б я в а/);
  const other = await crew(call, "other");
  assert.equal((await call("GET", "/issue?assignment_id=" + w.body.assignment_id, { code: other })).status, 404);
  assert.equal(w.body.item.issue_pages, 2);
  // Asking again returns the same unfinished assignment.
  assert.equal((await call("GET", "/work", { code })).body.assignment_id, w.body.assignment_id);
});

test("three crews agree -> agreed; a fourth crew gets other work", async () => {
  const { call } = setup();
  const codes = [await crew(call, "a1"), await crew(call, "a2"), await crew(call, "a3")];
  let item;
  for (const [i, code] of codes.entries()) {
    const w = await call("GET", "/work", { code });
    item ??= w.body.item.id;
    assert.equal(w.body.item.id, item, "the same item goes to all three crews first");
    const s = await call("POST", "/submit", { code, body: {
      assignment_id: w.body.assignment_id, original_text: "Некролог  текст", category: "mourning",
      people: ["Иван"], confidence: 0.9, agent: "test" } });
    assert.equal(s.status, 201, JSON.stringify(s.body));
    assert.equal(s.body.item_status, i < 2 ? "open" : "agreed");
  }
  const fourth = await crew(call, "a4");
  const w4 = await call("GET", "/work", { code: fourth });
  assert.notEqual(w4.body.item.id, item);
  const st = (await call("GET", "/stats")).body;
  assert.equal(st.agreed, 1);
  assert.equal(st.submissions, 3);
  assert.equal(st.agreement_rate, 1);
});

test("different texts -> disputed", async () => {
  const { call } = setup();
  let status;
  for (const [i, h] of ["b1", "b2", "b3"].entries()) {
    const code = await crew(call, h);
    const w = await call("GET", "/work", { code });
    status = (await call("POST", "/submit", { code, body: {
      assignment_id: w.body.assignment_id, original_text: i === 2 ? "другo" : "текст" } })).body.item_status;
  }
  assert.equal(status, "disputed");
});

test("a correction re-scores a settled item", async () => {
  const { call } = setup();
  const subs = [];
  for (const [i, h] of ["d1", "d2", "d3"].entries()) {
    const code = await crew(call, h);
    const w = await call("GET", "/work", { code });
    subs.push({ code, id: w.body.assignment_id });
    const r = await call("POST", "/submit", { code, body: { assignment_id: w.body.assignment_id, original_text: i === 2 ? "съвсем друго нещо" : "Некролог за героите" } });
    if (i === 2) assert.equal(r.body.item_status, "disputed");
  }
  const r = await call("POST", "/submit", { code: subs[2].code, body: { assignment_id: subs[2].id, original_text: "Некролог за героите", replace: true } });
  assert.equal(r.body.item_status, "agreed");
});

test("agreement ignores ѣ/е and ѫ/ъ choices; empty /work keeps the same key", async () => {
  assert.equal(agreementOf(["ВЕСТНИЦИТЕ СА БИЛИ СРЕДЪ", "ВЕСТНИЦИТѢ СА БИЛИ СРѢДЪ"]), 1);
  assert.equal(agreementOf(["тѣ сѫ", "те съ"]), 1);
  const { call } = setup();
  const code = await crew(call, "e1");
  let w;
  for (let n = 0; n < 5; n++) {
    w = await call("GET", "/work", { code });
    if (w.body.assignment_id === null) break;
    await call("POST", "/submit", { code, body: { assignment_id: w.body.assignment_id, original_text: "x" } });
  }
  assert.equal(w.body.assignment_id, null);
});

test("submit checks ownership, duplicates, expiry and fields", async () => {
  const { env, call } = setup();
  const a = await crew(call, "c1");
  const b = await crew(call, "c2");
  const w = await call("GET", "/work", { code: a });
  const id = w.body.assignment_id;
  assert.equal((await call("POST", "/submit", { code: b, body: { assignment_id: id, original_text: "x" } })).status, 404);
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id } })).status, 400);
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "x", category: "aliens" } })).status, 400);
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "x", confidence: 7 } })).status, 400);
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "x" } })).status, 201);
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "x" } })).status, 409);
  // One correction, then no more.
  const fix = await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "y", replace: true } });
  assert.equal(fix.status, 201, JSON.stringify(fix.body));
  assert.equal(fix.body.replaced, true);
  assert.equal(env.DB.raw.prepare("SELECT original_text FROM submissions WHERE assignment_id = ?").get(id).original_text, "y");
  assert.equal((await call("POST", "/submit", { code: a, body: { assignment_id: id, original_text: "z", replace: true } })).status, 409);
  const w2 = await call("GET", "/work", { code: b });
  assert.equal((await call("POST", "/submit", { code: b, body: { assignment_id: w2.body.assignment_id, original_text: "x", replace: true } })).status, 400);
  env.DB.raw.prepare("UPDATE assignments SET expires_at = datetime('now', '-1 minute') WHERE id = ?").run(w2.body.assignment_id);
  assert.equal((await call("POST", "/submit", { code: b, body: { assignment_id: w2.body.assignment_id, original_text: "x" } })).status, 410);
});

test("expired assignments free the slot; sign-up closed without invite secret", async () => {
  const { env, call } = setup();
  const codes = [];
  for (const h of ["d1", "d2", "d3"]) {
    const code = await crew(call, h);
    codes.push(code);
    await call("GET", "/work", { code });
  }
  // All three slots of the first item are taken; a fourth crew gets the other item.
  const d4 = await crew(call, "d4");
  const first = env.DB.raw.prepare("SELECT item_id FROM assignments ORDER BY id LIMIT 1").get().item_id;
  assert.notEqual((await call("GET", "/work", { code: d4 })).body.item.id, first);
  env.DB.raw.prepare("UPDATE assignments SET expires_at = datetime('now', '-1 minute') WHERE id = 1").run();
  const d5 = await crew(call, "d5");
  assert.equal((await call("GET", "/work", { code: d5 })).body.item.id, first);
  delete env.INVITE_CODE;
  assert.equal((await call("POST", "/crews", { body: { handle: "late", invite: "" } })).status, 503);
});

test("bad routes and bad JSON", async () => {
  const { call } = setup();
  assert.equal((await call("GET", "/nope")).status, 404);
  const r = await worker.fetch(new Request("https://api.test/crews", { method: "POST", body: "{oops" }), { DB: null, INVITE_CODE: "x" });
  assert.equal(r.status, 400);
});

test("admin import: token required, legal rules enforced, upsert works", async () => {
  const { env, call } = setup();
  const CC0 = "http://creativecommons.org/publicdomain/zero/1.0/";
  const body = {
    issues: [{ id: "bbbbbbbbbbbbbbbb", source_pdf: "http://lib/2.pdf", pages: 4, noisy_text: "текст" }],
    items: [
      { id: "/2/ok", issue_id: "bbbbbbbbbbbbbbbb", title: "Наред", issued: "1930-01-01", rights: CC0, description: "д" },
      { id: "/2/late", title: "Късно", issued: "1960-01-01", rights: CC0 },
      { id: "/2/nc", title: "НК", issued: "1930-01-01", rights: "http://creativecommons.org/licenses/by-nc-sa/4.0/" },
      { id: "/2/signed", title: "Подписано", issued: "1930-01-01", rights: CC0, signed: true },
    ],
  };
  assert.equal((await call("POST", "/admin/items", { body })).status, 401);
  assert.equal((await call("POST", "/admin/items", { body, code: "wrong" })).status, 401);
  const r = await call("POST", "/admin/items", { body, code: "admintoken" });
  assert.equal(r.status, 200, JSON.stringify(r.body));
  assert.equal(r.body.items, 1);
  assert.deepEqual(r.body.rejected.map((x) => x.why).sort(),
    ["not dated before 1956", "rights not CC0 or PDM", "signed by a named author"]);
  // Re-import is safe and updates in place.
  body.items[0].title = "Наред 2";
  await call("POST", "/admin/items", { body, code: "admintoken" });
  const row = env.DB.raw.prepare("SELECT title, status FROM items WHERE id = '/2/ok'").get();
  assert.equal(row.title, "Наред 2");
  assert.equal(row.status, "open");
  assert.equal(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM items").get().n, 3);
  delete env.ADMIN_TOKEN;
  assert.equal((await call("POST", "/admin/items", { body, code: "admintoken" })).status, 401);
});

test("agreement: near-identical versions agree, different ones do not", () => {
  const a = "МИРЪТЪ НА БАЛКАНИТѢ\nВлизането на руската флота, безъ обаче да прекрати войната.";
  assert.equal(agreementOf([a, a, a]), 1);
  // Spacing, case, punctuation and doubt markers don't count.
  const b = "мирътъ на балканитѢ  Влизането на руската [?] флота безъ, обаче, да прекрати войната";
  assert.equal(agreementOf([a, b, a]), 1);
  const c = "МИРЪТЪ НА БАЛКАНИТѢ\nВлизането на германската флота, безъ обаче да спре войната.";
  const s = agreementOf([a, a, c]);
  assert.ok(s > 0.5 && s < 0.95, String(s));
  assert.ok(agreementOf([a, "Съвсем друг текст за времето", a]) < 0.2);
});

test("admin: list versions and reset items for a new round", async () => {
  const { env, call } = setup();
  for (const h of ["r1", "r2", "r3"]) {
    const code = await crew(call, h);
    const w = await call("GET", "/work", { code });
    const s = await call("POST", "/submit", { code, body: { assignment_id: w.body.assignment_id, original_text: "Некролог текст" } });
    assert.ok(s.body.message && s.body.next);
  }
  assert.equal((await call("GET", "/admin/submissions")).status, 401);
  const list = await call("GET", "/admin/submissions", { code: "admintoken" });
  const done = list.body.items.find((i) => i.versions.length === 3);
  assert.equal(done.status, "agreed");
  assert.equal(done.agreement, 1);
  assert.deepEqual(done.versions.map((v) => v.crew).sort(), ["r1", "r2", "r3"]);
  assert.equal((await call("GET", "/stats")).body.average_agreement, 1);
  const r = await call("POST", "/admin/reset", { code: "admintoken", body: { item_ids: [done.id] } });
  assert.equal(r.body.reset, 1);
  const row = env.DB.raw.prepare("SELECT status, agreement FROM items WHERE id = ?").get(done.id);
  assert.equal(row.status, "open");
  assert.equal(row.agreement, null);
  assert.equal(env.DB.raw.prepare("SELECT COUNT(*) AS n FROM submissions").get().n, 0);
});

test("excerpt: finds a modern-spelling title in old-spelling, letter-spaced text", () => {
  const filler = (n) => Array.from({ length: n }, (_, i) => `Обява ${i}: продава се къща въ града, съ дворъ и градина.`).join("\n");
  const text = "=== page 1 ===\n" + filler(900) + "\n=== page 2 ===\n" + filler(40) +
    "\nМ и р ъ т ъ   н а   Б а л к а н и т ѣ\nВлизането на руската флота въ Браила...\n" + filler(900);
  const e = excerptFor(text, "Мирът на Балканите", "Отношенията между България и Турция");
  assert.ok(e.excerpt.length < text.length / 2);
  assert.match(e.excerpt, /Б а л к а н и т ѣ/);
  assert.match(e.excerpt_note, /page 2/);
  assert.equal(excerptFor("кратък текст", "Заглавие", "").excerpt, "кратък текст");
});

test("consensus: 2 of 3 decide, three-way splits are conflicts, old letters and hyphens fold", () => {
  const c = consensusOf([
    "КОИТО СА БИЛЕ ОБЩЕСТВОТО ГОЛѢМИ[?] ПРОТЕСТИ по-голѣма",
    "КОИТО СИ[?] БИЛЕ ОБЩЕСТВОТО ГОЛЕМИ ПРОТЕСТИ по голѣма",
    "КОИТО СѪ БИЛЕ ОБЩЕСТВОТО ТОЛѢМИ ПРОТЕСТИ по-голема",
  ]);
  assert.equal(c.conflicts.length, 1);
  assert.deepEqual(c.conflicts[0].sort(), ["СА", "СИ[?]", "СѪ"].sort());
  assert.match(c.text, /ГОЛ[ѢЕ]МИ/);
  assert.match(c.text, /по-гол/);
  assert.equal(c.outvoted.length, 1);
  assert.equal(consensusOf(["а б в", "а б в", "а б в"]).conflicts.length, 0);
});

test("admin consensus sets the final status; /result shows a crew its differences", async () => {
  const { env, call } = setup();
  const texts = ["Некролог за героите на града", "Некролог за героите на града", "Некролог за героите на село"];
  const subs = [];
  for (const [i, h] of ["f1", "f2", "f3"].entries()) {
    const code = await crew(call, h);
    const w = await call("GET", "/work", { code });
    subs.push({ code, id: w.body.assignment_id, item: w.body.item.id });
    await call("POST", "/submit", { code, body: { assignment_id: w.body.assignment_id, original_text: texts[i] } });
  }
  const before = await call("GET", `/result?assignment_id=${subs[2].id}`, { code: subs[2].code });
  assert.match(before.body.message, /not been merged/);
  const admin = async (body) => {
    const r = await worker.fetch(new Request("https://api.test/admin/consensus", {
      method: "POST", headers: { Authorization: "Bearer admintoken" }, body: JSON.stringify(body) }), env);
    return { status: r.status, body: await r.json() };
  };
  assert.equal((await worker.fetch(new Request("https://api.test/admin/consensus", { method: "POST", body: "{}" }), env)).status, 401);
  const m = await admin({ item_id: subs[0].item });
  assert.equal(m.status, 200, JSON.stringify(m.body));
  assert.equal(m.body.conflicts, 0);
  assert.equal(m.body.status, "disputed", "score below the floor keeps it disputed even with a majority everywhere");
  const r = await call("GET", `/result?assignment_id=${subs[2].id}`, { code: subs[2].code });
  assert.deepEqual(r.body.differences, [{ kind: "outvoted", yours: "село", majority: "града" }]);
  const ok = await call("GET", `/result?assignment_id=${subs[0].id}`, { code: subs[0].code });
  assert.equal(ok.body.differences.length, 0);
  assert.equal((await call("GET", `/result?assignment_id=${subs[0].id}`, { code: subs[2].code })).status, 404);
  // A correction re-scores the item and drops the old merge.
  await call("POST", "/submit", { code: subs[2].code, body: { assignment_id: subs[2].id, original_text: texts[0], replace: true } });
  assert.equal(env.DB.raw.prepare("SELECT consensus FROM items WHERE id = ?").get(subs[0].item).consensus, null);
  const m2 = await admin({ item_id: subs[0].item });
  assert.equal(m2.body.status, "agreed");
});

test("editor resolves the spots: chosen texts replace them and the item is accepted", async () => {
  const { env, call } = setup();
  const texts = ["Некролог за героите на града Варна", "Некролог за героите на село Варна", "Некролог за героите въ полето Варна"];
  let itemId;
  for (const [i, h] of ["g1", "g2", "g3"].entries()) {
    const code = await crew(call, h);
    const w = await call("GET", "/work", { code });
    itemId = w.body.item.id;
    await call("POST", "/submit", { code, body: { assignment_id: w.body.assignment_id, original_text: texts[i] } });
  }
  const admin = async (path, body) => {
    const r = await worker.fetch(new Request("https://api.test" + path, {
      method: "POST", headers: { Authorization: "Bearer admintoken" }, body: JSON.stringify(body) }), env);
    return { status: r.status, body: await r.json() };
  };
  assert.equal((await admin("/admin/resolve", { item_id: itemId, choices: ["x"] })).status, 409, "not merged yet");
  const m = await admin("/admin/consensus", { item_id: itemId });
  assert.equal(m.body.conflicts, 1);
  assert.match(env.DB.raw.prepare("SELECT consensus_text FROM items WHERE id = ?").get(itemId).consensus_text, /⟦.+⟧/);
  assert.equal((await admin("/admin/resolve", { item_id: itemId, choices: [] })).status, 400);
  assert.equal((await admin("/admin/resolve", { item_id: itemId, choices: ["a ⟧ b"] })).status, 400);
  const r = await admin("/admin/resolve", { item_id: itemId, choices: ["на града"] });
  assert.equal(r.status, 200, JSON.stringify(r.body));
  assert.equal(r.body.text, "Некролог за героите на града Варна");
  const row = env.DB.raw.prepare("SELECT status, consensus FROM items WHERE id = ?").get(itemId);
  assert.equal(row.status, "agreed");
  assert.deepEqual(JSON.parse(row.consensus).resolved.choices, ["на града"]);
  assert.equal((await admin("/admin/resolve", { item_id: itemId, choices: ["x"] })).status, 409, "nothing left to resolve");
});
