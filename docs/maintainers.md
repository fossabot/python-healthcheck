# Maintainer guide

## Repository setup

1. Use `main` as the default branch. Enable Actions, Dependabot version updates
   and code scanning. The CodeQL workflow supplies advanced setup for Python
   and Actions. Avoid running GitHub's default CodeQL setup alongside it.
2. Enable GitHub Actions to create pull requests. Release Please reads
   Conventional Commits and prepares a version and changelog PR. If branch
   rules require PR checks, use a GitHub App token for Release Please or
   trigger checks manually when GitHub suppresses events from `GITHUB_TOKEN`.
3. Create the `pypi` GitHub environment and restrict deployments to `main`.
   Configure a [PyPI pending trusted publisher](https://pypi.org/manage/account/publishing/)
   for `python-healthcheck`, owner `wangsha`, repository `python-healthcheck`,
   workflow `publish.yml` and environment `pypi`. No PyPI token is needed.
4. Keep `id-token: write` on the CI coverage job for Codecov OIDC authentication.
   No Codecov secret is needed. OpenSSF Scorecard
   uploads SARIF to GitHub and publishes public scores for this public project.

## License scanning

Store a push-only [FOSSA token](https://docs.fossa.com/docs/integrations/github-actions)
as the repository Actions secret `FOSSA_API_KEY`. Run **FOSSA license scan**
on `main` after adding the secret. Subsequent pushes to `main` analyze the
locked dependencies and check FOSSA policies. Without the secret, the workflow
fails before analysis on both pushes and manual runs.

## Releases

Use `docs:` or `docs(scope):` for documentation-only changes. Release Please
uses commit types, so a `fix:` commit that edits only Markdown still triggers
a patch release. Ordinary `docs:` commits neither trigger a release nor appear
in release notes.

Review the release PR, including the version in `pyproject.toml` and `uv.lock`.
After merge, Release Please tags the commit and creates a GitHub release.
The same workflow tests and builds the tagged revision before the isolated
PyPI job requests a short-lived OIDC credential. The manual workflow publishes
the current version on `main`. Use it only for an unpublished version.
Verify the GitHub release and PyPI artifacts before announcing a release.

## Local checks

```sh
uv sync --locked --extra all --group tooling
uv run --no-sync python -m pytest --cov --cov-report=term-missing
uv build
```

Coverage measures executable Python statements across the library. The CI
threshold is 100%. Browser JavaScript, external services and GitHub-hosted
workflows require separate validation.

## Local hooks

Install hooks with `uv sync --locked --extra all --group tooling`, then run `uv run --no-sync pre-commit install`
once per checkout. Run `uv run --no-sync pre-commit run --all-files` for a
full check. The hooks use the locked Ruff version in an isolated environment.
Review any automatic changes and stage them before retrying the commit.

## SonarQube Cloud

Import the repository into SonarQube Cloud. Select CI analysis and disable
automatic analysis for this project to avoid duplicate reports. In GitHub
Actions settings, add the repository variables `SONAR_ORGANIZATION` and
`SONAR_PROJECT_KEY` using the values from the project setup page. Add
`SONAR_TOKEN` as an Actions secret before setting the variables.

The coverage job checks out full history and imports `coverage.xml`.
Analysis runs on main pushes and same-repository pull requests. Fork and
Dependabot pull requests skip this step. No token belongs in the repository.

## Contributor recognition

Update the contributor list from the project root. Replace `USERNAME`
with the GitHub handle and choose the relevant contribution types.

```sh
npx --yes @all-contributors/cli@7.2.2 add USERNAME code,doc
npx --yes @all-contributors/cli@7.2.2 generate
```

Review and stage both `.all-contributorsrc` and `README.md`. Automatic commits
are disabled. The optional All Contributors GitHub App can also open
recognition PRs once it has been installed on the repository.
