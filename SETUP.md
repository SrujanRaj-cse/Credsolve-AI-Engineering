# Setup and configuration

1. Install Python 3.10 or newer. No external Python or JavaScript packages are needed.
2. From the project folder, start the application:

   ```bash
   python3 app.py
   ```

3. Visit `http://127.0.0.1:8000`.
4. Optional Groq setup:

   ```bash
   export GROQ_API_KEY='your-groq-api-key'
   export GROQ_MODEL='openai/gpt-oss-120b'
   python3 app.py
   ```

   The API key is read at runtime and must not be committed. The default model is `openai/gpt-oss-120b`; it can be changed using `GROQ_MODEL`. Provider calls use a 12-second timeout; invalid responses or failures fall back to local policy.
5. Optional configuration: `RESOLVEDESK_DB` (SQLite file path), `HOST` (default `127.0.0.1`), `PORT` (default `8000`), and `LOG_LEVEL` (default `INFO`).
6. To validate code and workflow behavior:

   ```bash
   python3 -m unittest discover -s tests -v
   python3 -m evaluation
   node --check static/app.js
   ```

SQLite initializes and seeds three sample knowledge records on first start. Keep the DB file private; it contains internal case text. There is no authentication server in this demo: role selection is a demonstration RBAC boundary, not an identity provider. Deploy behind authenticated middleware and TLS before using real organizational data.
