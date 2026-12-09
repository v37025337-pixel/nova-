# NOVA remote browser bridge

This connects the existing Python kernel to the repository's `browser-runtime`
service. The browser runs in an ephemeral Vercel Sandbox microVM; it is not a
local browser and it does not expose a public CDP port.

## Configure the service

Deploy `browser-runtime` as its own Vercel project with the project root set
to `browser-runtime`. Configure these server-side environment variables:

- `BROWSER_BRIDGE_SECRET`: a long random secret used by the API's Bearer auth.
- Vercel Sandbox credentials/OIDC as required by the linked Vercel project.

Do not put either secret in frontend code, Git, or a browser URL. The
`/api/health` endpoint is public and does not prove that Sandbox credentials
are configured. `/api/bootstrap` is the real provisioning check.

## Connect NOVA

Install the repository package and set the client-side environment:

```bash
python -m pip install .
export NOVA_BROWSER_RUNTIME_URL="https://YOUR-DEPLOYMENT.vercel.app"
export NOVA_BROWSER_BRIDGE_SECRET="the-same-secret-configured-on-vercel"
nova-browser health
nova-browser bootstrap
```

Copy the returned `snapshotId` into the environment and inspect a public
HTTPS page:

```bash
export NOVA_BROWSER_SNAPSHOT_ID="snap_..."
nova-browser inspect https://example.com --output browser-observation.json
```

The output is the existing NOVA observation schema. Feed it to the kernel
using the current observation workflow, for example:

```bash
python -m nova_core --state state/nova.sqlite observe browser-observation.json
```

## Boundaries

- Each page visit starts an ephemeral browser session and stops its Sandbox.
- No cookies, saved passwords, or personal browser profile are imported.
- The current service only inspects HTTPS pages and returns a bounded DOM
  (up to 200,000 characters); it is not yet a persistent interactive CDP
  session and cannot click, type, or keep tabs alive between requests.
- The runtime's current URL filter blocks literal private IPs and common local
  hostnames. Before exposing this service to untrusted callers, add DNS
  resolution/rebinding defenses and an explicit destination allowlist.
- The client never accepts arbitrary headers, scripts, cookies, or browser
  launch arguments from the kernel.

A successful local health check only tests transport. A successful bootstrap
proves that the Vercel Sandbox can install, verify, and snapshot Chromium.
A successful inspect proves a real remote browser navigation and DOM capture.


## Direct ingestion into the active cognition journal

The browser bridge can now commit a Chromium DOM capture directly into the
unified kernel's raw-observation cycle instead of writing a detached JSON file.
First register at least two distinct HTTPS sources in the same state journal:
```bash
printf '%s\\n' '["https://example.org/page", "https://www.iana.org/domains/reserved"]' > state/feeds.json
python -m nova_core.cognition --state state/nova.sqlite sense state/feeds.json
```
Then inspect the exact URL currently selected by the kernel:
```bash
nova-browser inspect https://example.org/page --state state/nova.sqlite
```
The command rejects a URL that is not the kernel's reserved next source, and
the observation is committed as a hash-verified `browser.observe` journal event.
Semantic replay and offline restore validate the recorded receipt without
reopening the network. The DOM is limited to the raw observation byte budget
(256 KiB). Use the file-output mode without `--state` only for detached exports.

This remains a one-shot, ephemeral Chromium capture, not a persistent interactive
CDP session. The hosted runtime must still be deployed and its secret and Sandbox
credentials configured before live capture can work.
