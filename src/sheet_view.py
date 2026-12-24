"""Draws a training block: weeks side by side, days below each other, like the coach's sheet."""

from html import escape

from src.training_sheet import Entry, cell_ref, parse


def _number(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except (ValueError, AttributeError):
        return None


def difference(entry: Entry) -> str:
    """'2.5 kg under plan', or empty when the set went as planned or is not done."""
    planned, actual = _number(entry.values.get("weight", "")), _number(entry.values.get("actual", ""))
    if planned is None or actual is None or planned == actual:
        return ""
    return f"{abs(actual - planned):g} kg {'under' if actual < planned else 'over'} plan"


def _cell(entry: Entry | None, used: set[str]) -> str:
    if entry is None:
        return '<td class="set none">–</td>'
    v = {k: escape(x) for k, x in entry.values.items()}
    is_used = entry.ref in used
    done = v.get("actual")
    main = f'<b>{done or v.get("weight", "–")}</b> <span class="unit">{"kg" if done else "kg planned"}</span>'
    details = [f"RPE {v['rpe']}" if v.get("rpe") else "", difference(entry)]
    classes = "set" + (" used" if is_used else "") + ("" if done else " open")
    return (
        f'<td class="{classes}" id="cell-{entry.ref}" tabindex="-1">'
        f'<div class="ref">{entry.ref}{" used in the answer" if is_used else ""}</div>'
        f'<div class="load">{main}</div>'
        f'<div class="more">{", ".join(d for d in details if d)}</div>'
        + (f'<div class="note">{v["note"]}</div>' if v.get("note") else "")
        + "</td>"
    )


def block_html(title: str, grid: list[list[str]], used: set[str] = frozenset()) -> str:
    """The block as a table. `used` has the references of the cells behind the last answer."""
    entries = parse(grid)
    if not entries:
        return _raw_html(title, grid, used)
    weeks = sorted({e.week for e in entries}, key=lambda w: int(w or 0))
    lines: dict[tuple[str, str, int], dict[str, Entry]] = {}
    for e in entries:
        lines.setdefault((e.day, e.exercise, e.row), {})[e.week] = e

    html = [f'<table class="block"><caption>Training block {escape(title)}</caption><thead><tr><th>Exercise</th>']
    html += [f'<th scope="col">Week {escape(w)}</th>' for w in weeks]
    html.append("</tr></thead>")
    day = None
    for (this_day, exercise, _), by_week in lines.items():
        if this_day != day:
            html.append("</tbody>" if day is not None else "")
            html.append(f'<tbody><tr class="day"><th scope="rowgroup" colspan="{len(weeks) + 1}">{escape(this_day)}</th></tr>')
            day = this_day
        first = next(iter(by_week.values())).values
        volume = " × ".join(x for x in (first.get("sets"), first.get("reps")) if x)
        html.append(f'<tr><th scope="row">{escape(exercise)}<span>{escape(volume)}</span></th>')
        html += [_cell(by_week.get(w), used) for w in weeks]
        html.append("</tr>")
    return "".join(html) + "</tbody></table>"


def _raw_html(title: str, grid: list[list[str]], used: set[str]) -> str:
    """A sheet with another layout, shown as it is."""
    rows = [(r, row) for r, row in enumerate(grid, 1) if any(c.strip() for c in row)][:60]
    html = [f'<table class="raw"><caption>Training block {escape(title)}</caption><tbody>']
    for r, row in rows:
        ref = cell_ref(r, 1)
        cells = "".join(f"<td>{escape(c)}</td>" for c in row)
        html.append(f'<tr id="cell-{ref}" tabindex="-1" class="{"used" if ref in used else ""}"><th>{r}</th>{cells}</tr>')
    return "".join(html) + "</tbody></table>"
