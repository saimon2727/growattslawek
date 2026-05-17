# 🌞 growattslawek

Docker container that captures data from **Growatt solar inverters** on port **5279**,
forwards packets to Growatt cloud server, and publishes data to **MQTT / Home Assistant**
via auto-discovery.

## Features

- 📡 **TCP Proxy** – captures inverter data on port 5279
- ☁️ **Cloud Forward** – transparently forwards to `server.growatt.com`
- 📊 **MQTT Publishing** – all data as JSON and individual topics
- 🏠 **Home Assistant Auto-Discovery** – sensors appear automatically
- 🐳 **Docker / Docker Compose** – single command deployment
- 🔄 **Auto-reconnect** – handles network interruptions
- 📝 **Logging** – detailed logs with file output

## Quick Start

### 1. Configure your router

> ⚠️ **Critical step**: Redirect your inverter traffic to this container.

In your router, add a **port forwarding / DNS override** rule:
- Redirect `server.growatt.com:5279` → `<your-docker-host-ip>:5279`

Or add to `/etc/hosts` on your network (Pi-hole, AdGuard, etc.):