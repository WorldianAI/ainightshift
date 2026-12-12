// Word-by-word consensus of the crews' versions of one item (port of tools/consensus.py).
//
// Words are compared by a key that ignores case, punctuation, the doubt markers
// and the old letters (ѣ=е, ѫ=ъ, ѭ=ю, і=и). The version closest to the others
// is the pivot; each other version is aligned to it with a Myers diff (cost grows
// with the number of differences, not the length, so it stays cheap for close
// versions). Every stretch where any version differs is one region. If two of
// three read a region the same, that reading wins; if all differ, it is a
// conflict for the human editor. Paragraph breaks count as words ("¶").

const MAX_EDITS = 800; // versions further apart than this are not merged at all

export function wordKey(tok) {
  return keysOf([tok])[0];
}

// Keys for many words at once: one pass of the replacements over the joined
// words (much cheaper than word by word on the Worker's CPU budget).
function keysOf(words) {
  const SEP = "\u0001";
  const folded = words.join(SEP).normalize("NFC").toLowerCase()
    .replace(/\[(\?|\.\.\.|cut off)\]/g, "")
    .replace(/ѣ/g, "е").replace(/ѫ/g, "ъ").replace(/ѭ/g, "ю").replace(/[іїѵ]/g, "и")
    .replace(/[^\p{L}\p{N}_\u0001]/gu, "")
    .split(SEP);
  return words.map((w, i) => (w === "\n" ? "¶" : folded[i]));
}

// The words of a text (paragraph breaks as "\n") and their keys. Pure
// punctuation is dropped; doubt markers standing alone are kept.
function tokens(text) {
  const words = [];
  for (const line of String(text ?? "").split("\n")) {
    // "по-голяма" and "по голяма" must compare equal: split at inner hyphens.
    for (const w of line.replace(/(\p{L})-(?=\p{L})/gu, "$1- ").split(/\s+/)) if (w) words.push(w);
    words.push("\n");
  }
  words.pop();
  const keys = keysOf(words);
  const toks = [], ks = [];
  words.forEach((w, i) => { if (keys[i] || w === "[...]" || w === "[?]") { toks.push(w); ks.push(keys[i]); } });
  return { toks, ks };
}

// A reading as one line: paragraph breaks as ¶, split hyphens joined again.
function show(words) {
  return words.join(" ").replace(/ ?\n ?/g, " ¶ ").replace(/(\p{L})- (?=\p{L})/gu, "$1-").trim();
}

// Matched index pairs of a and b (a longest common subsequence), or null if
// the two need more than MAX_EDITS insertions and deletions.
function matches(a, b) {
  const n = a.length, m = b.length, max = Math.min(n + m, MAX_EDITS), off = max + 1;
  const v = new Int32Array(2 * max + 3);
  const trace = [];
  for (let d = 0; d <= max; d++) {
    trace.push(v.slice());
    for (let k = -d; k <= d; k += 2) {
      let x = (k === -d || (k !== d && v[off + k - 1] < v[off + k + 1])) ? v[off + k + 1] : v[off + k - 1] + 1;
      let y = x - k;
      while (x < n && y < m && a[x] === b[y]) { x++; y++; }
      v[off + k] = x;
      if (x >= n && y >= m) {
        const pairs = [];
        let cx = n, cy = m;
        for (let e = d; e > 0; e--) {
          const pv = trace[e], ck = cx - cy;
          const pk = (ck === -e || (ck !== e && pv[off + ck - 1] < pv[off + ck + 1])) ? ck + 1 : ck - 1;
          const px = pv[off + pk], py = px - pk;
          while (cx > px && cy > py) pairs.push([--cx, --cy]);
          cx = px; cy = py;
        }
        while (cx > 0 && cy > 0) pairs.push([--cx, --cy]);
        return pairs.reverse();
      }
    }
  }
  return null;
}

