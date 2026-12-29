# tests/js/

Client logic tests for the review app (`skills/error-discovery/scripts/assets/app.js`). They use
Node's built-in `node:test` runner and need no packages. Node is a dev and CI dependency only.

Run from `plugins/evals-kit/`:

```bash
node --test tests/js/*.test.js
```

| File | Covers |
|------|--------|
| `app.test.js` | Shortcut keys ignored while a text field has focus, token on every POST, no Cmd+S handler, one save per change, no `innerHTML` in the DOM builder |
