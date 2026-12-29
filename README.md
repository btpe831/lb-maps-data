# Map data for LB Maps
Builds a map of Lebanon from open data, tests it, and puts it under Releases, where the app looks for it. It runs by itself every Tuesday and only makes a new map when newer data is out (about once a month). If a test fails, nothing is released and the app keeps the map it has.

Order: `fetch.py`, `lanes.py`, `build.py` and `places.py`, `finish.py`. After changing how the map is built, add 1 to `fixed/revision` so phones fetch it again.

Data © OpenStreetMap contributors (ODbL 1.0) and Overture Maps Foundation. The finished map is available under the ODbL 1.0.
