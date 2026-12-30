
Complete guide to deploy, update, and maintain the production system.

## Environment

| Component | Value |
|---|---|
| Domain | carnetnumerique.com |
| VM | GCP e2-medium (us-central1-a) |
| Static IP | 35.223.18.115 |
| OS | Ubuntu 22.04 LTS |
| App directory | /opt/carnet-numerique |
| Reverse proxy | Caddy 2 (auto HTTPS) |
| Backup directory | /var/backups/carnet/ |

## Routine Update

When new code is pushed to GitHub:

```bash
cd /opt/carnet-numerique
git pull
docker compose up -d --build --force-recreate web

If a migration was added:

Verify:
curl -I https://carnetnumerique.com/

Expected: HTTP/2 302 (redirect to login)

Secret Rotation

DJANGO_SECRET_KEY
bash
cd /opt/carnet-numerique
NEW_SECRET=$(python3 -c "import secrets; print(secrets.token_urlsafe(50))")
sed -i "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=${NEW_SECRET}|" .env
docker compose up -d --force-recreate web

POSTGRES_PASSWORD
bash
cd /opt/carnet-numerique
NEW_DB_PASS=$(python3 -c "import secrets; print(secrets.token_urlsafe(32))")
docker compose exec db psql -U carnet -d carnet -c "ALTER USER carnet WITH PASSWORD '${NEW_DB_PASS}';"
sed -i "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=${NEW_DB_PASS}|" .env
docker compose up -d --force-recreate web

Verify after rotation
bash
docker compose exec web python manage.py shell -c "from patients.models import Patient; print('OK:', Patient.objects.count())"

Backups
Daily backup at 2 AM via cron.

Location: /var/backups/carnet/
Retention: 30 days

Manual backup
bash
sudo /usr/local/bin/backup-carnet.sh

List backups
bash
ls -lh /var/backups/carnet/ | tail -5

Restore from backup
Confirm twice before proceeding — this wipes current data.

bash
cd /opt/carnet-numerique
BACKUP="/var/backups/carnet/carnet_db_YYYY-MM-DD_HH-MM-SS.sql.gz"
docker compose stop web
gunzip -c "$BACKUP" | docker compose exec -T db psql -U carnet -d carnet
docker compose start web

Emergency Procedures

App is down
bash
cd /opt/carnet-numerique
docker compose ps
docker compose logs web --tail=100
docker compose logs db --tail=50
docker compose restart

Database is corrupted
Stop web: docker compose stop web

Try recovery: docker compose exec db psql -U carnet -d carnet -c "SELECT 1;"

If that fails, restore from backup

Contact PostgreSQL expert if no backup works

Out of disk space
bash
df -h
docker image prune -a

Initial Setup (from scratch)

1. GCP Setup
Create project carnet-numerique-prod

Set budget alert $30/month

Enable Compute Engine API

Reserve static IP 35.223.18.115

Firewall rules:

allow-http-https — TCP 80,443 from 0.0.0.0/0

allow-ssh-from-admin — TCP 22 from admin IP only

Create VM:

Name: carnet-prod-vm

Type: e2-medium (2 vCPU, 4GB RAM)

OS: Ubuntu 22.04 LTS

Disk: 30GB balanced

Firewall: HTTP + HTTPS ticked

External IP: carnet-prod-ip

Domain Setup
Register carnetnumerique.com (e.g., Namecheap)

DNS: A records for @ and www → 35.223.18.115

Wait 5-30 minutes for propagation

VM Setup
SSH into VM, then:

bash
sudo apt update && sudo apt upgrade -y
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker cameroondata
newgrp docker
sudo apt install -y git

Install Caddy:

bash
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https curl
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update
sudo apt install -y caddy

Configure Caddy:

bash
sudo tee /etc/caddy/Caddyfile > /dev/null << 'CADDYFILE'
carnetnumerique.com, www.carnetnumerique.com {
    reverse_proxy localhost:8000
}
CADDYFILE
sudo systemctl restart caddy

Clone and Configure App
bash
cd /opt
sudo mkdir -p carnet-numerique
sudo chown cameroondata:cameroondata carnet-numerique
git clone https://github.com/kmcommerce/carnet-numerique.git carnet-numerique
cd carnet-numerique

Create .env (fill in real secrets — see SECURITY.md):

cat > .env << 'ENVFILE'
DJANGO_SECRET_KEY=REPLACE_WITH_STRONG_50_CHAR_SECRET
DJANGO_DEBUG=False
DJANGO_ALLOWED_HOSTS=carnetnumerique.com,www.carnetnumerique.com,35.223.18.115,localhost,127.0.0.1
CSRF_TRUSTED_ORIGINS=https://carnetnumerique.com,https://www.carnetnumerique.com
POSTGRES_DB=carnet
POSTGRES_USER=carnet
POSTGRES_PASSWORD=REPLACE_WITH_STRONG_DB_PASSWORD
POSTGRES_HOST=db
POSTGRES_PORT=5432
SEED_MODE=false
CARNET_ENV=production
SMS_ENABLED=True
SMS_PROVIDER=avlytext
AVLYTEXT_API_KEY=REPLACE_LOCALLY_WITH_ROTATED_KEY
SMS_SENDER_ID=CARNET
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=REPLACE_WITH_SMTP_HOST
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
SECURE_SSL_REDIRECT=True
SECURE_COOKIES=True
ENVFILE

Before starting, configure the SMS and SMTP secrets privately; see SMS_INTEGRATION.md. Do not deploy directly to production before staging acceptance.

Start the stack:

bash
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py collectstatic --noinput

Backup Setup

sudo mkdir -p /var/backups/carnet
sudo tee /usr/local/bin/backup-carnet.sh > /dev/null << 'BACKUPSCRIPT'
#!/bin/bash
BACKUP_DIR="/var/backups/carnet"
DATE=$(date +"%Y-%m-%d_%H-%M-%S")
FILENAME="$BACKUP_DIR/carnet_db_$DATE.sql"
cd /opt/carnet-numerique
docker compose exec -T db pg_dump -U carnet carnet > "$FILENAME"
gzip "$FILENAME"
find "$BACKUP_DIR" -type f -name "*.gz" -mtime +30 -delete
BACKUPSCRIPT
sudo chmod +x /usr/local/bin/backup-carnet.sh
sudo /usr/local/bin/backup-carnet.sh
(sudo crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/backup-carnet.sh") | sudo crontab -

Monitoring

Daily checks
bash
cd /opt/carnet-numerique
docker compose ps
ls -lh /var/backups/carnet/ | tail -3
curl -I https://carnetnumerique.com/

Weekly checks
bash
df -h
free -h
docker system df

Monthly checks
bash
sudo apt update && sudo apt upgrade -y
docker system prune -f

Support Contacts
Project Lead: Edgar Mbialeu (cameroondata@gmail.com)

GitHub: https://github.com/kmcommerce/carnet-numerique

GCP Console: https://console.cloud.google.com

## Staging gate (required before production)

Follow [REVIEW_AND_STAGING.md](REVIEW_AND_STAGING.md) before releasing any
offline/sync changes. The checked-in Compose file is currently a development
configuration; use a production WSGI configuration and isolated PostgreSQL
environment for staging. Do not use real patient records in test fixtures or
restore drills. The repository backup script's actual defaults and safer
isolated restore guidance are listed in that review document.

## Critical hardening migration gate

Before deploying this branch, follow [CRITICAL_HARDENING.md](CRITICAL_HARDENING.md). It covers required new environment variables, patient portal re-verification, clinic authorization migration, legacy offline queue reconciliation, controlled device policy, and acceptance tests. Never enable offline storage on unmanaged shared devices.
