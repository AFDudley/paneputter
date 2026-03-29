"""Tmux pane placement policy for a 3-column layout.

The center column is protected. New panes split into the left or
right column only.

Usage:
    paneputter reset                # arrange into 3 equal columns
    paneputter reset fat-middle     # 25% / 50% / 25% columns
    paneputter swap                 # swap active pane with center
    paneputter split left           # add a pane to the left column
    paneputter split right          # add a pane to the right column
    paneputter status               # show current layout with ASCII diagram
    paneputter install              # install claude code skill to ~/.claude/skills/
"""

import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Pane:
    id: str
    left: int
    width: int
    top: int
    height: int

    @property
    def right_edge(self) -> int:
        return self.left + self.width

    @property
    def bottom(self) -> int:
        return self.top + self.height


def _run_tmux(*args: str) -> str:
    result = subprocess.run(
        ["tmux", *args],
        capture_output=True,
        text=True,
        check=True,
    )
    return result.stdout.strip()


def _list_panes() -> list[Pane]:
    raw = _run_tmux(
        "list-panes",
        "-F",
        "#{pane_id} #{pane_left} #{pane_width} #{pane_top} #{pane_height}",
    )
    panes = []
    for line in raw.splitlines():
        parts = line.split()
        panes.append(Pane(
            id=parts[0],
            left=int(parts[1]),
            width=int(parts[2]),
            top=int(parts[3]),
            height=int(parts[4]),
        ))
    return panes


def _window_width(panes: list[Pane]) -> int:
    return max(p.right_edge for p in panes)


def _find_columns_and_spans(
    panes: list[Pane],
) -> tuple[list[list[Pane]], list[Pane]]:
    """Return (columns, spanning_panes).

    Columns are groups of panes sharing the same left x-offset.
    Spanning panes are full-width panes that don't belong to any
    column.
    """
    win_w = _window_width(panes)

    col_lefts: set[int] = set()
    for p in panes:
        if p.width < win_w:
            col_lefts.add(p.left)

    sorted_lefts = sorted(col_lefts)

    columns: dict[int, list[Pane]] = {x: [] for x in sorted_lefts}
    spanning: list[Pane] = []
    for p in panes:
        if p.width >= win_w:
            spanning.append(p)
        elif p.left in columns:
            columns[p.left].append(p)

    result = []
    for x in sorted_lefts:
        col = sorted(columns[x], key=lambda p: p.top)
        if col:
            result.append(col)

    return result, spanning


def _render_ascii(
    columns: list[list[Pane]],
    spanning: list[Pane],
    win_width: int,
) -> str:
    """Render a proportional ASCII diagram of the layout."""
    display_width = 60
    scale = display_width / win_width

    def scaled_w(pane: Pane) -> int:
        return max(1, int(pane.width * scale))

    lines: list[str] = []

    lines.append("+" + "-" * display_width + "+")

    for sp in sorted(spanning, key=lambda p: p.top):
        label = f" {sp.id} (SPAN, h={sp.height}) "
        row = f"|{label:^{display_width}}|"
        lines.append(row)
        lines.append("+" + "-" * display_width + "+")

    if not columns:
        lines.append("|" + " " * display_width + "|")
        lines.append("+" + "-" * display_width + "+")
        return "\n".join(lines)

    max_rows = max(len(col) for col in columns)

    for row_idx in range(max_rows):
        segments: list[str] = []
        for col_idx, col in enumerate(columns):
            col_w = scaled_w(col[0])

            if row_idx < len(col):
                pane = col[row_idx]
                if len(columns) >= 3 and 0 < col_idx < len(columns) - 1:
                    role = "C"
                elif col_idx == 0:
                    role = "L"
                else:
                    role = "R"
                label = f"{pane.id}({role})"
            else:
                label = ""

            segments.append(f"{label:^{col_w}}")

        row_str = "|".join(segments)
        inner = f"|{row_str}"
        needed = display_width + 1 - len(inner)
        if needed > 0:
            inner += " " * needed
        inner += "|"
        lines.append(inner)

    border_parts: list[str] = []
    for col in columns:
        col_w = scaled_w(col[0])
        border_parts.append("-" * col_w)
    border = "+".join(border_parts)
    needed = display_width - len(border)
    if needed > 0:
        border += "-" * needed
    lines.append("+" + border + "+")

    return "\n".join(lines)


def _resize_columns(style: str = "even") -> None:
    """Resize columns and focus center.

    Styles:
      even:       equal width columns (33% / 33% / 33%)
      fat-middle: center gets 50%, sides split the rest (25% / 50% / 25%)
    """
    panes = _list_panes()
    columns, _ = _find_columns_and_spans(panes)

    if len(columns) < 3:
        return

    win_w = _window_width(panes)
    usable = win_w - (len(columns) - 1)

    if style == "fat-middle":
        center_w = usable // 2
        side_w = (usable - center_w) // 2
    else:
        # even — each column gets equal width.
        side_w = usable // len(columns)
        center_w = side_w

    _run_tmux("resize-pane", "-t", columns[0][0].id, "-x", str(side_w))
    _run_tmux("resize-pane", "-t", columns[1][0].id, "-x", str(center_w))

    # Focus center.
    _run_tmux("select-pane", "-t", columns[1][0].id)


