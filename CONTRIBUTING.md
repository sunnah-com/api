# Contributing to sunnah-com/api

Thank you for your interest in contributing to the official API of sunnah.com! This project provides programmatic access to hadith collections and related Islamic textual data. Your contributions help improve the reliability and reach of this resource.

This guide explains how to set up your development environment, verify changes, and submit pull requests for review by the maintainers at [sunnah-com](https://github.com/sunnah-com).

---

## 1. Maintainer & Repository Overview

- **Repository:** [sunnah-com/api](https://github.com/sunnah-com/api)
- **Description:** API for sunnah.com — retrieving information about hadith collections.
- **Primary Language:** Python
- **Default Branch:** `master`
- **Homepage / Live URL:** https://sunnah.com
- **Copyright Holder:** Sunnah.com (@sunnah-com), 2016–2026
- **Owner Profile:** [https://github.com/sunnah-com](https://github.com/sunnah-com) (Organization)

All pull requests should target the `master` branch and will be reviewed by the repository maintainers before being merged.

---

## 2. Prerequisites & Local Development Setup

### Required Tools

- **Python 3.10** (matching the `python:3.10-slim` base image used in `Dockerfile`)
- **pip** (Python package manager)
- **Git**
- **Docker** and **Docker Compose** (optional, for full local stack with MySQL)

### Environment Variables

Create a local `.env.local` file based on the provided sample:

```bash
cp .env.local.sample .env.local
```

Then open `.env.local` and update values as needed for your local environment. The sample file is located at `.env.local.sample` in the repository root.

### Manual Setup (without Docker)

1. Clone the repository:

   ```bash
   git clone https://github.com/sunnah-com/api.git
   cd api
   ```

2. Create and activate a virtual environment:

   ```bash
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install production dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Install development dependencies (for testing and linting):

   ```bash
   pip install -r requirements-dev.txt
   ```

5. Set the Flask environment variables:

   ```bash
   export FLASK_ENV=development FLASK_APP=main.py
   ```

6. Run the development server:

   ```bash
   flask run --host=0.0.0.0
   ```

   Visit [http://localhost:5000](http://localhost:5000) to verify the API is running, or test with:

   ```bash
   curl http://localhost:5000
   ```

### Docker Setup (full environment with MySQL)

The repository includes a `docker-compose.yml` that starts the API together with a MySQL instance loaded with a sample dataset:

```bash
docker compose up
```

Useful options:

- `--build` — re-build the Docker image before starting
- `-d` — run in detached mode

For production, use `docker-compose.prod.yml` instead.

---

## 3. Exact Verification Commands Before Submitting a PR

Before opening a pull request, run the following checks locally to ensure your changes pass the same validations used in CI.

### Linting (Ruff)

The project uses [Ruff](https://github.com/astral-sh/ruff) with the configuration in `pyproject.toml` (target Python 3.10, line length 160, excluding `db` and `venv`):

```bash
ruff check .
```

If you need to auto-fix correctable issues:

```bash
ruff check --fix .
```

### Formatting (Ruff Format)

```bash
ruff format --check .
```

To auto-format:

```bash
ruff format .
```

### Tests

The project uses [pytest](https://docs.pytest.org/) with configuration in `pyproject.toml` (`testpaths = ["tests"]`, `pythonpath = ["."]`).

Run the full test suite:

```bash
pytest
```

Run a specific test file:

```bash
pytest tests/test_api.py
pytest tests/test_hadith_number.py
pytest tests/test_text_transform.py
```

Run a specific test:

```bash
pytest tests/test_api.py::test_name
```

### CI Workflows

The repository runs the following GitHub Actions workflows on changes:

- `.github/workflows/checks.yml` — general checks (lint, test, etc.)
- `.github/workflows/docker-publish.yml` — Docker image publishing
- `.github/workflows/spec-check.yml` — API specification validation

Ensure your changes pass locally before pushing, as these workflows will run on your pull request.

---

## 4. Branch Naming, Commit & Pull Request Process

### Branch Naming

Create a descriptive branch from `master` for each feature or fix. Recommended patterns:

- `feature/short-description`
- `fix/short-description`
- `docs/short-description`

Example:

```bash
git checkout -b feature/add-new-endpoint
```

### Commit Guidelines

- Write clear, concise commit messages in the imperative mood.
- Reference any related issue number when applicable.
- Keep commits focused on a single logical change.

Example:

```bash
git commit -m "Add validation for hadith number query parameters"
```

### Pull Request Process

1. Push your branch to your fork of `sunnah-com/api`.
2. Open a pull request against the `master` branch of `sunnah-com/api`.
3. Provide a clear description of the changes, including:
   - What was changed and why
   - How to test the changes
   - Any related issue numbers
4. Ensure all verification commands from Section 3 pass.
5. A maintainer from [@sunnah-com](https://github.com/sunnah-com) will review your PR, request changes if needed, and merge it once approved.

All contributions are subject to review by the repository maintainers. Please be patient during the review process.

---

## 5. Security Vulnerability Reporting & Code of Conduct

### Security Vulnerability Reporting

If you discover a security vulnerability, **do not** open a public issue or pull request. Instead, please contact the maintainers directly through the repository's security advisories or via the contact information available on the [sunnah-com](https://github.com/sunnah-com) organization profile.

### Code of Conduct

By participating in this project, you agree to interact respectfully with maintainers and other contributors. Harassment, discrimination, or abusive behavior will not be tolerated. Maintainers reserve the right to remove comments, issues, or pull requests that violate these expectations.

---

## Additional Resources

- **API Specification:** `spec.v1.yml`
- **Validation Script:** `scripts/validate_spec.py`
- **Sample Database:** `db/00-samplegitdb.sql`
- **Production uWSGI Config:** `uwsgi.ini`

Thank you for contributing to sunnah-com/api!
