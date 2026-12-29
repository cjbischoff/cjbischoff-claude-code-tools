# assets/

Static files the review server serves. The server allows only these file names. No inline script,
no CDN, no network request outside `127.0.0.1`.

| File | Purpose |
|------|---------|
| `index.html` | Page shell. Loads `app.css` and `app.js` from the same origin |
| `app.css` | Layout for the Content, Map, and Progress views |
| `app.js` | Builds the DOM from the server's block tree with `createElement` and text nodes only, captures selections, and saves on every change |
