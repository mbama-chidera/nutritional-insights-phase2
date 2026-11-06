# Architecture and workflow

## Components

1. **Azure Static Web Apps, Free plan** hosts the HTML, CSS and JavaScript dashboard. The design uses a simple blue-and-white layout with responsive chart panels and a recipe table.
2. **Azure Function App, Python 3.12** exposes the read-only HTTP endpoint `/api/insights`. It downloads and analyzes the dataset on each request. `/api/health` reports service availability.
3. **Azure Blob Storage** holds `datasets/All_Diets.csv` in a private container. The application reuses its SDK client within a worker process. Its managed identity receives Storage Blob Data Reader scoped to the dataset container.
4. **GitHub** stores frontend, backend, tests and deployment scripts. Automated checks validate calculations and HTTP responses. The dashboard deployment workflow uses an encrypted GitHub Actions deployment secret.

## Request flow

Browser selects diet/search/page → HTTP Function → download private CSV → normalize labels and validate nutrients → impute invalid values → apply filters → calculate chart datasets and page recipes → return JSON → browser draws four SVG charts and table.

The Function returns execution time, UTC generation time, source blob name and downloaded byte count. The four charts show average nutrient amounts, recipe distribution, macronutrient averages as a heatmap, and protein/carbohydrate relationships for the top-five protein-rich recipes in each diet.

## Validation

- Actual Phase 1 dataset: 7,806 recipes, five diets, 703,100 bytes.
- Regression tests compare diet counts and protein averages against Phase 1.
- Additional tests cover filtering, empty results, missing columns, invalid nutrients, HTTP parameters, Blob download responses and sanitized storage errors.
- Browser tests cover all four charts, diet selection, pagination, empty-result handling, refresh, failed-request recovery and mobile horizontal overflow.
- Successful initial GitHub check run: https://github.com/mbama-chidera/nutritional-insights-phase2/actions/runs/42145142858
- Cloud endpoint verification passed for all diets, the keto filter, pagination, empty results, the exact dataset byte count and CORS. See `cloud-verification.json` for the actual cloud response metadata.
- The deployed dashboard also passed browser checks for all four charts, filters, pagination, refresh, empty results, error recovery and mobile overflow. No mock data was substituted for cloud responses.
- Successful dashboard deployment: https://github.com/mbama-chidera/nutritional-insights-phase2/actions/runs/42146812112
- Live dashboard: https://zealous-bush-0aaed4f10.8.azurestaticapps.net
- Function endpoint: https://diet-insights-phase2-8567601d.azurewebsites.net/api/insights

## Configuration and security

The browser receives only a public Function App URL. Storage credentials are never embedded in HTML or JavaScript. Dataset access uses the Function App identity. The host's internal storage settings are managed server-side. CORS allows the deployed dashboard origin. The API permits anonymous read access to calculated recipe data for this public class dashboard, without dataset upload or delete endpoints.

Local settings, credentials and tool/dependency directories are excluded from Git. Deployment tokens are encrypted as GitHub Actions secrets. Screenshots must hide secret values. No permanent always-on application server is required.

## Challenges and resolutions

- Phase 1 supplied a manually invoked local script. Phase 2 adds a Python v2 HTTP Azure Function wrapper and separates cloud access from reusable calculation logic.
- The provided UI contained chart placeholders and inactive controls. Phase 2 adds real chart rendering, backend requests, filters, refresh, pagination, loading states and error handling.
- Azure student subscription policy restricts deployment regions. The selected Function/Storage location is Canada Central, an allowed region; static hosting is created in allowed Central US.
- The subscription initially lacked Microsoft.Web and Microsoft.App provider registration. Registering these providers allowed provisioning to proceed.
- Local preview is clearly labeled local and is not treated as evidence of cloud deployment.

## Cost and presentation

Use consumption-based function execution, standard locally redundant Blob Storage and Free Static Web Apps. These choices reduce idle cost but do not guarantee that the Azure bill is zero. Retain live resources through the team recording and verification. Delete only the dedicated project resource group after explicit user approval.

The final report is produced after the required screenshots have been captured and reviewed. The team video must be recorded by the actual team members and show their own contributions.
