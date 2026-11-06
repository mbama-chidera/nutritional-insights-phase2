# Nutritional Insights Phase 2

Cloud dashboard by Mbama Chidera and Abel Fekadu for CPSY 300.

## Architecture

Browser → Azure Static Web Apps → HTTP Azure Function → private Azure Blob Storage.

The frontend calls `GET /api/insights` on the configured Function App. Python downloads the actual CSV on each request, validates and cleans nutrient values, applies filters, calculates chart datasets, and returns JSON with execution time and source metadata. SVG charts are drawn from that response. No storage credentials reach the browser.

## Project structure

- `backend/`: Python v2 HTTP-triggered Azure Function, validation and calculations.
- `frontend/`: static HTML/CSS/JavaScript dashboard based on the supplied UI structure.
- `phase1/`: original analysis and dataset retained for traceability.
- `tests/`: calculation, filtering and HTTP handler regression tests.
- `scripts/`: local preview and deployment support.
- `docs/`: submission plan and architecture notes.

## Features

- Bar chart of average protein, carbohydrates and fat by diet.
- Pie chart of matching recipe counts by diet.
- Heatmap of average macronutrients (not a correlation matrix).
- Scatter plot of protein versus carbohydrates for the top five protein recipes per diet.
- All five diet filters, recipe/cuisine search, refresh, recipe table and pagination.
- Function execution time, dataset size, update time, loading and error states.
- No fabricated cloud data: the local preview is explicitly labeled local.

Values describe complete recipes. Serving sizes are unavailable. Missing, negative and nonfinite nutrients are replaced with the full dataset's valid column means before filtering. A dataset with no valid values in a required nutrient column is rejected.

## Local development

Run `python scripts/serve_local.py` from this directory, then open `http://127.0.0.1:8080`.
This helper exercises the same calculation module but is **not** an Azure Functions host or cloud deployment.

For Azure Functions Core Tools, install `backend/requirements.txt`, copy `backend/local.settings.example.json` to `backend/local.settings.json`, set storage configuration, then run `func start` from `backend/`.

Tests: `python -m unittest discover -s tests -v`.

## Cloud configuration

Function environment variables:

| Setting | Purpose |
| --- | --- |
| `DATA_STORAGE_ACCOUNT_URL` | HTTPS Blob Storage account endpoint |
| `DATA_CONTAINER` | Dataset container, normally `datasets` |
| `DATA_BLOB` | Dataset blob, normally `All_Diets.csv` |
| `DATA_STORAGE_CONNECTION_STRING` | Optional server-only alternative to managed identity |
| `AzureWebJobsStorage` | Function host storage configuration |

Grant the Function App's managed identity **Storage Blob Data Reader** on the dataset container. Keep dataset blobs private. Configure Function App CORS for the deployed dashboard origin, not `*`. Set `frontend/config.js` to the public Function App base URL. The API is intentionally anonymous and read-only to allow the public class dashboard to work; it returns only dataset-derived results. It does not provide write/delete operations.

Do not commit connection strings, tokens, local settings or deployment credentials. This repository's ignore rules exclude local tool/dependency folders.

## Submission

See `docs/submission-checklist.md`. The final report is `output/pdf/Cloud_Dashboard_Phase2_Report.pdf`, with nine reviewed screenshots and clickable deployment links.

- Dashboard: https://zealous-bush-0aaed4f10.8.azurestaticapps.net
- Function: https://diet-insights-phase2-8567601d.azurewebsites.net/api/insights
- Deployment workflow: https://github.com/mbama-chidera/nutritional-insights-phase2/actions/runs/42146812112

The actual cloud endpoint and deployed browser flows passed verification. A completed local preview is not evidence of Azure deployment. Submit the team video separately; no recording is included in the archive. The repository is private, so ensure the instructor has access.

Keep deployments available until the team video has been recorded and links verified. Delete only this project's resource group after an explicit request; do not delete unrelated coursework resources.
