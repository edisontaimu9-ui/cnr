# Server day

From an empty server to the domain switch. Do the parts in order, and stop where a check fails: until
part 9 the old services stay live and nobody notices anything.

Parts 1 to 8 use test names, `new-api.chakudya.xyz` and `new.chakudya.xyz`. Part 9 changes them to the real
ones.

## Have ready

| What | For |
| --- | --- |
| A server with Ubuntu 24.04 or newer. Start with 4 CPUs, 8 GB memory and 80 GB disk if you can. With 4 GB memory, do the swap step in part 1 | Everything |
| Access to Cloudflare, where the domain's names are | Parts 2 and 9 |
| The Supabase password | Part 5 |
| The private files: `seed-diabetes-tables.sql`, `seed-paediatric-tables.sql`, `seed-renal-tables.sql`, `seed-bedside-tools.sql`, `ncp-terms.csv`, `ncp-terms-other.csv` | Part 6 |
| The old API's keys: Cohere, Groq, USDA, FatSecret, Gmail, Telegram, Google and Facebook | Part 4 |
| Render's `DATABASE_URL` and `PSEUDONYM_KEY` | Parts 4 and 7 |
| A password manager | Keeping the secrets |

`203.0.113.10` below stands for the server's address.

## 1. The server

On your own device, make a key if you have none (`ssh-keygen -t ed25519`), then:

```sh
ssh-copy-id root@203.0.113.10
ssh root@203.0.113.10
```

If your provider gave you another user that can use `sudo`, such as `ubuntu`, use that one and skip the next block.
Otherwise, as root:

```sh
adduser cnr
usermod -aG sudo cnr
install -d -m 700 -o cnr -g cnr /home/cnr/.ssh
install -m 600 -o cnr -g cnr /root/.ssh/authorized_keys /home/cnr/.ssh/authorized_keys
exit
```

Log in again as that user, and install what is needed:

```sh
ssh cnr@203.0.113.10
sudo apt update && sudo apt -y upgrade
sudo apt install -y docker.io docker-buildx docker-compose-v2 git make python3 tmux ufw unattended-upgrades
sudo usermod -aG docker "$USER"
sudo ufw allow OpenSSH && sudo ufw allow 80/tcp && sudo ufw allow 443/tcp && sudo ufw --force enable
```

With less than 8 GB memory, add swap:

```sh
sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

Keep this window open. In a **second** one, check that `ssh cnr@203.0.113.10` lets you in with the key. Only then
turn passwords off:

```sh
printf 'PasswordAuthentication no\nPermitRootLogin no\n' | sudo tee /etc/ssh/sshd_config.d/00-cnr.conf
sudo sshd -t && sudo systemctl restart ssh
```

Now `sudo reboot`, wait a minute, log in, and start `tmux`. If the connection drops, log in again and type
`tmux attach`: the work has gone on.

**Check:** `docker run --rm hello-world` works without `sudo`, and `docker compose version` says 2.24 or newer.

## 2. Test names

In Cloudflare, under DNS, add two `A` records with the server's address: `new-api` and `new`. Set both to **DNS
only** (grey cloud). Caddy gets the certificates itself, and limits per visitor need each visitor's own address,
which Cloudflare's proxy would hide.

**Check:** `getent ahostsv4 new-api.chakudya.xyz` on the server shows its address.

## 3. The code

The server gets a key that can only read this repository, so this still works when it is private:

```sh
ssh-keygen -t ed25519 -N '' -f ~/.ssh/id_ed25519 -C cnr-server
cat ~/.ssh/id_ed25519.pub
```

On GitHub open the repository's Settings, Deploy keys, Add deploy key. Paste the line and leave "Allow write access" off.
Then:

```sh
git clone git@github.com:edisontaimu9-ui/cnr.git ~/cnr
cd ~/cnr && mkdir -p backups
```

## 4. Settings

```sh
cd ~/cnr && cp .env.example .env && python3 tools/fill_secrets.py
nano .env
```

The script fills the passwords and keys that only have to be random. Set these yourself:

```sh
HTTP_PORT=80
HTTPS_PORT=443
WEB_PORT=127.0.0.1:8081
SITE_ADDRESS=new-api.chakudya.xyz
WEB_ADDRESS=new.chakudya.xyz
PUBLIC_URL=https://new-api.chakudya.xyz
ACCOUNT_URL=https://new.chakudya.xyz/account/
ADMIN_EMAILS=
```

- `ADMIN_EMAILS` is the email you sign in with.
- **`LAB_PSEUDONYM_KEY`: if you will copy the laboratory (part 7), replace the random value with Render's
  `PSEUDONYM_KEY` now.** With another key the same person gets a new pseudonym.
- Put in the old API's keys: `COHERE_API_KEY`, `GROQ_API_KEY`, `USDA_FDC_API_KEY`, `FATSECRET_...`, `GMAIL_...`,
  `TELEGRAM_...`, `GOOGLE_...` and `FACEBOOK_...`.
- Leave `SUMMARY_EMAIL_TO`, `SURVEILLANCE_REPORT_TO` and `DHIS2_PUSH` as they are until part 9. The old API still
  sends these, and people would get them twice.

**Save a copy of `.env` in your password manager now.** Without `BACKUP_PASSPHRASE` no backup can be opened.

```sh
make up && make tables
```

The first time takes several minutes.

**Check:** both show `true`, and `https://new.chakudya.xyz` opens in a browser:

