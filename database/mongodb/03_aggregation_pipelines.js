// =====================================================================
// KWS Hybrid Database | 03_aggregation_pipelines.js  (mongosh)
// Analytics on semi-structured data with the aggregation framework:
// $match $group $project $unwind $lookup $facet $bucket $sortByCount
// $addFields $round $stdDevPop $dateToString $geoNear $ifNull
// Run: mongosh "mongodb://localhost:27017" database/mongodb/03_aggregation_pipelines.js
// =====================================================================
db = db.getSiblingDB('kws_agricultural_db');
const run = (title, coll, pipeline) => {
  print(`\n=== ${title} ===`);
  db.getCollection(coll).aggregate(pipeline).forEach(d => printjson(d));
};

// ---------------------------------------------------------------------
// P1. Average yield per crop and season (harvested trials only)
// ---------------------------------------------------------------------
run('P1 Yield by crop and season', 'field_trials', [
  { $match: { status: 'Harvested' } },
  { $group: { _id: { crop: '$crop_type', season: '$season' },
              trials: { $sum: 1 },
              avg_yield_t_ha: { $avg: '$results.yield_t_ha' },
              best_yield_t_ha: { $max: '$results.yield_t_ha' } } },
  { $project: { _id: 0, crop: '$_id.crop', season: '$_id.season', trials: 1,
                avg_yield_t_ha: { $round: ['$avg_yield_t_ha', 2] }, best_yield_t_ha: 1 } },
  { $sort: { crop: 1, season: 1 } }
]);

// ---------------------------------------------------------------------
// P2. Top 10 varieties by average yield INDEX (yield / crop average),
//     at least 2 harvested trials, enriched with catalogue traits ($lookup)
// ---------------------------------------------------------------------
run('P2 Top varieties by yield index (+ $lookup catalogue)', 'field_trials', [
  { $match: { status: 'Harvested' } },
  { $group: { _id: { crop: '$crop_type', variety: '$variety_code' },
              trials: { $sum: 1 }, avg_yield: { $avg: '$results.yield_t_ha' } } },
  { $group: { _id: '$_id.crop', crop_avg: { $avg: '$avg_yield' },
              varieties: { $push: { variety: '$_id.variety', trials: '$trials', avg_yield: '$avg_yield' } } } },
  { $unwind: '$varieties' },
  { $match: { 'varieties.trials': { $gte: 2 } } },
  { $project: { _id: 0, crop: '$_id', variety_code: '$varieties.variety', trials: '$varieties.trials',
                avg_yield_t_ha: { $round: ['$varieties.avg_yield', 2] },
                yield_index: { $round: [{ $multiply: [100, { $divide: ['$varieties.avg_yield', '$crop_avg'] }] }, 1] } } },
  { $sort: { yield_index: -1 } },
  { $limit: 10 },
  { $lookup: { from: 'variety_catalog', localField: 'variety_code', foreignField: 'variety_code', as: 'cat' } },
  { $addFields: { variety_name: { $first: '$cat.variety_name' }, traits: { $first: '$cat.traits' } } },
  { $project: { cat: 0 } }
]);

// ---------------------------------------------------------------------
// P3. Pest pressure profile per crop: unwind the embedded visits
// ---------------------------------------------------------------------
run('P3 Pest pressure per crop ($unwind observations)', 'field_trials', [
  { $unwind: '$observations' },
  { $group: { _id: { crop: '$crop_type', pressure: '$observations.pest_pressure' }, visits: { $sum: 1 } } },
  { $group: { _id: '$_id.crop', total: { $sum: '$visits' },
              breakdown: { $push: { k: '$_id.pressure', v: '$visits' } } } },
  { $project: { _id: 0, crop: '$_id', total_visits: '$total', breakdown: { $arrayToObject: '$breakdown' } } },
  { $sort: { crop: 1 } }
]);

// ---------------------------------------------------------------------
// P4. Soil moisture statistics per sales region
// ---------------------------------------------------------------------
run('P4 Soil moisture per sales region', 'field_trials', [
  { $unwind: '$observations' },
  { $group: { _id: '$location.sales_region',
              visits: { $sum: 1 },
              avg_moisture: { $avg: '$observations.soil_moisture_pct' },
              min_moisture: { $min: '$observations.soil_moisture_pct' },
              max_moisture: { $max: '$observations.soil_moisture_pct' },
              std_dev: { $stdDevPop: '$observations.soil_moisture_pct' } } },
  { $project: { _id: 0, sales_region: '$_id', visits: 1, min_moisture: 1, max_moisture: 1,
                avg_moisture: { $round: ['$avg_moisture', 2] }, std_dev: { $round: ['$std_dev', 2] } } },
  { $sort: { avg_moisture: -1 } }
]);

