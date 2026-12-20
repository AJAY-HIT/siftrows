# Release checklist

## GitHub

A normal push runs tests on three Python versions, builds a source archive and wheel, checks distribution metadata and runs the installed CLI. Manually running **Package checks** on main also creates a GitHub release for the version in pyproject.toml. Run that action only once per version. It has no PyPI upload step. Keep source and binary hashes paired with the same build.

## PyPI release history

[Version 0.1.0](https://pypi.org/project/siftrows/0.1.0/) was published on 20 December 2026 via [GitHub Actions](https://github.com/AJAY-HIT/siftrows/actions/runs/50632640888). The confirmation job matched the PyPI wheel and source archive to the GitHub release by SHA-256, installed the public wheel in a fresh virtual environment and ran the CLI.

## Preparing the next release

The existing [publish.yml](.github/workflows/publish.yml) was designed for the first upload. Its project-name check stops when a project already exists. Rerunning it unchanged will stop at that check.

1. Confirm ownership of the existing PyPI project. The GitHub Trusted Publisher is scoped to owner `AJAY-HIT`, repository `siftrows`, workflow `publish.yml` and environment `pypi`. Only the `main` branch can deploy to this environment. No saved PyPI API token is needed.
2. Choose an unused version. Update the changelog and package metadata, run the tests and create a GitHub release as described above.
3. Review both distributions and their SHA-256 checksums. Update the version, release links, filenames and hashes in the publication workflow. Replace the initial project-name check with a check that the intended version is absent from the existing project. Treat unexpected HTTP responses as errors.
4. Test on main with the publish checkbox cleared. Review the checks before manually triggering the production upload. Keep publishing permissions confined to the upload job.
5. Verify the published hashes and installation. If an upload is interrupted, check the PyPI file list before retrying. Never reuse a previously published filename. Update the README and walkthrough after verification.

See the [PyPI Trusted Publishing documentation](https://docs.pypi.org/trusted-publishers/).
