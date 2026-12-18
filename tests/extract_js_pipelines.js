// Loads a mongosh script with a stubbed `db` and prints every aggregate() pipeline as JSON.
// Used by tests/test_mongo_pipelines.py so the pipelines in the .js file are the ones tested.
const fs = require('fs');
const captured = [];
const coll = (name) => ({ aggregate: (p) => { captured.push({ collection: name, pipeline: p }); return { forEach() {}, toArray: () => [] }; } });
const stubDb = { getSiblingDB: () => stubDb, getCollection: coll, getName: () => 'kws_agricultural_db' };
global.db = stubDb; global.print = () => {}; global.printjson = () => {};
eval(fs.readFileSync(process.argv[2], 'utf8'));
process.stdout.write(JSON.stringify(captured));
