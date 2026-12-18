// =====================================================================
// KWS Hybrid Database | 04_indexes_explain.js  (mongosh)
// Index optimisation evidence: compares COLLSCAN vs IXSCAN with
// explain('executionStats') and lists all indexes with their sizes.
// Run: mongosh "mongodb://localhost:27017" database/mongodb/04_indexes_explain.js
// =====================================================================
db = db.getSiblingDB('kws_agricultural_db');

const summary = (label, exp) => {
  const s = exp.executionStats;
  let stage = exp.queryPlanner.winningPlan;
  const stages = [];
  while (stage) { stages.push(stage.stage + (stage.indexName ? `(${stage.indexName})` : '')); stage = stage.inputStage || (stage.queryPlan && stage.queryPlan.inputStage) || stage.queryPlan; if (stages.length > 6) break; }
  print(`${label.padEnd(46)} plan=${stages.join(' <- ').padEnd(48)} docsExamined=${String(s.totalDocsExamined).padStart(4)} keysExamined=${String(s.totalKeysExamined).padStart(4)} returned=${s.nReturned} ms=${s.executionTimeMillis}`);
};

print('\n== E1. Trials of one variety in one season ==');
const q1 = { variety_code: 'KWS-CRN-014', season: 2025 };
summary('without index  (hint $natural = COLLSCAN)', db.field_trials.find(q1).hint({ $natural: 1 }).explain('executionStats'));
summary('with ix_variety_season (compound)',         db.field_trials.find(q1).explain('executionStats'));

print('\n== E2. All trials hosted by one MySQL client (cross-DB link) ==');
const q2 = { host_client_id: 12 };
summary('without index', db.field_trials.find(q2).hint({ $natural: 1 }).explain('executionStats'));
summary('with ix_host_client', db.field_trials.find(q2).explain('executionStats'));

print('\n== E3. Low ratings for one variety (equality + range + sort) ==');
const q3 = db.customer_feedback.find({ variety_code: 'KWS-SBT-001', rating: { $lte: 3 } }).sort({ rating: -1 });
summary('with ix_variety_rating (ESR rule)', q3.explain('executionStats'));

print('\n== E4. Text search uses the text index ==');
summary('with tx_feedback_search', db.customer_feedback.find({ $text: { $search: 'emergence' } }).explain('executionStats'));

print('\n== E5. Index inventory and sizes ==');
for (const c of ['field_trials', 'variety_catalog', 'customer_feedback', 'activity_logs', 'variety_performance_report']) {
  const st = db.getCollection(c).aggregate([{ $collStats: { storageStats: {} } }]).toArray()[0].storageStats;
  print(`${c.padEnd(28)} docs=${String(st.count).padStart(4)} dataKB=${(st.size / 1024).toFixed(1).padStart(7)} indexKB=${(st.totalIndexSize / 1024).toFixed(1).padStart(6)}`);
  db.getCollection(c).getIndexes().forEach(i => print(`    - ${i.name.padEnd(22)} ${JSON.stringify(i.key)}${i.unique ? ' UNIQUE' : ''}${i.expireAfterSeconds ? ' TTL=' + i.expireAfterSeconds + 's' : ''}`));
}