// ---------------------------------------------------------------------
// P5. Crop-specific quality metrics (fields that only exist for some crops)
// ---------------------------------------------------------------------
run('P5 Quality metrics (flexible schema, $ifNull)', 'field_trials', [
  { $match: { status: 'Harvested' } },
  { $group: { _id: '$crop_type', trials: { $sum: 1 },
              sugar_pct:   { $avg: '$results.sugar_content_pct' },
              oil_pct:     { $avg: '$results.oil_content_pct' },
              protein_pct: { $avg: '$results.protein_pct' },
              grain_moist: { $avg: '$results.grain_moisture_pct' } } },
  { $project: { _id: 0, crop: '$_id', trials: 1,
                quality_metric: { $ifNull: [
                  { $cond: [{ $ne: ['$sugar_pct', null] }, { $concat: ['sugar ', { $toString: { $round: ['$sugar_pct', 2] } }, ' %'] }, null] },
                  { $cond: [{ $ne: ['$oil_pct', null] }, { $concat: ['oil ', { $toString: { $round: ['$oil_pct', 2] } }, ' %'] }, null] },
                  { $cond: [{ $ne: ['$protein_pct', null] }, { $concat: ['protein ', { $toString: { $round: ['$protein_pct', 2] } }, ' %'] }, null] },
                  { $concat: ['grain moisture ', { $toString: { $round: ['$grain_moist', 1] } }, ' %'] } ] } } },
  { $sort: { crop: 1 } }
]);

// ---------------------------------------------------------------------
// P6. Yield distribution of Corn trials in bands ($bucket)
// ---------------------------------------------------------------------
run('P6 Corn yield bands ($bucket)', 'field_trials', [
  { $match: { crop_type: 'Corn', status: 'Harvested' } },
  { $bucket: { groupBy: '$results.yield_t_ha', boundaries: [9, 10, 11, 12, 13, 14.5], default: 'other',
               output: { trials: { $sum: 1 }, varieties: { $addToSet: '$variety_code' } } } },
  { $project: { band_from_t_ha: '$_id', _id: 0, trials: 1, distinct_varieties: { $size: '$varieties' } } }
]);

// ---------------------------------------------------------------------
// P7. Customer feedback dashboard in ONE query ($facet)
// ---------------------------------------------------------------------
run('P7 Feedback dashboard ($facet)', 'customer_feedback', [
  { $facet: {
      rating_histogram: [ { $group: { _id: '$rating', reviews: { $sum: 1 } } }, { $sort: { _id: -1 } } ],
      top_tags:         [ { $unwind: '$tags' }, { $sortByCount: '$tags' }, { $limit: 5 } ],
      by_channel:       [ { $group: { _id: '$channel', avg_rating: { $avg: '$rating' }, n: { $sum: 1 } } },
                          { $project: { n: 1, avg_rating: { $round: ['$avg_rating', 2] } } }, { $sort: { n: -1 } } ],
      worst_varieties:  [ { $group: { _id: '$variety_code', avg_rating: { $avg: '$rating' }, n: { $sum: 1 } } },
                          { $match: { n: { $gte: 3 } } }, { $sort: { avg_rating: 1 } }, { $limit: 3 } ]
  } }
]);

// ---------------------------------------------------------------------
// P8. Activity log: events per month and type ($dateToString)
// ---------------------------------------------------------------------
run('P8 Events per month and type', 'activity_logs', [
  { $group: { _id: { month: { $dateToString: { format: '%Y-%m', date: '$timestamp' } }, type: '$event_type' },
              events: { $sum: 1 } } },
  { $group: { _id: '$_id.month', total: { $sum: '$events' },
              by_type: { $push: { k: '$_id.type', v: '$events' } } } },
  { $project: { _id: 0, month: '$_id', total: 1, by_type: { $arrayToObject: '$by_type' } } },
  { $sort: { month: 1 } }
]);

// ---------------------------------------------------------------------
// P9. Failed logins by source (security monitoring)
// ---------------------------------------------------------------------
run('P9 Failed logins', 'activity_logs', [
  { $match: { event_type: 'USER_LOGIN', 'details.success': false } },
  { $group: { _id: '$source', failed: { $sum: 1 }, users: { $addToSet: '$entity.id' } } },
  { $project: { _id: 0, source: '$_id', failed: 1, distinct_users: { $size: '$users' } } },
  { $sort: { failed: -1 } }
]);

// ---------------------------------------------------------------------
// P10. Nearest trials to the Einbeck breeding station ($geoNear, 2dsphere)
// ---------------------------------------------------------------------
run('P10 Nearest trials ($geoNear)', 'field_trials', [
  { $geoNear: { near: { type: 'Point', coordinates: [9.87, 51.82] }, distanceField: 'distance_m',
                spherical: true, maxDistance: 300000 } },
  { $limit: 5 },
  { $project: { _id: 0, trial_id: 1, crop_type: 1, 'location.district_code': 1,
                distance_km: { $round: [{ $divide: ['$distance_m', 1000] }, 1] } } }
]);
