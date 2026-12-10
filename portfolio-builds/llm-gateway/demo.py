"""No network: call the HTTP endpoint with two in-process fake providers."""
import json
from fastapi.testclient import TestClient
from gateway import create_app, mock_provider

def main():
    client = TestClient(create_app([mock_provider("mock-primary","timeout"),mock_provider("mock-secondary","ok")]))
    response = client.post("/classify",json={"message":"My invoice says I was billed twice."})
    response.raise_for_status()
    print(json.dumps(response.json(),indent=2))

if __name__ == "__main__":
    main()
