# EC2 deployment and recovery

The reference deployment uses one Linux EC2 instance, encrypted EBS storage, Docker Compose, a private PostgreSQL service, and host Nginx for HTTPS. AWS and GitHub setup requires an authorized account, domain, approved budget and access to the selected Bedrock models.

## Prepare the host

1. In the intended VPC, provision an Ubuntu 24.04 EC2 instance with encrypted EBS. Start capacity planning at 2 vCPUs, 4 GiB RAM and 30 GiB storage. Measure build space and index growth before choosing production capacity. Retain encrypted snapshots under the institutional backup policy.
2. Allow inbound TCP 443 for intended clients and 80 for certificate issuance/redirect. Use Systems Manager Session Manager for administration. If SSH is necessary, limit TCP 22 to approved administrator addresses. Keep ports 3000, 8100 and 5432 private. Permit outbound HTTPS for package registries, GitHub, SSM and Bedrock.
3. Attach an instance profile with Systems Manager managed-instance permissions. Limit bedrock:InvokeModel to the approved generation and Titan embedding model ARNs. Inference profiles may require permissions on both the profile and its regional model ARNs. Enable model access in the selected AWS region. Containers using IMDSv2 require an appropriate response hop limit. Treat access to the instance role as a host-wide trust boundary.
4. Install Git, Nginx, Certbot, Docker Engine and the Compose plugin. On Ubuntu, for example:

```sh
sudo apt-get update
sudo apt-get install -y docker.io docker-compose-v2 git nginx certbot python3-certbot-nginx
sudo systemctl enable --now docker nginx
sudo adduser --disabled-password --gecos '' campus
sudo usermod -aG docker campus
sudo install -d -o campus -g campus /opt/campus
```

Docker group membership grants administrative access to the host. Restrict it to the release account. Clone your repository into /opt/campus as campus. For a private repository, configure a read-only deploy key and verified GitHub host key. Use the deployment repository’s actual URL and domain.

5. Place an owner-readable .env in /opt/campus. Set APP_ENV=production, BIND_ADDRESS=127.0.0.1, PORT=3000, CORS_ORIGINS to the HTTPS origin, and a strong JWT_SECRET. Generate the secret locally with `openssl rand -hex 48` and store it in an approved secret manager. Enable AI_PROVIDER=bedrock and EMBEDDING_PROVIDER=titan with the model ID and region. Avoid long-lived AWS keys. A fresh data volume prevents development accounts entering production.
6. From /opt/campus run `docker compose up -d --build --wait` and `curl --fail http://127.0.0.1:3000/ready`. Bootstrap an administrator with the interactive scripts.admin command in the README. Upload approved institutional policies through Knowledge base and verify a question against a known page.

## HTTPS and access logs

Replace campus.example.edu with your domain and point its DNS record to the authorized host. Put the following in /etc/nginx/sites-available/campus and enable it with a symlink in sites-enabled.

```nginx
server {
    listen 80;
    server_name campus.example.edu;
    client_max_body_size 6m;
    location / {
        proxy_pass http://127.0.0.1:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-For $remote_addr;
        proxy_read_timeout 120s;
    }
}
```

Run `sudo nginx -t && sudo systemctl reload nginx`, then `sudo certbot --nginx -d campus.example.edu --redirect` and `sudo certbot renew --dry-run`. Verify HTTPS /health, /ready, login and an authorized complaint lookup. Check certificate renewal regularly. Production should configure request limits at the trusted public edge as well as in the application. The default inner proxy groups traffic by its immediate peer.

Use `docker compose ps` and `docker compose logs --since 15m backend proxy` for diagnostics. Application request records include method, path, duration and status. Configure Docker json-file log rotation with max-size and max-file, or use a controlled CloudWatch log destination and retention period. Grant access to logs and volumes only to the service administrators.

## GitHub Actions deployment

The workflow runs verification for pushes and pull requests. Deployments require the verified main revision, non-PR event, DEPLOY_ENABLED=true and a GitHub environment named production. Use branch protection and environment reviewer rules. Set environment secrets DEPLOY_ROLE_ARN and EC2_INSTANCE_ID, and variables AWS_REGION and DEPLOY_ENABLED.

Configure GitHub’s OIDC identity provider in IAM. Limit the role trust to audience sts.amazonaws.com and subject repo:OWNER/REPOSITORY:environment:production. Limit ssm:SendCommand to the specific instance and AWS-RunShellScript document, and allow ssm:GetCommandInvocation for polling. Configure the production environment to permit main only. The runner sends the verified commit to the existing EC2 instance through SSM. The host script fetches main, checks ancestry, serializes releases, runs migrations, starts the stack and verifies readiness. The workflow waits for the host command to finish.

For manual deployment use the release account on the host:

```sh
cd /opt/campus
git fetch origin main
./ops/deploy.sh "$(git rev-parse origin/main)"
curl --fail https://campus.example.edu/ready
```

## Backup and recovery

Back up PostgreSQL, the application volume (photos, guides, index and metadata), configuration secrets, and the keys volume together. Store encrypted backups outside the instance and rehearse restores on a separate host. Put the application in a maintenance window while collecting a coordinated snapshot.

```sh
umask 077
docker compose stop backend
docker compose exec -T db pg_dump -U campus -d campus -Fc > campus.dump
docker run --rm -v campus-maintenance_appdata:/data:ro alpine:3.21 tar -C /data -czf - . > appdata.tgz
docker run --rm -v campus-maintenance_keys:/data:ro alpine:3.21 tar -C /data -czf - . > keys.tgz
docker compose start backend
```

For recovery, prepare an isolated host with empty volumes and the matching application revision and .env. Restore keys before initializing PostgreSQL and populate appdata before starting the API. Named volumes below assume the default Compose project name.

```sh
docker volume create campus-maintenance_keys
docker volume create campus-maintenance_appdata
docker run --rm -i -v campus-maintenance_keys:/data alpine:3.21 tar -C /data -xzf - < keys.tgz
docker run --rm -i -v campus-maintenance_appdata:/data alpine:3.21 tar -C /data -xzf - < appdata.tgz
docker compose up -d --wait db
docker compose exec -T db pg_restore -U campus -d campus --exit-on-error --no-owner < campus.dump
docker compose up -d --build --wait
```

Verify account login, migrated schema, complaint photo access and a cited answer before switching traffic. For rollback, redeploy a previously verified commit that remains compatible with the current schema. The release script attempts this when the health check fails. For an incompatible migration restore the coordinated pre-release backup in isolation, validate it, and then switch traffic. Application rollback cannot automatically reverse data changes.

## Cost and cleanup

Budget for instance hours, EBS and snapshots, public IPv4, transfer, model input/output tokens, Titan embedding calls and optional monitoring. Re-indexing re-embeds all documents. Check AWS pricing in the deployment region. Set AWS Budgets alerts and monitor Bedrock usage. For shutdown, back up required records, stop the stack, terminate unused EC2 instances, release public IPv4 allocations and remove unneeded volumes, snapshots, IAM roles, log groups and deployment secrets according to retention policy. Volume deletion permanently removes its contents.

For optional S3 image storage, set S3_IMAGE_BUCKET to a private bucket with public access blocked. Scope s3:PutObject, s3:GetObject and s3:DeleteObject to the complaints/* prefix on the instance role. Configure bucket retention, versioning and backups. S3 upload and retrieval use the backend credential chain and authenticated API. Existing local photographs still require the appdata volume.
