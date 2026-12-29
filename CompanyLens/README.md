# CompanyLens — deployment-ready application

Company search using Python/FastAPI, Pandas, a hash map, a Trie, and edit-distance fuzzy matching. The responsive HTML/CSS/JavaScript frontend uses asynchronous Fetch requests to the API. The supplied CSV contains 600 records.

## 1. Run locally on macOS

Extract this archive into a new folder (keep your original working project as a backup). Open the extracted CompanyLens folder in VS Code. Stop the previous frontend and backend servers with Ctrl+C.

Run in the VS Code terminal from the CompanyLens root (Python 3.10+):

    python3 -m venv .venv
    source .venv/bin/activate
    python3 -m pip install -r requirements.txt
    python3 -m uvicorn backend.main:app --reload --port 8000

Open http://localhost:8000 in your browser. No second terminal or separate frontend server is needed.

- Website: http://localhost:8000
- API health: http://localhost:8000/api/health
- API documentation: http://localhost:8000/docs

## 2. Deploy on Render

Only upload the CSV if you have permission to share its records through a public website. A private GitHub repository does not make the deployed website private.

1. Create a GitHub repository and commit the **contents** of the extracted CompanyLens folder so that requirements.txt and render.yaml are at the repository root. Do not commit the virtual environment or secrets.
2. Sign in at https://dashboard.render.com/ and create a Blueprint using the repository. The included render.yaml defines one Python web service on the free instance type.
3. Review the configuration and create the service. Rename the service if the default name conflicts.
4. Wait for the build and deployment to succeed. Open the public URL shown by Render and test the search. Share that actual URL with your evaluator.

Alternatively, create a **Web Service** manually instead of a Blueprint, connect the repository, and enter these settings:

| Setting | Value |
| --- | --- |
| Runtime | Python |
| Root directory | Repository root (blank) |
| Build command | `pip install -r requirements.txt` |
| Start command | `uvicorn backend.main:app --host 0.0.0.0 --port $PORT` |
| Health check path | `/api/health` |
| Instance type | Free, if appropriate for a demo |

Run only one of the deployment methods, not both. Review the hosting plan and its current limits before confirming. Do not use --reload in deployment.

Official documentation: https://render.com/docs/deploy-fastapi and https://render.com/docs/infrastructure-as-code.

## 3. Try the deployed application

- Search for `Manthn Logistcs` or `Kaveriya Trdaing` (typos).
- Search for `Harbourly Electricals Pvt Ltd` (similar/duplicate company names).
- Search for `U16488TG1997PTC100685` (company number).
- Apply the Delhi filter to that number to check recovery suggestions.
- Compare two companies; check details and pagination.

## Design and limitations

FastAPI serves frontend/index.html and frontend assets at the root, and serves the API at /api/*. Fetch uses the current origin, so localhost and a public HTTPS domain work without JavaScript changes or cross-origin configuration. The CSV remains outside the public static directory. Pandas loads it once at startup; COMPANYLENS_CSV can optionally override its path. The dataset is a snapshot, not live official registry data. Matching scores indicate relevance, not verified company identity.

This is a public demonstration build, not a hardened enterprise service. API records are accessible without authentication; no rate limiter is configured. Use an authorized dataset and add access controls/rate limits if the deployment requires them. Free hosting may have cold starts or resource limits.
