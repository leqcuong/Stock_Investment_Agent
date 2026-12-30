# ADR-016 — The owner's phone reads the screens through a private network

- **Status:** Accepted on 2026-12-29. Off by default.
- **Owner's request:** to publish the web on GitHub Pages; asked for the purpose, the owner chose viewing it on their own phone.

## Decision

1. **Nothing is published.** GitHub Pages is public and holds static files only. The pages show TCBS and FHSC data, which may not be re-published (`docs/THIRD_PARTY.md`), and the owner's positions and plans.
2. **The server stays on 127.0.0.1.** Tailscale Serve on the same computer forwards requests from the owner's own devices. No port is opened to the local network or the Internet.
3. **A forwarded request must name the configured host and carry the configured login** (`remote.host`, `remote.login`). Serve writes `Tailscale-User-Login` itself and removes a copy sent by the client. Requests through Funnel (the public variant) carry no login, so switching Funnel on by mistake shows nothing.
4. **From afar one can only read.** Every POST is refused and the forms are hidden. A lost phone cannot change the records.

## Not covered

- Any program on this computer can reach 127.0.0.1 and pretend to be Serve; that was already so without this feature.
- Whoever holds the unlocked phone, or the Tailscale account, sees the screens.
- Tailscale's documentation does not say which `Host` the server receives. Tried on 2026-12-30 with version 1.106.6: it is the network name, and a login sent by the client is replaced by the real one. Anything else is refused.

Source: tailscale.com/kb/1312/serve, /kb/1242/tailscale-serve, /kb/1223/funnel, /kb/1153/enabling-https, read on 2026-12-29.
