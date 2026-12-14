# Setup and configuration

1. Install Python 3.10 or newer. No external Python or JavaScript packages are needed.
2. Configure account credentials before starting the application. Passwords must contain at least 12 characters. Do not commit the environment value.

   ```bash
   export RESOLVEDESK_USERS='{"alex":{"name":"Alex Rivera","role":"admin","password":"replace-with-a-long-secret"},"sam":{"name":"Sam Engineer","role":"engineer","password":"another-long-secret"}}'
   ```

   Supported roles are `requester`, `product`, `engineer`, and `admin`. Account passwords are stored as PBKDF2 hashes. With no configured accounts, protected workspace APIs remain inaccessible.
   For local UI testing only, you can opt in to the built-in test accounts instead of configuring users:

   ```bash
   export RESOLVEDESK_DEMO_AUTH=1
   python3 app.py
   ```

   The login page then displays test credentials for all four roles and lets you fill them with one click. This mode creates fixed, publicly visible accounts; keep it disabled in any shared or production environment. Remove the variable and restart to disable it.
3. From the project folder, start the application:

   ```bash
   python3 app.py
   ```

4. Visit `http://127.0.0.1:8000` and sign in. The server uses opaque, server-side sessions in an `HttpOnly`, `SameSite=Strict` cookie with a 12-hour expiry. Set `COOKIE_SECURE=1` when serving over HTTPS. The role picker and trusted identity headers have been removed.
5. Optional Groq setup:

   ```bash
   export GROQ_API_KEY='your-groq-api-key'
   export LLM_MODEL='openai/gpt-oss-120b'
   python3 app.py
   ```

   The key is read at runtime and must not be committed. `GROQ_API_KEY` is accepted; provider swapping uses `LLM_BASE_URL` and `LLM_API_KEY`. The default model is `openai/gpt-oss-120b` (override with `LLM_MODEL`). Provider calls use a 12-second timeout and a four-round tool limit; errors are shown as degraded local operation.
6. Optional configuration: `RESOLVEDESK_DB` (SQLite file path), `HOST` (default `127.0.0.1`), `PORT` (default `8000`), and `LOG_LEVEL` (default `INFO`). To show cost estimates, configure `LLM_INPUT_COST_PER_1M` and `LLM_OUTPUT_COST_PER_1M` using current provider rates. Agent repair copies are confined to `/tmp/resolvedesk-sandboxes`. The separate sandbox API can be run with `python3 sandbox_app/run.py` on loopback port 8765 to inspect its seeded behavior directly.
7. To validate code and workflow behavior:

   ```bash
   python3 -m unittest discover -s tests -v
   python3 -m evaluation
   node --check static/app.js
   ```

SQLite initializes and seeds three sample knowledge records on first start. Keep the DB file private; it contains internal case text. Account and session state is stored in this database.

`evaluation_cases.json` contains 60 labelled inputs. An admin can start an opt-in live classification run from the evaluation screen; it makes 60 provider requests. Without credentials the live run is reported as skipped. Text-only evaluation does not measure root-cause accuracy or executed-action safety.
