# Web frontend

React application: `agentic-seek-front/`.

From that directory:

```sh
npm ci
npm start
npm test -- --watchAll=false
npm run build
```

Development requests are proxied to `127.0.0.1:7777`. For a production build served by FastAPI, run `./start_web.ps1` from the repository root.

See [the Web guide](../docs/WEB_GUIDE.md) and [repository layout](../docs/PROJECT_STRUCTURE.md).