// difflib-style opcodes [tag, i1, i2, j1, j2] from the matched pairs.
function opcodes(a, b, pairs) {
  const ops = [];
  let i = 0, j = 0;
  for (const [pi, pj] of pairs) {
    if (pi > i || pj > j) ops.push(["change", i, pi, j, pj]);
    const last = ops[ops.length - 1];
    if (last && last[0] === "equal" && last[2] === pi && last[4] === pj) { last[2]++; last[4]++; }
    else ops.push(["equal", pi, pi + 1, pj, pj + 1]);
    i = pi + 1; j = pj + 1;
  }
  if (i < a.length || j < b.length) ops.push(["change", i, a.length, j, b.length]);
  return ops;
}

// Returns {text, regions, majority, conflicts: [[reading per version]],
// outvoted: [{version, yours, majority}]}, or null
// when the versions are too far apart to merge.
export function consensusOf(texts) {
  const tk = texts.map(tokens), toks = tk.map((t) => t.toks), n = toks.length;
  // Words as small integers, so the diff compares numbers, not strings.
  const ids = new Map();
  const keys = tk.map((t) => Int32Array.from(t.ks, (k) => ids.get(k) ?? (ids.set(k, ids.size), ids.size - 1)));
  // Each pair is diffed once; the pivot is the version that shares most with the others.
  const pairs = {};
  for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) {
    const p = matches(keys[i], keys[j]);
    if (!p) return null;
    pairs[i + "," + j] = p;
    pairs[j + "," + i] = p.map(([x, y]) => [y, x]);
  }
  const score = keys.map((k, i) => keys.reduce((s, o, j) =>
    s + (i === j ? 0 : (2 * pairs[i + "," + j].length) / ((k.length + o.length) || 1)), 0));
  const pivot = score.indexOf(Math.max(...score));
  const P = toks[pivot], others = [...Array(n).keys()].filter((i) => i !== pivot);
  const spans = [], cand = {};
  for (const o of others) {
    const ops = opcodes(keys[pivot], keys[o], pairs[pivot + "," + o]);
    const c = new Map();
    const add = (i, j) => { if (!c.has(i)) c.set(i, []); c.get(i).push(j); };
    for (const [tag, i1, i2, j1, j2] of ops) {
      if (tag === "equal") for (let k = 0; k <= i2 - i1; k++) add(i1 + k, j1 + k);
      else { spans.push([i1, i2]); add(i1, j1); add(i2, j2); }
    }
    cand[o] = c;
  }
  spans.sort((x, y) => x[0] - y[0] || x[1] - y[1]);
  const regions = [];
  for (const [a, b] of spans) {
    const last = regions[regions.length - 1];
    if (last && a <= last[1]) last[1] = Math.max(last[1], b); else regions.push([a, b]);
  }

  const out = [], conflicts = [], outvoted = [];
  let majority = 0, pos = 0;
  for (const [a, b] of regions) {
    out.push(...P.slice(pos, a));
    const readings = { [pivot]: P.slice(a, b) };
    const from = { [pivot]: a }, to = { [pivot]: b };
    for (const o of others) {
      from[o] = Math.min(...cand[o].get(a)); to[o] = Math.max(...cand[o].get(b));
      readings[o] = toks[o].slice(from[o], to[o]);
    }
    const groups = new Map();
    for (const i of [pivot, ...others]) {
      const k = keys[i].slice(from[i], to[i]).join(" ");
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(i);
    }
    const best = [...groups.values()].sort((x, y) => y.length - x.length)[0];
    if (best.length >= 2) {
      majority++;
      const exact = best.map((i) => readings[i].join(" "));
      const pick = best.reduce((p, i) => (exact.filter((e) => e === readings[i].join(" ")).length >
        exact.filter((e) => e === readings[p].join(" ")).length ? i : p), best[0]);
      out.push(...readings[pick]);
      for (const i of [pivot, ...others]) if (!best.includes(i)) {
        outvoted.push({ version: i, yours: show(readings[i]), majority: show(readings[pick]) });
      }
    } else {
      conflicts.push(texts.map((_, i) => show(readings[i])));
      out.push("⟦" + show(P.slice(a, b)) + "⟧"); // a spot for the editor; ⟦ ⟧ never occur in the print
    }
    pos = b;
  }
  out.push(...P.slice(pos));
  const text = out.join(" ").replace(/ ?\n ?/g, "\n").replace(/(\p{L})- (?=\p{L})/gu, "$1-");
  return { text, regions: regions.length, majority, conflicts, outvoted };
}
