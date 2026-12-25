import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))
from fastapi.routing import APIRoute
from app.main import app

def extract_routes():
    all_routes = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            for method in route.methods:
                if method not in ('HEAD', 'OPTIONS'):
                    dep_names = [d.call.__name__ for d in route.dependencies if hasattr(d, 'call')]
                    all_routes.append({
                        "method": method,
                        "path": route.path,
                        "endpoint": route.endpoint.__name__,
                        "deps": dep_names
                    })
    return all_routes

if __name__ == "__main__":
    routes = extract_routes()
    print(f"Total endpoints found: {len(routes)}")
    for r in sorted(routes, key=lambda x: (x['path'], x['method'])):
        print(f"{r['method']:<6} {r['path']:<45} -> {r['endpoint']}")
