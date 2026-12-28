"""`python -m migrations`: see the package docstring for the commands."""

import argparse
import asyncio

from alembic import command
from alembic.util import CommandError

import migrations
from migrations import close, history, run


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m migrations", description=migrations.__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    upgrade = commands.add_parser("upgrade", help="upgrade every history, or one, to a revision")
    upgrade.add_argument("history", nargs="?")
    upgrade.add_argument("revision", nargs="?", default="head")

    downgrade = commands.add_parser("downgrade", help="downgrade one history to a revision")
    downgrade.add_argument("history")
    downgrade.add_argument("revision")

    revision = commands.add_parser("revision", help="create a revision for one history")
    revision.add_argument("history")
    revision.add_argument("-m", "--message", required=True)
    revision.add_argument("--empty", action="store_true", help="don't autogenerate from the models")

    commands.add_parser("check", help="fail when models and migrations differ")
    commands.add_parser("current", help="show each history's current revision")
    return parser


async def _main(args: argparse.Namespace) -> None:
    try:
        if args.command == "upgrade":
            names = [args.history] if args.history else []
            await run(lambda config: command.upgrade(config, args.revision), *names)
        elif args.command == "downgrade":
            await run(lambda config: command.downgrade(config, args.revision), args.history)
        elif args.command == "revision":
            autogenerate = not args.empty and history(args.history).has_models
            await run(
                lambda config: command.revision(config, message=args.message, autogenerate=autogenerate),
                args.history,
            )
        elif args.command == "check":
            names = [item.name for item in migrations.histories() if item.has_models]
            if names:
                await run(command.check, *names)
        elif args.command == "current":
            await run(lambda config: command.current(config, verbose=False))
    finally:
        await close()


if __name__ == "__main__":
    try:
        asyncio.run(_main(_parser().parse_args()))
    except CommandError as error:  # includes "models and migrations differ" from `check`
        raise SystemExit(f"migrations: {error}") from None
