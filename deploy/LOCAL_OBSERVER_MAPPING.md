# Local observer mapping

The two local Station G2 radios are independent Atlas observers:

- `LZG2` is node `!a2e9f268` at `10.10.10.130:4403`. `meshtastic-tcp-mux-lzg2.service` owns the radio's single TCP connection and listens on host port `4407`. Atlas connects to `127.0.0.1:4407`, while MeshMonitor connects to `10.10.10.30:4407`.
- `HVG2` is node `!a0352614` at `10.10.10.132:4403`. `meshtastic-tcp-mux.service` owns the physical upstream connection, and `atlas-collector.service` consumes the mux at `127.0.0.1:4405`. The outbound audit stream is attributed to HVG2.

Do not label the HVG2-backed collector as LZG2. Both radios use separate mux instances so Atlas and MeshMonitor never compete for a radio's single TCP slot. New observations and heartbeats must use the physical receiving radio as `observer_id`.

After changing this mapping, restart only the affected mux and collector services. Verify both observer heartbeats, zero delivery backlog, one upstream session per radio, and the affected journals.
