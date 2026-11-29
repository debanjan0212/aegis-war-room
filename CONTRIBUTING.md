# How to work on Aegis

## Branches

`main` is the only long-lived branch. The same rules hold in every repository in the family; see [`docs/ROADMAP.md`](docs/ROADMAP.md).

- `main` holds the latest working code. It always passes CI. Releases are tags on it.
- Every change is a short-lived branch from `main` and a pull request back into `main`. Nobody pushes to `main` directly.

## A normal change

```bash
git checkout main && git pull
git checkout -b feature/short-name

# ... make the change ...

make check                      # lint, tests, the code scan and the security drill. The same things CI runs
git push -u origin feature/short-name
```

Open a pull request **into `main`**. It needs the `ci` and `security` checks green. Once there is a second maintainer it also needs one approval from someone other than the author. Changes to `config/policy.yaml`, `aegis/security/` or `.github/` need the owner's approval.

## A release

Tag the commit on `main` that you are releasing:

```bash
git checkout main && git pull
git tag v0.2.0 && git push origin v0.2.0
```

## An urgent fix to what is live

The same as a normal change: branch `fix/short-name` from `main`, open a pull request into `main`, then tag the patch version.

## What every change must keep true

1. Nothing in the outside world changes without a human go, tied to the exact plan.
2. Agents choose actions from `config/policy.yaml`. They never write their own commands.
3. The defender uses rules, never an AI model.
4. A new agent has a `PROMPT`, an `offline()` fallback and a test.
5. A new way to attack the system gets a line in `aegis/security/drill.py`.
6. No secrets, no personal voice recordings, no client data in this repository.
