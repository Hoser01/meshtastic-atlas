# ATLAS observer application update

The observer application is independent of the Meshtastic TCP MUX. A collector
update replaces only the versioned application under `/opt/atlas-observer` and
restarts `atlas-observer.service`. It does not change the physical collector,
MUX service, `/etc/atlas-observer/observer.env`, or systemd drop-ins.

After this procedure is released, the site operator can run the following
one-shot command. Replace `vX.Y.Z` with the approved release tag:

```sh
curl --fail --silent --show-error --location \
  https://raw.githubusercontent.com/Hoser01/meshtastic-atlas/vX.Y.Z/deploy/update-observer-one-shot.sh \
  | sudo bash -s -- \
      --manifest-url https://github.com/Hoser01/meshtastic-atlas/releases/download/vX.Y.Z/observer-manifest.json
```

The manifest URL is pinned to the same release tag as the script. This prevents
a later release from being selected accidentally if the command is reused.

The script delegates package download and SHA-256 verification to the installed
`atlas-observer-update` updater. Before and after the update it hashes the
observer environment and drop-in directory, records all `meshtastic-tcp-mux*`
service states, and refuses to finish if any of those values changed. It also
waits for a fresh, online observer heartbeat with a connected MUX and an empty
delivery queue. If the observer fails validation, the versioned `current`
symlink is restored and only `atlas-observer.service` is restarted.

The delivery queue treats permanent HTTP 4xx responses as terminal for the
specific queued event. It preserves the rejected event in a bounded,
permission-protected `dead_letters` table in the existing spool database and
continues with later events. DNS, authentication, rate-limit, timeout, and
server errors remain retryable. This prevents an intentionally rejected
non-public channel from blocking valid public messages without changing the
collector's channel map or public-channel policy.

Do not use `migrate-install-collector.sh` for a routine application update. That
installer is for a new or legacy-feeder migration and intentionally writes a
complete environment file. The one-shot updater is the safe path when the
collector's existing identity, token, MUX endpoint, channel mapping, and spool
must be preserved.

## Release contents

An observer release must publish both assets at the GitHub release tag:

- `atlas_muxdiag-X.Y.Z-py3-none-any.whl`
- `observer-manifest.json`, containing the exact wheel URL and SHA-256 digest

The manifest is consumed over HTTPS by the updater. Never include environment
files, tokens, channel keys, packet payloads, or site-specific configuration in
the release assets.
