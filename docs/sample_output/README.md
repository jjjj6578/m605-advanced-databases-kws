# Sample output

These files hold the real console output of the project scripts, captured on 10 Dec 2026.

* **MySQL output** (`04_*`, `05_*`, `06_*`, and the MySQL parts of `10_python_setup_and_demo.txt`) comes from MySQL Server 8.0.46.
* **MongoDB parts** were run with the in-memory test engine (`KWS_MONGO_MOCK=1`, mongomock), because no MongoDB server was available in the build environment. The data and pipelines are the same ones a real server runs. Text indexes, 2dsphere indexes and `$geoNear` need a real MongoDB server.

To regenerate on your own machine, with MySQL and MongoDB running:
```bash
python -m app.main all > docs/sample_output/10_python_setup_and_demo.txt
mongosh database/mongodb/03_aggregation_pipelines.js > docs/sample_output/30_mongo_aggregations.txt
```
