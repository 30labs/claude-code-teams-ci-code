"""The workflows' arguments as the recorded runs used them.

Chapter 14 added --max-budget-usd to the review workflows, so the
runs recorded for chapters 8 to 13 came before it. Every workflow
also names a --permission-mode that no run outside chapter 12's
hardened setup passed in claude_args. The tests compare those
records with the arguments without it, and check the mode apart.
Chapter 12's prompt paragraph is likewise only in its hardened
runs; runs/review_step.py's without_guard takes it out.
"""

FLAG = "--max-budget-usd"
MODE = "--permission-mode"


def _without(flag: str, args: list[str]) -> list[str]:
    if flag not in args:
        return args
    i = args.index(flag)
    return args[:i] + args[i + 2 :]


def without_budget(args: list[str]) -> list[str]:
    return _without(FLAG, args)


def without_mode(args: list[str]) -> list[str]:
    return _without(MODE, args)


def mode(args: list[str]) -> str:
    return args[args.index(MODE) + 1]
