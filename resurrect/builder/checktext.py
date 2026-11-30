from __future__ import annotations
# The text the check command prints for a valid Recipe (recipe.Recipe).
# Kept apart from recipe.py so that each file stays under 500 lines.
import shlex


def check_text(recipe) -> str:
    """The text the ``check`` command prints for a valid Recipe.

    Build steps are shown with shlex.join and their placeholders unreplaced.
    """
    lines = [
        f"Recipe {recipe.id} is valid.",
        f"  Source: {recipe.source}",
        f"  Commit: {recipe.commit}",
        f"  Licence: {recipe.licence.spdx} ({recipe.licence.file})",
        f"  Package version: {recipe.package_version}",
        f"  Filter: {recipe.upstream_program}, installed as {recipe.installed_filter}",
        "  Build steps:",
    ]
    for i, step in enumerate(recipe.build, start=1):
        lines.append(f"    {i}. {shlex.join(step)}")
    lines.append("  Settings files: " + _ppds_text(recipe.ppds))
    if recipe.exclude_rules:
        lines.append("  Exclude rules:")
        for rule in recipe.exclude_rules:
            flag = "printer" if rule.printer else "not a printer"
            lines.append(f"    - {rule.kind} {_rule_subject(rule)} ({flag}): {rule.reason}")
    else:
        lines.append("  Exclude rules: none")
    if recipe.maker_fixes:
        lines.append("  Maker fixes:")
        for fix in recipe.maker_fixes:
            lines.append(f"    - {fix.source_file}: {fix.manufacturer}, "
                         f"{fix.model_name}: {fix.reason}")
    else:
        lines.append("  Maker fixes: none")
    if recipe.hand_written:
        names = ", ".join(item.path for item in recipe.hand_written)
    else:
        names = "none"
    lines.append(f"  Hand-written settings files: {names}")
    return "\n".join(lines) + "\n"


def _ppds_text(ppds) -> str:
    if ppds.kind == "ppdc":
        return "made by ppdc from " + ", ".join(ppds.drv)
    text = f"{ppds.glob} in the source"
    if ppds.exclude_names:
        text += ", without " + ", ".join(ppds.exclude_names)
    return text


def _rule_subject(rule) -> str:
    if rule.kind == "filter_not":
        return str(rule.program)
    if rule.kind == "model_name_in":
        return ", ".join(rule.names)
    return ", ".join(str(v) for v in rule.values)
