// Checks for assets/search.js. Run: node scripts/test_search.js
const assert = require('node:assert');
const AiSearch = require('../assets/search.js');

const docs = [
  { title: 'National average mortgage rate coverage', url: 'https://a.example/1' },
  { title: 'Build a RAG chatbot with LangChain', author: 'Ana', url: 'https://github.com/ana/bot' },
  { title: 'Chatbots: how to build one', url: 'https://a.example/3' },
  { title: 'Fine-tuning Llama models', url: 'https://a.example/4' },
  { title: 'RAG chatbot tutorial', url: 'https://a.example/5' },
  { title: 'RAG chatbot tutorial', url: 'https://mirror.example/5' },
  { title: 'C++ for robots', url: 'https://a.example/7' },
];
const engine = AiSearch.create(docs);
const ids = (q) => engine.find(q).ids;

assert.deepEqual(ids('').length, docs.length);
assert.deepEqual(new Set(ids('build chatbot')), new Set([1, 2]), 'any word order, plurals');
assert.deepEqual(ids('chatbot build'), ids('build chatbot'));
assert.deepEqual(ids('fine tuning'), [3]);
assert(!ids('rag').includes(0), '"rag" is not "average"');
assert.deepEqual(ids('c++'), [6]);
assert.deepEqual(ids('github ana'), [1]);
assert.deepEqual(ids('langch'), [1], 'unfinished word');
assert.deepEqual(engine.find('langchian'), { ids: [1], corrected: 'langchain', partial: false });
assert.deepEqual(engine.find('llama pizza'), { ids: [3], corrected: '', partial: true });
assert.deepEqual(ids('zzzzqqqq'), []);
assert.deepEqual(ids('???'), []);
assert(engine.similar(4).includes(1));
assert(!engine.similar(4).includes(5), 'hides copies of the same title');
assert.deepEqual(engine.similar(6), []);
assert.deepEqual(AiSearch.create([]).find('x').ids, []);

const course = AiSearch.create([
  { title: 'RAG basics', level: 1, skill: 'a' },
  { title: 'RAG evaluation', level: 2, skill: 'a' },
  { title: 'RAG evaluation at scale', level: 4, skill: 'b' },
  { title: 'Watercolour lighting', level: 1, skill: 'c' },
  { title: 'RAG basics', level: 1, skill: 'b' },
  { title: 'RAG pipelines', guess: 2, skill: 'b' },
]);
const next = course.recommend([0]);
assert(!next.includes(0) && !next.includes(4), 'never suggests finished links or copies of them');
assert(!next.includes(3), 'stays on topic');
assert.equal(next.at(-1), 2, 'a big jump in level comes last');
assert(!course.recommend([0], [5]).includes(5), 'skips saved links');
assert.deepEqual(course.recommend([]), []);
console.log('search checks passed');
