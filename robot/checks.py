"""Когда собранную часть нельзя публиковать без человека. Функции возвращают причину или None."""

KEPT_SHARE = 0.95
CHANGED_SHARE = 0.10
MAX_NEW_TITLES = 5_000
LIST_KEPT_SHARE = 0.80
LIST_CHANGED_SHARE = 1 / 3


def _members(group):
    return frozenset(group[::2])


def franchises(old, new):
    if not new:
        return "пусто"
    if not old:
        return None
    if len(new) < len(old) * KEPT_SHARE:
        return f"групп стало {len(new)} вместо {len(old)}"
    before, after = (set().union(*map(_members, groups)) for groups in (old, new))
    if len(after) < len(before) * KEPT_SHARE:
        return f"тайтлов стало {len(after)} вместо {len(before)}"
    was, now = ({_members(g) for g in groups} for groups in (old, new))
    if len(was - now) > len(old) * CHANGED_SHARE:
        return f"изменилось групп: {len(was - now)} из {len(old)}"
    if len(now - was) > len(old) * CHANGED_SHARE:
        return f"новых и изменившихся групп сразу {len(now - was)}, а было всего {len(old)}"
    return None


def titles(old, new, base=()):
    """base — что уже вошло в само приложение: таким в добавке делать больше нечего."""
    was, now = (sum(tconst not in base for kind in ("movies", "series") for tconst in part[kind][::4]) if part else 0
                for part in (old, new))
    if now < was:
        return f"тайтлов стало меньше: {now} вместо {was}"
    if now - was > MAX_NEW_TITLES:
        return f"прибавилось сразу {now - was} тайтлов"
    return None


def lists(old, new):
    for name, before in (old or {}).items():
        after = new.get(name, [])
        if len(after) < len(before) * LIST_KEPT_SHARE:
            return f"{name}: стало {len(after)} вместо {len(before)}"
        fresh = len(set(after) - set(before))
        if fresh > len(after) * LIST_CHANGED_SHARE:
            return f"{name}: сменилось {fresh} из {len(after)}"
    return None
