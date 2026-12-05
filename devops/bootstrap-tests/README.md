# Bootstrap regression tests

Common tests are maintained once in `pub.gov.Algites/devops/build/modustro/bootstrap-tests/shared`.
The Python runner executes them against this checkout and then runs the repository-specific tests in this directory.
From the repository root, with the governance checkout alongside it:

```sh
python3 ../pub.gov.Algites/devops/build/modustro/bootstrap-tests/run-bootstrap-tests.py --repo . -- -q
```

Running `pytest devops/bootstrap-tests` directly runs only repository-specific tests.
The governance checkout is a test dependency, not a requirement for running the bootstrap itself.
Product tests belong to their owning artifacts. Descriptor validation belongs to the Modustro Builder loader.
