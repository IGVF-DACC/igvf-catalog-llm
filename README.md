# IGVF Catalog LLM

[![Coverage Status](https://coveralls.io/repos/github/IGVF-DACC/igvf-catalog-llm/badge.svg?branch=dev)](https://coveralls.io/github/IGVF-DACC/igvf-catalog-llm?branch=dev)

## Overview

IGVF Catalog LLM is a Flask-based web application that leverages OpenAI's GPT models and LangChain to translate natural language questions into ArangoDB AQL queries, enabling advanced querying of the IGVF Catalog knowledge graph. The project also includes AWS CDK infrastructure-as-code for cloud deployment.

## Features

- Natural language to AQL translation using OpenAI GPT-4o and LangChain
- Query ArangoDB for genomics and biomedical data
- Example-driven prompt engineering for accurate AQL generation
- Docker and docker-compose support for easy deployment
- AWS CDK scripts for cloud infrastructure

## Directory Structure

```text
.
├── igvf-catalog-llm/         # Flask app and core logic
│   ├── app.py                # Main Flask application
│   ├── requirements.txt      # Python dependencies
│   ├── aql_examples.py       # Example AQL queries
│   ├── select_collections.py # Collection selection logic
│   └── prompt_template.py    # Prompt template for LLM
├── cdk/                     # AWS CDK infrastructure code
├── docker/                  # Docker-related files
├── docker-compose.yaml      # Docker Compose setup
└── README.md                # Project documentation
```

## Requirements

- Python 3.9+
- Catalog ArangoDB instance (cloud or local)
- OpenAI API key
- Docker (optional, for containerized deployment)

## Setup

### 1. Set environment variables

Create a `.env` file for following variables:

- `CATALOG_USERNAME` (ArangoDB username)
- `CATALOG_PASSWORD` (ArangoDB password, used only to connect to the database)
- `APP_PASSWORD` (password for this app)
- `OPENAI_API_KEY` (OpenAI API key)

### 2. Run with Docker Compose

```sh
docker-compose up --build
```

The app will be available at [http://localhost:5000](http://localhost:5000)

### Curated edge schema

The app merges a committed curated edge schema into the live Arango schema at startup. Two files are kept in the repo and selected like `BACKEND_URL` via `CURATED_EDGE_SCHEMA_PATH` (CDK sets this per environment; local defaults to the `.dev` file):

| File | Source | Used by |
|------|--------|---------|
| `curated_edge_schema.dev.json` | [igvf-catalog `dev`](https://github.com/IGVF-DACC/igvf-catalog/tree/dev/data/schemas/edges) | demo, dev, local |
| `curated_edge_schema.prod.json` | igvf-catalog `main` | production |

```sh
python scripts/generate_curated_edge_schema.py --from-github --ref dev \
  --output curated_edge_schema.dev.json
python scripts/generate_curated_edge_schema.py --from-github --ref main \
  --output curated_edge_schema.prod.json
```

## API Endpoints

### Health Check

```bash
GET /health
```

Returns the status of the ArangoDB connection and LLM initialization.

### Query Endpoint

```bash
POST /query
Content-Type: application/json
{
  "password": "<APP_PASSWORD>",
  "query": "Tell me about gene SAMD11"
}
```

Generates AQL, runs it against ArangoDB, and asks the LLM to explain the rows.

### Graph Query Generator Endpoint

```bash
POST /graph-query-generator
Content-Type: application/json
{
  "password": "<APP_PASSWORD>",
  "query": "Tell me about gene SAMD11"
}
```

Returns a JSON response with the generated AQL query. This endpoint does not execute the query or return an LLM explanation.

## Infrastructure (AWS CDK)

- The `cdk/` directory contains AWS CDK scripts for deploying the app and related resources (e.g., Fargate, Load Balancer, Route 53).
- See `cdk/README.md` for CDK usage and commands.
