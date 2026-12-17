# Contributing

Use Python 3.9+ and the standard library. No installation is needed for development.

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m netpulse.cli --help
PYTHONPATH=src python3 -m netpulse.cli check dns://127.0.0.1
```

Keep changes focused and compatible with Python 3.9–3.13. Add regression tests for bug fixes. Use loopback servers on ephemeral ports or mocks; tests must not depend on public DNS, internet access or wall-clock dates. Close all sockets and stop server threads.

For user-visible changes, update both READMEs and the changelog. In a pull request, explain the behavior change and list the tests run. Remove private hostnames, tokens and query strings from shared reports.
