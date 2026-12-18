// =====================================================================
// KWS Hybrid Database | 02_crud_operations.js  (mongosh)
// CREATE / READ / UPDATE / DELETE on kws_agricultural_db, plus a
// demonstration that the $jsonSchema validator rejects bad documents.
// Re-runnable: removes its own demo documents first.
// Run: mongosh "mongodb://localhost:27017" database/mongodb/02_crud_operations.js
// =====================================================================
db = db.getSiblingDB('kws_agricultural_db');
const show = (title, value) => { print(`\n--- ${title} ---`); printjson(value); };

// clean-up of a previous run
db.field_trials.deleteMany({ trial_id: /^TR_2027_9/ });
db.customer_feedback.deleteMany({ tags: 'demo' });

// =====================================================================
// C : CREATE
// =====================================================================
// C1. Register a new 2027 trial. Note the crop-specific and schema-v2
//     fields: no migration is needed to store them.
const newTrial = {
  trial_id: 'TR_2027_901',
  season: 2027,
  status: 'Planned',
  crop_type: 'Sugarbeet',
  variety_code: 'KWS-SBT-001',          // -> MySQL seed_varieties
  host_client_id: 12,                   // -> MySQL clients
  location: { district_code: 'DE-001', country_code: 'DE', sales_region: 'Central Europe',
              geo: { type: 'Point', coordinates: [9.93, 51.82] } },
  plot: { plot_number: 901, area_ha: 1.25, soil_type: 'Loess', replicates: 4 },
  sowing_date: new Date('2027-03-28'),
  treatments: ['Fungicide seed dressing', 'Biostimulant'],
  observations: [],
  researcher: { name: 'Dr. Hanna Vogel', email: 'h.vogel@kws-trials.example.com' },
  schema_version: 2,
  remote_sensing: { provider: 'DroneScan', ndvi_series: [] },
  created_at: new Date()
};
show('C1 insertOne field_trials', db.field_trials.insertOne(newTrial));

// C2. Bulk-insert customer feedback captured by an advisor
show('C2 insertMany customer_feedback', db.customer_feedback.insertMany([
  { client_id: 12, variety_code: 'KWS-SBT-001', rating: 5, title: 'Very even emergence',
    comment: 'Very even emergence and strong early vigour on our loess fields.', tags: ['emergence', 'demo'],
    channel: 'Advisor visit', helpful_votes: 0, created_at: new Date() },
  { client_id: 12, variety_code: 'KWS-CRN-003', rating: 3, title: 'Average year',
    comment: 'Average yield, dry summer limited the result.', tags: ['yield', 'demo'],
    channel: 'Web portal', helpful_votes: 0, created_at: new Date() }
]));

// =====================================================================
// R : READ
// =====================================================================
// R1. Equality + projection: one trial, only the fields the UI needs
show('R1 findOne by trial_id', db.field_trials.findOne(
  { trial_id: 'TR_2027_901' }, { _id: 0, trial_id: 1, crop_type: 1, variety_code: 1, 'plot.area_ha': 1 }));

// R2. Compound filter + sort + limit: best harvested Corn trials
show('R2 top 5 Corn yields', db.field_trials.find(
  { crop_type: 'Corn', status: 'Harvested' },
  { _id: 0, trial_id: 1, variety_code: 1, 'results.yield_t_ha': 1, 'location.country_code': 1 })
  .sort({ 'results.yield_t_ha': -1 }).limit(5).toArray());

// R3. Query INSIDE the embedded array: trials with a visit that had
//     High pest pressure AND soil moisture below 18 % on the same visit
show('R3 $elemMatch on observations', db.field_trials.find(
  { observations: { $elemMatch: { pest_pressure: 'High', soil_moisture_pct: { $lt: 18 } } } },
  { _id: 0, trial_id: 1, crop_type: 1 }).limit(5).toArray());

// R4. Flexible schema: only documents that HAVE the crop-specific field
show('R4 $exists sugar_content_pct', db.field_trials.countDocuments({ 'results.sugar_content_pct': { $exists: true } }));

// R5. $in + array field: catalogue entries recommended for two regions
show('R5 catalogue by region', db.variety_catalog.find(
  { recommended_regions: { $all: ['Central Europe', 'Scandinavia'] } },
  { _id: 0, variety_code: 1, variety_name: 1, recommended_regions: 1 }).limit(5).toArray());

