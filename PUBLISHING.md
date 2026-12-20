# Release checklist

## GitHub

A normal push runs tests on three Python versions, builds a source archive and wheel, checks distribution metadata and runs the installed CLI. Manually running **Package checks** on main also creates a GitHub release for the version in pyproject.toml. Run that action only once per version. It has no PyPI upload step. Keep source and binary hashes paired with the same build.

## First PyPI publication with GitHub Actions

The [PyPI workflow](https://github.com/AJAY-HIT/siftrows/actions/workflows/publish.yml) is for the first upload of v0.1.0. It checks the wheel and source archive against the SHA-256 hashes of the original release. A push changing this workflow runs verification only.

1. Sign in to a verified PyPI account with two-factor authentication enabled. In [Publishing](https://pypi.org/manage/account/publishing/), add a pending GitHub publisher for project `siftrows`, owner `AJAY-HIT`, repository `siftrows`, workflow `publish.yml` and environment `pypi`. No API token is needed. This gives the workflow continuing permission to publish releases for this project.
2. On GitHub, restrict the `pypi` environment to the main branch. Review the expected release hashes and the latest checks. Run the workflow on main with the publish box unchecked for a dry run.
3. For the actual upload, run it on main with the publish box checked. The final job compares both hashes with the public PyPI listing and installs the version in a new virtual environment.
4. If a job fails after uploading, inspect the PyPI files before any retry. The workflow stops when it finds an existing project. For later versions, review the project owner, update the release filenames and checksums, and replace the first-upload check with a version check.

## Alternative manual publication by the owner

The name **siftrows** is proposed. A GitHub release does not reserve a name on PyPI. Check for conflicts and confirm your right to publish the package before uploading. If the name is unavailable, update the metadata, documentation and links, rebuild, and retest under the new distribution name. Never upload to someone else's project.

1. Create and verify a PyPI account and enable two-factor authentication. Read the [packaging guide](https://packaging.python.org/en/latest/tutorials/packaging-projects/) and [PyPI help](https://pypi.org/help/).
2. Download the .whl and .tar.gz distribution assets plus SHA256SUMS from one release. Put only the wheel and sdist in an empty dist directory and keep SHA256SUMS one level above. The GitHub-generated “Source code” archives are separate from the built distribution.
3. Verify the two hashes using `sha256sum -c SHA256SUMS` on Linux or compare with `Get-FileHash dist/* -Algorithm SHA256` in PowerShell. In a clean environment, install the wheel, run the sample in README.md and run the commands below.

```sh
python -m pip install --upgrade twine
python -m twine check --strict dist/*
```

4. If desired, rehearse on [TestPyPI](https://test.pypi.org/) with separate credentials and `python -m twine upload --repository testpypi dist/*`. When you decide to publish publicly, use `python -m twine upload dist/*` from your own terminal. Supply the appropriate PyPI token through Twine's private prompt or keyring. Do not commit credentials or post them in chat.
5. Verify the project page, install the exact published version from a fresh environment, and update the README with the confirmed installation command. See the [Trusted Publishing documentation](https://docs.pypi.org/trusted-publishers/) for details.

Publishing a package version is a consequential action. Do not upload an unreviewed build or assume that a published filename can be reused.
