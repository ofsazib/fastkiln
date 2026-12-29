# Contributing to fastkiln

Thanks for taking the time. Bug reports, ideas, questions and pull requests are all welcome, and
feedback from trying fastkiln on a real project is the most useful thing you can send.

## Ways to help

- **Report a bug.** Open an issue with the command you ran, the options you chose and what
  happened. If a generated project fails its own `make check`, that is always a bug here.
- **Suggest something.** Open an issue describing the problem you want solved before the solution.
- **Try the agent project type.** It is experimental and has not been run against a live model
  provider. A report of how it behaves with a real key is very welcome.
- **Send a pull request.** See below.

## Before you write code

For anything larger than a small fix, open an issue first so the approach can be agreed before you
spend time on it. Small fixes (typos, a failing case, a clear bug) can go straight to a pull request.

## Setup

You need Python 3.12+, [uv](https://docs.astral.sh/uv/) and Docker.

```bash
git clone https://github.com/<your-username>/fastkiln && cd fastkiln
```

```bash
uv sync
```

## Checks

| Command | Runs |
|---|---|
| `uv run pytest` | The fast tests of the generators (under a minute) |
| `uv run pytest -m e2e` | End to end: generates projects, runs their `make check`, drives their migrations. Needs Docker; takes a few minutes |
| `uv run ruff check . && uv run ruff format --check .` | Lint and formatting |

CI runs all of these on every pull request, on Python 3.12, 3.13 and 3.14.

## Where things live

- `src/fastkiln/` is the command line and the generators.
- `src/fastkiln/templates/project/` is a [Copier](https://copier.readthedocs.io) template for
  `fastkiln new`.
- `src/fastkiln/templates/` otherwise (`module/`, `service/`, `agent/`, `users/`, `resource/`,
  `example/`, `migrations/`, `pieces/`) is plain Jinja for the `add` commands.
- `tests/test_layouts.py` holds the end-to-end cases.

## What a good pull request looks like

- One change per pull request, on a branch from `main` in your fork.
- A test that fails without the change. A change to a template comes with an end-to-end case that
  generates a project using it.
- Generated code keeps the project's rules: layers, module boundaries, services that never commit.
  The README's Architecture section describes them.
- A line in `CHANGELOG.md` under the next version if a user would notice the change.
- A commit message that says what changed and why, in plain words.

## Review and releases

`main` is protected. Pull requests are reviewed and merged by the maintainer
([@ofsazib](https://github.com/ofsazib)), who also cuts the releases. Expect a first reply within
a few days; say so on the pull request if it has gone quiet.

## Security

Please do not open a public issue for a security problem in fastkiln or in the code it generates.
Report it privately through
[GitHub's security advisories](https://github.com/ofsazib/fastkiln/security/advisories/new).

## License

By contributing you agree that your contribution is licensed under the [MIT License](LICENSE).