```sh
curl https://new-api.chakudya.xyz/ready
```

If not: `docker compose ps`, then `docker compose logs --tail 50 caddy api`.

## 5. The registry's data

This only reads Supabase. In Supabase press Connect and copy the **Session pooler** address (port 5432), with the
password in it.

```sh
cd ~/cnr && read -rs SOURCE_DATABASE_URL && export SOURCE_DATABASE_URL
```

Paste it and press Enter. Nothing is shown.

```sh
make copy-database ARGS=--check
make copy-database
```

The check says DIFFERENT for every table before the first copy. That also proves the address is right.

**Check:** the second command ends with "Done. Every table matches." More in [database-move.md](database-move.md).

## 6. The private tables

On your own device, in the folder that holds the files:

```sh
scp seed-*.sql ncp-terms*.csv cnr@203.0.113.10:
```

On the server:

```sh
mkdir -p -m 700 ~/private && mv ~/seed-*.sql ~/private/ && mv ~/ncp-terms*.csv ~/cnr/
cd ~/cnr && for f in ~/private/seed-*.sql; do echo "$f"; docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U cnr -d cnr < "$f" || break; done
make ncp-terms && make ncp-terms ARGS=--load
```

**Check:** the list has `bedside_tools`, `diabetes_nutrition`, `paediatric` and `renal_nutrition`, and the last two numbers are 112 and 1771:

```sh
docker compose exec -T db psql -U cnr -d cnr -c "select condition, count(*) from clinical_reference_values group by 1 order by 1" -c "select count(*) from ncp_diagnosis_terms" -c "select count(*) from ncp_terms"
```

## 7. The laboratory's data

Skip this part if the laboratory on Render holds nothing you need. Do not train or upload there from now on.

**Database.** Copy `DATABASE_URL` from Render (Environment). If it is Render's own database, use its *External* address. If
it starts with `postgresql+psycopg://`, paste it as `postgresql://`.

```sh
cd ~/cnr && read -rs LAB_SOURCE && export LAB_SOURCE
docker compose exec -T -e LAB_SOURCE db sh -c 'pg_dump "$LAB_SOURCE" -Fc --no-owner --no-acl -t "public.mlab_*"' > ~/private/lab.dump
unset LAB_SOURCE && ls -lh ~/private/lab.dump
```

Go on only if that worked and the file is not empty. This puts it in place of the new, empty laboratory database:

```sh
docker compose stop lab lab-worker
docker compose exec -T db dropdb -U cnr lab
make lab-database
docker compose exec -T db pg_restore -U cnr -d lab --no-owner --role=lab --exit-on-error < ~/private/lab.dump
```

**Files.** In Render add the server's key (`cat ~/.ssh/id_ed25519.pub`) under Account Settings, SSH Public Keys. The service's
Connect menu shows its SSH address. Use it here:

```sh
ssh srv-XXXX@ssh.REGION.render.com 'tar -C /srv/data -czf - .' > ~/private/lab-files.tar.gz
tar -tzf ~/private/lab-files.tar.gz | head
docker compose run --rm --no-deps -T lab tar -C /srv/data -xzf - < ~/private/lab-files.tar.gz
make up
```

Then remove the key from Render.

**Check:** open `https://new.chakudya.xyz/lab/` with `LAB_ADMIN_KEY` (`grep LAB_ADMIN_KEY ~/cnr/.env`). The datasets, their previews
and the models are there. A preview proves that the file came too.

**Link it to the registry.** In the laboratory, under Access, make a key with the role `service`. Put it in `.env` as
`ML_LAB_KEY`, then `make up`.

## 8. Prove that it works

**Answers.** Compare with the old API's recorded ones. It asks for a key: use `ADMIN_API_KEY` from `.env`.

```sh
cd ~/cnr && python3 tools/golden.py compare https://new-api.chakudya.xyz
```

Every `DIFF` needs a reason before the switch. Do this now, not after part 9.

**Backups.** Make one and restore it:

```sh
make backup restore-test
```

