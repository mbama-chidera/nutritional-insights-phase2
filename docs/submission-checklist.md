# Phase 2 submission checklist

The November 3 class announcement requires a complete UI, a team video of about ten minutes, and a PDF or Word document with one or two screenshots for each rubric item. Include GitHub and working deployment links.

| Rubric | Required evidence |
| --- | --- |
| Azure deployment (20) | Resource group with Function App and Storage Account; uploaded CSV in private Blob container |
| Frontend dashboard (20) | Public Azure dashboard showing layout and working controls |
| Data visualization (20) | Four loaded visualizations; a filtered view demonstrating changed results |
| Integration (20) | Real cloud endpoint response with metadata; dashboard displaying matching results |
| Cloud practices (10) | App-setting names with secrets hidden; managed identity and reader role scope |
| Documentation and presentation (10) | Architecture and workflow explanation, challenges, GitHub URL and team video |

## Screenshot rules

Capture only required evidence. Include the Windows taskbar with date and time. Exclude the mouse pointer. Pause after each captured submission screenshot and show it to the user before continuing. Do not fabricate, overlay or alter screenshot dates, results or Azure deployment status. Do not expose keys or tokens. Build the final PDF at the end after evidence review.

## Video responsibilities

Mbama: Azure Function, Blob Storage, processing and backend configuration.
Abel: frontend UI, four visualizations, controls and frontend deployment.
Both: explain integration, demonstrate live links and describe actual challenges. This is the planned work division; do not invent individual commits, hours or attendance.

## Deliverable links

- Repository: https://github.com/mbama-chidera/nutritional-insights-phase2
- Azure Function: https://diet-insights-phase2-8567601d.azurewebsites.net/api/insights
- Azure dashboard: https://zealous-bush-0aaed4f10.8.azurestaticapps.net
- Successful dashboard deployment: https://github.com/mbama-chidera/nutritional-insights-phase2/actions/runs/42146812112
- Successful checks: https://github.com/mbama-chidera/nutritional-insights-phase2/actions/runs/42146812107
- Cloud verification: `cloud-verification.json`; real Blob download, charts, filters, pagination, empty results and CORS passed
- Final report: `output/pdf/Cloud_Dashboard_Phase2_Report.pdf` (13 pages, all nine reviewed screenshots)
- Submission archive: `output/Phase2_Submission.zip` (report, source, dataset, documentation and evidence; video submitted separately)
- Team video: to be recorded by both team members
