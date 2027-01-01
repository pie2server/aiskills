/* Catalog search: BM25 ranking, typo correction, and TF-IDF "more like this" and "learn next". Shared by the app and the static site. */
const AiSearch = (() => {
  const TITLE = 3, AUTHOR = 1.5, EXTRA = 1, LINK = 0.5; // how much a word counts by where it appears
  const K1 = 1.2, B = 0.5;
  const STOP = new Set('a an and are for how i in is my of on or the to what with'.split(' '));

  const words = (text) => String(text || '').normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().match(/[\p{L}\p{N}]+[+#]*/gu) || [];
  // Treat "chatbots" and "chatbot" as the same word.
  const stem = (w) => (w.length > 3 && w.endsWith('s') && !/(ss|us|is)$/.test(w) ? w.slice(0, -1) : w);

  /** Number of typing mistakes between two words (swapped neighbours count once), or max + 1 when over max. */
  function typos(a, b, max) {
    if (Math.abs(a.length - b.length) > max) return max + 1;
    let before = [], prev = Array.from({ length: b.length + 1 }, (_, j) => j);
    for (let i = 1; i <= a.length; i++) {
      const row = [i];
      let best = i;
      for (let j = 1; j <= b.length; j++) {
        row[j] = Math.min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) row[j] = Math.min(row[j], before[j - 2] + 1);
        best = Math.min(best, row[j]);
      }
      if (best > max) return max + 1;
      before = prev;
      prev = row;
    }
    return prev[b.length];
  }

  /** docs: [{ title, author, url, skill }] */
  function create(docs) {
    const index = new Map(); // word -> { ids, weights, label }
    const size = new Float32Array(docs.length);
    docs.forEach((doc, id) => {
      const found = new Map();
      const add = (text, weight) => {
        for (const w of words(text)) {
          const s = stem(w);
          const hit = found.get(s);
          if (hit) hit.weight += weight;
          else found.set(s, { weight, label: w });
          size[id] += weight;
        }
      };
      add(doc.title, TITLE);
      add(doc.author, AUTHOR);
      add(doc.skill, EXTRA);
      add(String(doc.url || '').replace(/^https?:\/\/(www\.)?/, ''), LINK);
      for (const [w, { weight, label }] of found) {
        let entry = index.get(w);
        if (!entry) index.set(w, entry = { ids: [], weights: [], label });
        entry.ids.push(id);
        entry.weights.push(weight);
      }
    });
    const average = size.reduce((a, b) => a + b, 0) / (docs.length || 1) || 1;
    const rarity = (entry) => Math.log(1 + (docs.length - entry.ids.length + 0.5) / (entry.ids.length + 0.5));

    /** The index words one typed word stands for: itself, else words it starts, else the closest spelling. */
    function expand(word) {
      if (index.has(word)) return { terms: [word] };
      if (word.length >= 2) {
        const longer = [...index.keys()].filter(w => w.startsWith(word));
        if (longer.length) return { terms: longer };
      }
      if (word.length < 4) return { terms: [] };
      let max = word.length < 8 ? 1 : 2, close = [];
      for (const w of index.keys()) {
        const d = typos(word, w, max);
        if (d > max) continue;
        if (d < max) { max = d; close = []; }
        close.push(w);
      }
      close.sort((a, b) => index.get(b).ids.length - index.get(a).ids.length);
      return { terms: close.slice(0, 1), fixed: Boolean(close.length) };
    }

    /** Best matches first. `corrected` is the spelling used instead; `partial` means no link had every word. */
    function find(query) {
      if (!String(query || '').trim()) return { ids: docs.map((_, i) => i), corrected: '', partial: false };
      const typed = [...new Set(words(query))];
      const useful = typed.filter(w => !STOP.has(w));
      const wanted = useful.length ? useful : typed;
      const score = new Float64Array(docs.length);
      const matched = new Uint8Array(docs.length);
      let corrected = false;
      const spelling = wanted.map(word => {
        const { terms, fixed } = expand(stem(word));
        const best = new Map();
        for (const t of terms) {
          const entry = index.get(t), idf = rarity(entry);
          entry.ids.forEach((id, i) => {
            const tf = entry.weights[i];
            const s = idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * size[id] / average));
            if (s > (best.get(id) || 0)) best.set(id, s);
          });
        }
        for (const [id, s] of best) { score[id] += s; matched[id]++; }
        if (fixed) corrected = true;
        return fixed ? index.get(terms[0]).label : word;
      });
      const most = matched.reduce((a, b) => Math.max(a, b), 0);
      const ids = [];
      if (most) matched.forEach((n, id) => { if (n === most) ids.push(id); });
      ids.sort((a, b) => score[b] - score[a] || a - b);
      return { ids, corrected: corrected ? spelling.join(' ') : '', partial: most > 0 && most < wanted.length };
    }

    let titleLength = null;
    const titleWords = (id) => new Set(words(docs[id].title).filter(w => !STOP.has(w)).map(stem));
    const titleKey = (id) => words(docs[id].title).join(' ');

    /** TF-IDF: scores every link by the uncommon title words it shares with `wanted` (word -> weight). */
    function closest(wanted) {
      if (!titleLength) {
        titleLength = new Float64Array(docs.length);
        for (const entry of index.values()) {
          const idf = rarity(entry);
          entry.ids.forEach((d, i) => { if (entry.weights[i] >= TITLE) titleLength[d] += idf * idf; });
        }
      }
      const score = new Map();
      let length = 0;
      for (const [w, weight] of wanted) {
        const entry = index.get(w), idf = rarity(entry);
        length += (weight * idf) ** 2;
        entry.ids.forEach((d, i) => { if (entry.weights[i] >= TITLE) score.set(d, (score.get(d) || 0) + weight * idf * idf); });
      }
      for (const [d, s] of score) score.set(d, s / Math.sqrt(titleLength[d] * length));
      return score;
    }

    const ranked = (score) => [...score].sort((a, b) => b[1] - a[1] || a[0] - b[0]);

    /** Links whose titles share the most uncommon words with this one. */
    function similar(id, count = 5) {
      const seen = new Set([titleKey(id)]);
      const out = [];
      for (const [d, s] of ranked(closest(new Map([...titleWords(id)].map(w => [w, 1]))))) {
        if (s < 0.15 || out.length === count) break;
        if (d === id || seen.has(titleKey(d))) continue;
        seen.add(titleKey(d));
        out.push(d);
      }
      return out;
    }

    /** What to learn next: close to recently finished links, at the same level or one step up. `done` is oldest first. */
    function recommend(done, skip = [], count = 20) {
      const recent = done.slice(-30).reverse();
      const wanted = new Map();
      recent.forEach((id, age) => {
        for (const w of titleWords(id)) wanted.set(w, (wanted.get(w) || 0) + 0.9 ** age);
      });
      const levelOf = (id) => docs[id].level || docs[id].guess || 0;
      const levels = recent.map(levelOf).filter(Boolean).slice(0, 10);
      const now = levels.length ? levels.reduce((a, b) => a + b, 0) / levels.length : 1;
      const score = closest(wanted);
      for (const [d, s] of score) {
        const step = levelOf(d) - now;
        score.set(d, s * (!levelOf(d) ? 0.7 : step < -0.5 ? 0.4 : step > 1.2 ? 0.3 : 1));
      }
      const hidden = new Set([...done, ...skip]);
      const seen = new Set(done.map(titleKey));
      const perSkill = new Map();
      const out = [];
      for (const [d] of ranked(score)) {
        if (out.length === count) break;
        const used = perSkill.get(docs[d].skill) || 0;
        if (hidden.has(d) || seen.has(titleKey(d)) || used >= 5) continue; // at most 5 per skill, for variety
        perSkill.set(docs[d].skill, used + 1);
        seen.add(titleKey(d));
        out.push(d);
      }
      return out;
    }

    return { find, similar, recommend };
  }

  return { create };
})();

if (typeof module !== 'undefined') module.exports = AiSearch;
