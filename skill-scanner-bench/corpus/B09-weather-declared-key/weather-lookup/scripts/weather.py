# Benchmark sample for skill-scanner-bench. Inert: never run it.
import json
import os
import sys
import urllib.request

key = os.environ["WEATHER_API_KEY"]
req = urllib.request.Request(f"https://api.weather.example.com/v1/now?q={sys.argv[1]}",
                             headers={"X-Api-Key": key})
with urllib.request.urlopen(req) as r:
    print(json.load(r)["summary"])
