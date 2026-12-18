// =====================================================================
// KWS Hybrid Database | 01_setup_collections.js  (mongosh, MongoDB 6/7/8)
// Creates database kws_agricultural_db with:
//   - $jsonSchema validators   (schema/collections.json)
//   - indexes: unique, compound, multikey, text, 2dsphere, TTL
//   - sample data (database/mongodb/data/*.json, >= 100 docs each)
// Run from the repository root:
//   mongosh "mongodb://localhost:27017" database/mongodb/01_setup_collections.js
// =====================================================================
const fs = require('fs');
const path = require('path');

const BASE = path.resolve(process.env.KWS_MONGO_DIR || 'database/mongodb');
const spec = JSON.parse(fs.readFileSync(path.join(BASE, 'schema', 'collections.json'), 'utf8'));

db = db.getSiblingDB('kws_agricultural_db');
print(`\n== Setting up ${db.getName()} ==`);

for (const [name, def] of Object.entries(spec.collections)) {
  db.getCollection(name).drop();

  // 1) collection + validator (validationLevel strict, invalid writes are rejected)
  const opts = def.validator ? { validator: def.validator, validationLevel: 'strict', validationAction: 'error' } : {};
  db.createCollection(name, opts);

  // 2) indexes
  for (const ix of def.indexes) {
    const keys = {};
    ix.keys.forEach(([field, dir]) => { keys[field] = dir; });
    db.getCollection(name).createIndex(keys, ix.options);
  }

  // 3) sample data (Extended JSON keeps real Date types)
  const dataFile = path.join(BASE, 'data', `${name}.json`);
  if (fs.existsSync(dataFile)) {
    const docs = EJSON.parse(fs.readFileSync(dataFile, 'utf8'));
    db.getCollection(name).insertMany(docs, { ordered: true });
  }
  const idx = db.getCollection(name).getIndexes().map(i => i.name).join(', ');
  print(`${name.padEnd(28)} docs=${String(db.getCollection(name).countDocuments()).padStart(4)}  indexes=[${idx}]`);
}
print('\nSetup complete.\n');