def cmd_reset(style: str = "even") -> None:
    """Arrange current panes into a 3-column layout.

    Works from any configuration:
    - 1 pane:  create 2 more
    - 2 panes: create 1 more
    - 3 panes: rearrange
    - 4+ panes: flatten, then join extras into left/right columns

    Center column is always 1 pane. Focus goes to center.
    Style 'even' = equal widths, 'fat-middle' = 50% center.
    """
    panes = _list_panes()
    n = len(panes)

    # Get to at least 3 panes.
    for _ in range(max(0, 3 - n)):
        _run_tmux("split-window", "-h")

    if n <= 3:
        _run_tmux("select-layout", "even-horizontal")
        _resize_columns(style)
        print(f"3-column layout applied (style={style})")
        cmd_status()
        return

    # 4+ panes: first flatten to all side-by-side.
    _run_tmux("select-layout", "even-horizontal")

    # Re-read positions after layout change.
    panes = _list_panes()
    panes_by_left = sorted(panes, key=lambda p: p.left)

    # Center pane is the middle one. Extras go left and right.
    extras = n - 3
    left_extra = (extras + 1) // 2  # left gets one more if odd
    right_extra = extras - left_extra

    left_count = 1 + left_extra      # base pane + extras

    # Join left extras under the first pane (stack vertically).
    left_base = panes_by_left[0]
    for i in range(1, left_count):
        _run_tmux("join-pane", "-v", "-t", left_base.id, "-s", panes_by_left[i].id)

    # Join right extras under the last base pane.
    right_base_idx = left_count + 1  # first right pane
    if right_extra > 0:
        right_base = panes_by_left[right_base_idx]
        for i in range(right_base_idx + 1, n):
            _run_tmux("join-pane", "-v", "-t", right_base.id, "-s", panes_by_left[i].id)

    _resize_columns(style)
    print(f"3-column layout applied ({n} panes: {left_count}L / 1C / {1 + right_extra}R, style={style})")
    cmd_status()


def _active_pane_id() -> str:
    return _run_tmux("display-message", "-p", "#{pane_id}")


def cmd_swap() -> None:
    """Swap the active pane with the center pane."""
    panes = _list_panes()
    columns, _ = _find_columns_and_spans(panes)

    if len(columns) < 3:
        print(
            "error: expected 3+ columns. Run 'paneputter reset' first.",
            file=sys.stderr,
        )
        sys.exit(1)

    center_pane = columns[1][0]
    active_id = _active_pane_id()

    if active_id == center_pane.id:
        print("already in center")
        return

    _run_tmux("swap-pane", "-s", active_id, "-t", center_pane.id)
    _run_tmux("select-pane", "-t", active_id)
    print(f"swapped {active_id} <-> {center_pane.id}")


def cmd_split(side: str) -> None:
    """Split the tallest pane in the left or right column."""
    panes = _list_panes()
    columns, _ = _find_columns_and_spans(panes)

    if len(columns) < 3:
        print(
            f"error: expected 3+ columns, found {len(columns)}. "
            f"Run 'paneputter reset' first.",
            file=sys.stderr,
        )
        sys.exit(1)

    if side == "left":
        target_panes = columns[0]
    elif side == "right":
        target_panes = columns[-1]
    else:
        print(f"error: side must be 'left' or 'right', got '{side}'", file=sys.stderr)
        sys.exit(1)

    target = max(target_panes, key=lambda p: p.height)
    _run_tmux("split-window", "-v", "-t", target.id)

    # Return focus to center.
    _run_tmux("select-pane", "-t", columns[1][0].id)
    print(f"split {side} column (pane {target.id})")


def cmd_status() -> None:
    """Print column layout and ASCII diagram."""
    panes = _list_panes()
    columns, spanning = _find_columns_and_spans(panes)
    win_w = _window_width(panes)

    total_col_panes = sum(len(c) for c in columns)
    print(f"{len(columns)} columns, {total_col_panes} column panes, "
          f"{len(spanning)} spanning")
    print()

    for i, col in enumerate(columns):
        if len(columns) >= 3:
            if i == 0:
                role = "LEFT"
            elif i == len(columns) - 1:
                role = "RIGHT"
            else:
                role = "CENTER"
        else:
            role = f"COL-{i}"
        ids = ", ".join(p.id for p in col)
        print(f"  {role}: {len(col)} pane(s) [{ids}]")

    for sp in spanning:
        print(f"  SPAN: {sp.id} (full-width, h={sp.height})")

    print()
    print(_render_ascii(columns, spanning, win_w))


def cmd_install() -> None:
    """Install the paneputter skill to ~/.claude/skills/."""
    # Find the skill source relative to this package.
    pkg_root = Path(__file__).resolve().parent.parent.parent
    src = pkg_root / "skill"

    if not src.exists():
        print(f"error: skill source not found at {src}", file=sys.stderr)
        sys.exit(1)

    dest = Path.home() / ".claude" / "skills" / "paneputter"

    if dest.exists():
        shutil.rmtree(dest)

    shutil.copytree(src, dest)
    print(f"skill installed to {dest}")


def main() -> None:
    args = sys.argv[1:]

    if not args:
        print(__doc__)
        sys.exit(0)

    cmd = args[0]

    if cmd == "reset":
        style = args[1] if len(args) > 1 else "even"
        if style not in ("even", "fat-middle"):
            print(f"error: unknown style '{style}' (use 'even' or 'fat-middle')", file=sys.stderr)
            sys.exit(1)
        cmd_reset(style)
    elif cmd == "swap":
        cmd_swap()
    elif cmd == "split":
        if len(args) < 2:
            print("error: split requires 'left' or 'right'", file=sys.stderr)
            sys.exit(1)
        cmd_split(args[1])
    elif cmd == "status":
        cmd_status()
    elif cmd == "install":
        cmd_install()
    else:
        print(f"error: unknown command '{cmd}'", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
