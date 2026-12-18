import json, urllib.request
spec = json.load(urllib.request.urlopen("http://127.0.0.1:8000/openapi.json"))
for path, ops in sorted(spec["paths"].items()):
    for method in ops:
        print(method.upper().ljust(7), path)
