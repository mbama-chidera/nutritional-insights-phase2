# Nutritional Insights

Cloud-native course project using the All_Diets.csv dataset.

## Run the analysis

Build with `docker build -t diet-analysis .`, then run `docker compose up --build` to generate results in `docker_outputs`.

## Serverless simulation

Start Azurite Blob Storage on port 10000, upload All_Diets.csv to the datasets container using Azure Storage Explorer, install requirements-serverless.txt, and run lambda_function.py. Results are saved to simulated_nosql/results.json.

## CI/CD

The GitHub Actions workflow builds the Docker image, tests missing-value handling and safe ratios, pushes and pulls the image through a temporary local registry, runs the analysis in a deployed container, verifies the output, and saves the generated artifacts. It runs on main pushes, pull requests, or manual dispatch.

The registry and deployment are simulations on the GitHub runner. No paid cloud resources or cloud credentials are required.
