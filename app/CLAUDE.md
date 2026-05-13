# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

Run from `todo-app-new/app/`:

```bash
npm run dev       # dev server at http://localhost:5173 (port auto-increments if busy)
npm run build     # production build to dist/
npm run preview   # serve the dist/ build locally
npm run lint      # ESLint (flat config, eslint.config.js)
```

No test framework is configured.

## Architecture

All state lives in `App.jsx`. The component tree is flat:

```
App
├── TodoInput      — controlled input + validation
├── EmptyState     — shown only when todos.length === 0
└── TodoCard × N   — each todo item with drag-and-drop
```

**State shape:** `todos` is an array of `{ id: string, text: string, completed: boolean }`. It is loaded from and saved to `localStorage` on every change via `useEffect`.

**Data flow:** App owns `addTodo`, `toggleTodo`, `deleteTodo`, `reorderTodos` and passes them down as props. No context or external state library.

## Styling

All CSS variables (colors, radii, shadows, transition) are defined as tokens in `src/index.css` under `:root`. Component styles live in `src/App.css`. BEM naming is used throughout (`todo-card`, `todo-card--done`, `todo-card__text`).

Key tokens:
- Primary action: `--color-primary` (#4A90E2)
- Danger action: `--color-danger` (#FC8181)
- Card backgrounds: `--color-card-default` (white) / `--color-card-done` (#F7FAFC)
- Transition: `--transition` (0.15s ease)

Font: Noto Sans KR loaded via Google Fonts in `index.css`.

## Drag-and-Drop

Implemented with the HTML5 Drag API directly in `TodoCard.jsx` — no library. `index` and `onReorder` are passed from App. The dragged card index is passed via `dataTransfer.setData`. `requestAnimationFrame` is used in `onDragStart` so the browser captures the ghost image before React applies the `--dragging` opacity class.
