---
name: paneputter
description: Tmux 3-column layout management. Protects center column, splits into left/right only. Use when user wants to manage tmux panes or layout.
---

# Paneputter — Tmux Pane Placement

Manages a 3-column tmux layout where the center column is protected.
New panes only go into the left or right columns.

## When to Use

- User asks to reset or set up tmux layout
- User wants to add a pane to the left or right side
- User wants to swap a pane into the center
- User asks about current tmux layout

## Commands

Run these via Bash tool:

### Reset layout

```bash
# Equal-width columns (default)
paneputter reset

# Wide center column (25% / 50% / 25%)
paneputter reset fat-middle
```

Works from any pane configuration. Creates 3 columns, joins extras
into left/right, focuses center.

### Split

```bash
# Add pane to left column
paneputter split left

# Add pane to right column
paneputter split right
```

Splits the tallest pane in the target column. Focus returns to center.

### Swap

```bash
paneputter swap
```

Swaps the active pane with the center pane. Focus stays in center.

### Status

```bash
paneputter status
```

Shows column assignments and ASCII layout diagram.

## Rules

- Never split the center column
- Always return focus to center after any operation
- The center column always has exactly 1 pane
