# Running BikeFit on a home server

BikeFit runs the same on a home server as on a laptop. The server does the pose analysis; phones and laptops in the house only open the studio in a browser. This page covers the setup with Docker, access protection, HTTPS for recording in the browser, and the hardware.

## Hardware

| Machine | Analysis of a 30 s side-view clip | Notes |
|---|---|---|
| Mini PC (Intel N100 or better, 8 GB RAM) | about as fast as a laptop | Recommended. x86-64, all pose engines work. |
| Raspberry Pi 5 (8 GB) | roughly 3–5 × slower | Works with a 64-bit OS (Raspberry Pi OS 64-bit or Ubuntu arm64). MediaPipe ships arm64 wheels. Use active cooling. |
| Raspberry Pi 4 (4–8 GB) | much slower | Fine for viewing history; long clips take minutes. |
| 32-bit OS on any Pi | – | Not supported: MediaPipe has no 32-bit ARM build. |

The times for the Pi are estimates, not measurements. Analysis needs about 1.5–2 GB RAM while it runs. Storage grows by roughly the size of each uploaded clip plus its analysis video.

## Start with Docker

On the server, in the BikeFit folder:

```bash
cp .env.example .env          # optional: set BIKEFIT_PASSWORD in .env
docker compose up -d --build  # first build takes a few minutes, longer on a Pi
docker compose logs -f        # "BikeFit 4.0 is running at http://0.0.0.0:8501"
```

Then open `http://<server address>:8501` on any device in the network.

- Your data lives in `./data` next to `docker-compose.yml` (`sessions/`, `setups/`, `studies/`). Rebuilding or updating the image never touches it.
- `./cache` keeps the RTMPose models the second pose engine downloads on first use.
- Update: `git pull && docker compose up -d --build`.
- The container restarts on its own after a reboot (`restart: unless-stopped`) and reports its state through `GET /api/health`.

To move fits from a laptop, copy the laptop's `output/sessions`, `output/setups` and `output/studies` folders into `./data`.

## Without Docker

Install as in the README, then set the variables before starting:

```bash
export BIKEFIT_DATA_DIR=/srv/bikefit   # where fits are stored
export BIKEFIT_HOST=0.0.0.0            # reachable from the network
export BIKEFIT_PASSWORD='…'            # optional login
python app.py --no-browser
```

For a start at boot, wrap the last line in a systemd service with these variables in `Environment=` lines.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `BIKEFIT_DATA_DIR` | `./output` (Docker: `/data`) | Fits, setup log and repeatability studies |
| `BIKEFIT_HOST` | `127.0.0.1` (Docker: `0.0.0.0`) | Network interface |
| `BIKEFIT_PORT` | `8501` | Port |
| `BIKEFIT_PASSWORD` | empty | When set, every page asks for a login (HTTP Basic auth). `/api/health` stays open. |
| `BIKEFIT_USER` | `bikefit` | Login name when a password is set |

Run a single process. Analysis jobs live in the server's memory, so several workers behind a load balancer would lose track of them.

## Access protection

Without a password, everyone in your network can see all saved fits. With `BIKEFIT_PASSWORD` set, the browser asks once for name and password.

Basic auth sends the password with every request. On a plain HTTP connection anyone on the same network can read it, so treat it as a lock against housemates and guests, not against attackers. Use it together with HTTPS (next section). Never forward port 8501 on your router to the internet.

## HTTPS: needed for recording in the browser

Uploading videos works over plain HTTP. **Live recording with the phone camera in the studio does not**: browsers only allow the camera on `https://` pages and on `localhost`. Two ways to get HTTPS at home:

**Tailscale (simplest).** Install Tailscale on the server and on your phone, sign in to the same account, then on the server:

```bash
sudo tailscale serve --bg 8501
```

The studio is now at `https://<server name>.<your tailnet>.ts.net` with a valid certificate, from home and on the road, and only for devices in your tailnet. Keep `BIKEFIT_HOST` at `0.0.0.0` in Docker; outside Docker, `127.0.0.1` is enough because `tailscale serve` connects locally.

**Caddy as reverse proxy.** If you own a domain, Caddy gets a certificate on its own:

```
bikefit.example.org {
    reverse_proxy 127.0.0.1:8501
}
```

For a LAN-only name (`bikefit.home`), use `tls internal` and install Caddy's root certificate on each phone; otherwise the camera stays blocked.

The live mode loads its pose model from a CDN, so the phone needs internet access while recording.

## Backup

Back up the data folder (`./data` with Docker). It holds every fit as JSON plus the clips, the setup log per bike and your repeatability studies. A nightly copy to a NAS or an external drive is enough; there is no database to dump. The app runs complete without `studies/`: losing it only removes the rider-specific uncertainty from the reports.

## Not tested here

The Docker image was written for this setup but could not be built in the development environment, because that environment cannot reach the Docker registry. Build it once on the real server and check `docker compose ps` shows `healthy`.
