import json, urllib.request, urllib.error
base = "http://127.0.0.1:8000"
spec = json.load(urllib.request.urlopen(base + "/openapi.json"))
ref = spec["paths"]["/api/v1/auth/signup"]["post"]["requestBody"]["content"]["application/json"]["schema"]["$ref"]
schema = spec["components"]["schemas"][ref.split("/")[-1]]
print("required:", schema.get("required"))
print("fields:", list(schema["properties"].keys()))

body = {"full_name": "Test User", "email": "test@example.com", "phone_number": "9999999999", "password": "Test@12345"}
req = urllib.request.Request(base + "/api/v1/auth/signup", json.dumps(body).encode(), {"Content-Type": "application/json"})
try:
    print(urllib.request.urlopen(req).read().decode())
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode())
