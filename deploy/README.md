# Deploying Sieve to Hetzner (the real local-LLM demo, in the cloud)

Hetzner gives you a real Linux box, so — unlike serverless — it can run Ollama +
llama3.1 in the cloud. The public demo is the *genuine* privacy path, not a fallback.

## 1. Create the server (in the Hetzner Cloud Console)
1. Sign up at <https://console.hetzner.cloud> and add a payment method.
   (New accounts sometimes need a quick ID verification — start early.)
2. **New Project** → **Add Server**:
   - **Location:** a US region (Ashburn or Hillsboro) if you're in the US.
   - **Image:** Ubuntu 24.04.
   - **Type:** **CCX33** (8 dedicated vCPU, 32 GB) — runs llama3.1:8b well.
     (Cheaper/faster-but-smaller: a CPX box + `SIEVE_MODEL=llama3.2:3b` below.)
   - **SSH key:** add yours (`cat ~/.ssh/id_ed25519.pub`; create with
     `ssh-keygen -t ed25519` if you don't have one).
   - Create it. Note the server's **IPv4 address**.

## 2. Provision it (one command)
SSH in and run the setup script:
```bash
ssh root@<server-ip>
curl -fsSL https://raw.githubusercontent.com/EmreSelcuk1492/sieve/master/deploy/setup.sh | sudo bash
```
For the smaller/faster model instead:
```bash
curl -fsSL https://raw.githubusercontent.com/EmreSelcuk1492/sieve/master/deploy/setup.sh | sudo SIEVE_MODEL=llama3.2:3b bash
```
The script installs Ollama, pulls the model (the slow part), installs the app, and
starts it as a service on port 80. When it finishes it prints the live URL.

## 3. Visit it
```
http://<server-ip>/
```

## Operating it
- Logs:        `journalctl -u sieve -f`
- Restart app: `systemctl restart sieve`
- Update code: `cd /opt/sieve && git pull && systemctl restart sieve`
- **Stop billing:** delete the server in the console (hourly billing stops immediately).

## Security notes (demo-grade)
- Ollama stays bound to `localhost` — the model is never exposed; only the app is.
- Optional: attach a Hetzner **Firewall** allowing inbound only on **22** (SSH) and
  **80** (HTTP).
- This is a public, unauthenticated demo with no rate limiting — fine for a showcase.
  Don't paste real personal data into the *hosted* one; for real use, run it locally.

## Later: a clean domain + HTTPS
Point a domain's A record at the server IP, then put Caddy in front (it auto-issues a
Let's Encrypt cert). Ask and I'll wire it up.
