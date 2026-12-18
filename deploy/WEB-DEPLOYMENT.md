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

Suggested root-only migration from the currently restored temporary location:

```bash
sudo install -o codex -g codex -m 0600 /opt/atlas/web/.env.local /etc/atlas/atlas-web.env
sudo ln -sfn /etc/atlas/atlas-web.env /opt/atlas/web/.env.local
sudo systemctl restart atlas-web.service
sudo systemctl is-active atlas-web.service
```

The migration command must be run on the server and must not be committed.
