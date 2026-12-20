# ATLAS web deployment and runtime configuration

The CARTO map key is production runtime configuration. It must not be stored
in Git, copied into the source checkout, or managed by a source mirror.

On W0WCSRV, keep it in the root-owned file:

```text
/etc/atlas/atlas-web.env
```

The file should contain only the required environment assignment, have mode
`0600`, and be readable by the `codex` service account. The web build/runtime
loads the conventional `/opt/atlas/web/.env.local` path, so keep that path as a
symlink to the protected file; the deployment wrapper already excludes the
`.env.local` path from source deletion. Do not print the file or its value in
deployment logs.

Before deploying, preserve this file and validate only that the variable is
present and non-empty. A source sync must never delete `/etc/atlas/atlas-web.env`
or any other runtime secret. After changing the web bundle, rebuild with the
runtime environment available and restart `atlas-web.service`; a successful
source sync or HTTP 200 from an old process is not sufficient evidence that the
new panel is live.

## Required build guard

Do not run `npm run build` from the source checkout unless the protected runtime
environment has first been loaded. The source checkout intentionally does not
contain `.env.local`; building there without the protected environment produces
a client bundle with no Carto key even though `/etc/atlas/atlas-web.env` still
exists.

From the repository root, use the guarded wrapper:

```bash
deploy/build-web-with-runtime-env.sh
```

It reads `/etc/atlas/atlas-web.env` into the build process only, creates the
Vite-prefixed client variable in memory, fails closed when
`NEXT_PUBLIC_CARTO_API_KEY` is absent, and never copies or prints the key.
The map consumes the compile-time Vite variable; a runtime `process.env` lookup
is not sufficient for the client bundle. Deploy only the resulting `web/dist`
directory after this guard passes. Before
restarting, preserve the current `dist` in `/opt/atlas/rollback/`; after the
restart, verify both the service PID and public routes. Never use a broad source
sync that can delete `.env.local`, `.wrangler`, `.sites-runtime`, or protected
runtime configuration.

Suggested root-only migration from the currently restored temporary location:

```bash
sudo install -o codex -g codex -m 0600 /opt/atlas/web/.env.local /etc/atlas/atlas-web.env
sudo ln -sfn /etc/atlas/atlas-web.env /opt/atlas/web/.env.local
sudo systemctl restart atlas-web.service
sudo systemctl is-active atlas-web.service
```

The migration command must be run on the server and must not be committed.