// R6. Full-text search on unstructured comments (text index tx_feedback_search)
show('R6 $text search "delivery"', db.customer_feedback.find(
  { $text: { $search: 'delivery late damaged' } },
  { _id: 0, client_id: 1, rating: 1, comment: 1, score: { $meta: 'textScore' } })
  .sort({ score: { $meta: 'textScore' } }).limit(5).toArray());

// R7. Geospatial: trials within 150 km of Einbeck (DE) (2dsphere index)
show('R7 $nearSphere 150 km of Einbeck', db.field_trials.find(
  { 'location.geo': { $nearSphere: { $geometry: { type: 'Point', coordinates: [9.87, 51.82] },
                                       $maxDistance: 150000 } } },
  { _id: 0, trial_id: 1, 'location.district_code': 1 }).limit(5).toArray());

// =====================================================================
// U : UPDATE
// =====================================================================
// U1. Record a field visit: $push into the bounded array ($slice keeps last 20)
show('U1 $push observation', db.field_trials.updateOne(
  { trial_id: 'TR_2027_901' },
  { $set: { status: 'Active', updated_at: new Date() },
    $push: { observations: { $each: [{ visit_date: new Date('2027-04-25'), bbch_stage: 14,
                                       soil_moisture_pct: 27.5, plant_height_cm: 6.0, pest_pressure: 'Low' }],
                             $slice: -20 },
             'remote_sensing.ndvi_series': 0.41 } }));

// U2. Correct a data-entry error with arrayFilters (only the matching visit)
show('U2 arrayFilters', db.field_trials.updateOne(
  { trial_id: 'TR_2027_901' },
  { $set: { 'observations.$[v].soil_moisture_pct': 25.9 } },
  { arrayFilters: [{ 'v.bbch_stage': 14 }] }));

// U3. updateMany + $inc: feedback marked helpful
show('U3 updateMany $inc', db.customer_feedback.updateMany({ tags: 'demo' }, { $inc: { helpful_votes: 1 } }));

// U4. Upsert: catalogue review timestamp (insert if missing, update if present)
show('U4 upsert', db.variety_catalog.updateOne(
  { variety_code: 'KWS-SBT-001' },
  { $set: { last_reviewed: new Date() }, $addToSet: { certifications: 'OECD Seed Scheme' } },
  { upsert: true }));

// =====================================================================
// D : DELETE
// =====================================================================
show('D1 deleteOne', db.customer_feedback.deleteOne({ tags: 'demo', rating: 3 }));
show('D2 deleteMany (abandoned 2024 trials, simulated archive policy - counted only)',
     db.field_trials.countDocuments({ season: 2024, status: 'Abandoned' }));
show('D3 deleteOne demo trial', db.field_trials.deleteOne({ trial_id: 'TR_2027_901' }));
db.customer_feedback.deleteMany({ tags: 'demo' });

// =====================================================================
// VALIDATION DEMO - these inserts are REJECTED by $jsonSchema
// =====================================================================
const tryInsert = (label, coll, doc) => {
  try { db.getCollection(coll).insertOne(doc); print(`!! ${label}: unexpectedly accepted`); }
  catch (e) { print(`REJECTED (${label}): code ${e.code} ${e.codeName || ''}`); }
};
print('\n--- Validator demo ---');
tryInsert('rating 7 is outside 1..5', 'customer_feedback',
  { client_id: 1, variety_code: 'KWS-CRN-001', rating: 7, comment: 'Great', created_at: new Date() });
tryInsert('missing host_client_id', 'field_trials',
  { trial_id: 'TR_2027_999', season: 2027, status: 'Planned', crop_type: 'Corn', variety_code: 'KWS-CRN-001',
    location: { district_code: 'DE-001', geo: { type: 'Point', coordinates: [9.9, 51.8] } },
    plot: { plot_number: 1, area_ha: 1 }, observations: [], created_at: new Date() });
tryInsert('unknown crop type', 'variety_catalog',
  { variety_code: 'X-1', variety_name: 'X', crop_type: 'Banana', traits: ['tasty'], agronomy: {} });
tryInsert('duplicate trial_id (unique index)', 'field_trials',
  Object.assign({}, db.field_trials.findOne({}, { _id: 0 })));