It must say `restore OK` four times. Then have it made every night, and kept for 14 days:

```sh
(crontab -l 2>/dev/null; echo '15 1 * * * cd ~/cnr && make backup >> ~/backup.log 2>&1 && find backups -name "cnr-*.gpg" -mtime +14 -delete') | crontab -
```

A backup on the same server is lost with it. Copy the newest ones away each week, from your own device:

```sh
scp 'cnr@203.0.113.10:cnr/backups/cnr-20270131T*' .
```

**By hand,** at `https://new.chakudya.xyz`:

- [ ] Sign in with an old account and its old password
- [ ] The password email arrives, and its link opens the new site
- [ ] Search a food, and ask NutriMind a question: it answers with sources
- [ ] `/admin/` opens for you, and Overview shows the figures
- [ ] In the API reference, "Try it" on `POST /care-plan/adime` with a made-up patient shows its NCP codes as checked, with no warning about terms
- [ ] An assistant connects at `https://new-api.chakudya.xyz/mcp`

**A test payment.** In PayChangu (Settings, API Keys & Webhooks) set the webhook to
`https://new-api.chakudya.xyz/hooks/paychangu`. Put the **test** secret key and the webhook secret in `.env`, `make up`, and pay at
`/support/`. It must show as a test under Contributions in the admin pages.

## 9. The switch

Choose a quiet hour. It takes about half an hour. Nobody should add or change foods, keys or accounts on the old API until it
is done.

**1. Write down what is there.** In Cloudflare, note every DNS record for `api`, `mcp` and the bare `chakudya.xyz`, and
which Worker has `api.chakudya.xyz` (the Worker's Settings, Domains & Routes). You need this to go back.

**2. Copy once more,** because the live data moved on since part 5:

```sh
cd ~/cnr && read -rs SOURCE_DATABASE_URL && export SOURCE_DATABASE_URL
make copy-database ARGS=--replace
unset SOURCE_DATABASE_URL
for f in ~/private/seed-*.sql; do docker compose exec -T db psql -q -v ON_ERROR_STOP=1 -U cnr -d cnr < "$f" || break; done
```

`--replace` deletes what you made while testing, API keys too. Accounts stay. Never run the copy after the switch.

**3. Change the names** in `.env`:

```sh
SITE_ADDRESS="api.chakudya.xyz, mcp.chakudya.xyz, new-api.chakudya.xyz"
WEB_ADDRESS="chakudya.xyz, new.chakudya.xyz"
PUBLIC_URL=https://api.chakudya.xyz
ACCOUNT_URL=https://chakudya.xyz/account/
```

Set `SUMMARY_EMAIL_TO`, `SURVEILLANCE_REPORT_TO` and the DHIS2 values now, if you use them.

**4. Move the names** in Cloudflare. Take `api.chakudya.xyz` off the Worker. Then point `api`, `mcp` and
`chakudya.xyz` to the server with `A` records, **DNS only**. Delete any other `A`, `AAAA` or `CNAME` record of these three. Then:

```sh
cd ~/cnr && make up
```

**5. Stop the old timer.** In the old Worker's Settings, under Trigger Events, remove the cron trigger. Otherwise its emails
and alerts go on.

**6. Tell the others the new address:**

- Google and Facebook sign-in: add `https://api.chakudya.xyz/auth/google/callback` and
  `https://api.chakudya.xyz/auth/facebook/callback`
- PayChangu: webhook `https://api.chakudya.xyz/hooks/paychangu`. Put the **live** secret key in `.env`, then `make up`

**Check:**

```sh
curl https://api.chakudya.xyz/health
```

It says `healthy`, with `worker` `ok`. Then do the list in part 8 again at the real names, and make one small live payment.

### Going back

Put the DNS records and the Worker's domain back as you noted them, and its cron trigger. The old API was never changed, so it
goes on as before. What people added to cnr meanwhile stays in cnr.

## 10. Afterwards

- [ ] Make an admin key and a consumer key for the laboratory, and fill in `lab.env` if you use its syncs
- [ ] Have an outside uptime monitor watch `https://api.chakudya.xyz/health`. If the whole server is down, nothing on it can
      tell you
- [ ] Point the apps that still use the old `workers.dev` address to `https://api.chakudya.xyz`. They kept using the old API
- [ ] Apps that send or read NCP codes must use the 2020 edition
- [ ] Delete what is no longer needed: `rm -r ~/private` once the files are safe elsewhere
- [ ] After two to four quiet weeks: turn off the old Workers and Render, remove `new` and `new-api` from Cloudflare and
      `.env`, and export Supabase one last time before you close it

**To update cnr later:**

```sh
cd ~/cnr && make backup && git pull && make up && make tables && docker compose up -d --force-recreate caddy
```
