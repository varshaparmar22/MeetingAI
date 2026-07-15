# MeetingMind AI — AWS Deployment Guide (First-Time Deploy)

**Last Updated:** 2026-06-29  
**Strategy:** Complete all FREE steps first. Launch EC2 only at the very end when everything else is ready.

---

## The Golden Rule

> **EC2 is the only service that charges by the hour the moment it starts.**  
> S3, ECR, IAM, and Transcribe are either free or charge only when you use them.  
> So: set up everything else first → verify it works → only then launch EC2.

---

## What You Are Building

```
Your laptop (Next.js frontend — Vercel, free)
        │
        │  HTTPS API calls
        ▼
EC2 t2.micro (Ubuntu) ← only pay when running
   ├── Nginx (port 80) — handles incoming requests
   └── Docker containers:
       ├── meetingmind-backend (FastAPI, port 8000)
       └── meetingmind-db (PostgreSQL)

AWS S3 — stores uploaded meeting audio files (free up to 5 GB)
AWS ECR — stores your Docker image (free up to 500 MB)
AWS Transcribe — converts audio to text (60 min free/month)
```

**Total EC2 free tier:** 750 hours/month for 12 months = runs 24/7 for free for a full year.

---

## Before You Start — Install These on Your Windows Machine

- **Docker Desktop:** https://www.docker.com/products/docker-desktop  
  (needed to build and push the Docker image)
- **AWS CLI:** https://aws.amazon.com/cli/  
  Run installer → open new PowerShell → type `aws --version` to confirm

---

## PHASE 1 — AWS Account (Free, ~10 minutes)

### Step 1: Create AWS Account

Go to https://aws.amazon.com/free → click **Create a Free Account**  
Use email: vparmarce@gmail.com  
You will need a credit card but **will not be charged** within free tier limits.

### Step 2: Set a Billing Alert (do this before anything else)

This protects you from surprise charges.

1. Log into AWS Console
2. Top right → click your account name → **Billing and Cost Management**
3. Left sidebar → **Budgets** → **Create budget**
4. Choose **Use a template** → **Monthly cost budget**
5. Budget amount: `$5`
6. Email: `vparmarce@gmail.com`
7. Click **Create budget**

You will now get an email if AWS charges exceed $5.

### Step 3: Choose Your Region

Every AWS resource must be in the same region.  
Top right of AWS Console → select **Asia Pacific (Mumbai) ap-south-1** 
I have used : us-east-1 
(closest to India, lowest latency for you)

---

## PHASE 2 — IAM User (Free, ~10 minutes)

**What is IAM?** It creates a separate user with limited permissions for your app — safer than using your root account.

### Step 4: Create IAM User

1. AWS Console → search **IAM** → click it
2. Left sidebar → **Users** → **Create user**
3. Username: `meetingmind-deploy`
4. Click **Next**
5. Select **Attach policies directly**
6. Search and tick each of these 3 policies:
   - `AmazonS3FullAccess`
   - `AmazonEC2ContainerRegistryPowerUser`
   - `AmazonTranscribeFullAccess`
7. Click **Next** → **Create user**

### Step 5: Create Access Keys

1. Click on the user `meetingmind-deploy` you just created
2. Tab → **Security credentials**
3. Scroll down → **Access keys** → **Create access key**
   (real keys live in the downloaded CSV `meetingmind-deploy_accessKeys.csv` — never paste them into this file, it is committed to git)
4. Use case → select **Command Line Interface (CLI)**
5. Tick the confirmation checkbox → **Next** → **Create access key**
6. **IMPORTANT:** Click **Download .csv file** — you cannot see the secret key again after closing this page
7. Open the CSV and note:
   - `AWS_ACCESS_KEY_ID` = the Access key ID column
   - `AWS_SECRET_ACCESS_KEY` = the Secret access key column

### Step 6: Configure AWS CLI on Your Windows Machine

Open PowerShell:

```powershell
aws configure
```

Enter when prompted:
```
AWS Access Key ID: <paste from CSV>
AWS Secret Access Key: <paste from CSV>
Default region name: ap-south-1
Default output format: json
```

Verify it works:
```powershell
aws sts get-caller-identity
```

You should see your account ID and the username `meetingmind-deploy`. If you see this, AWS CLI is working.

---

## PHASE 3 — S3 Bucket (Free up to 5 GB, ~10 minutes)

**What is S3?** It stores your uploaded meeting audio/video files. Think of it as cloud storage.

### Step 7: Create S3 Bucket

1. AWS Console → search **S3** → click it
2. Click **Create bucket**
Bucket Name : 'meeting-mastermind-ai-30'
3. Bucket name: `meetingmind-files-yourname` (must be globally unique — add your name to make it unique)
4. AWS Region: `Asia Pacific (Mumbai) ap-south-1`
5. **Block all public access**: leave ON (your files are private — the app uses secure temporary links)
6. Everything else: leave as default
7. Click **Create bucket**

### Step 8: Verify S3 Works from CLI

```powershell
aws s3 ls
```

You should see your bucket name listed. If yes, S3 is ready.

---

## PHASE 4 — ECR Repository (Free up to 500 MB, ~5 minutes)

**What is ECR?** It's like GitHub but for Docker images. Your app runs inside a Docker container, and ECR stores that container image.

### Step 9: Create ECR Repository

1. AWS Console → search **ECR** (Elastic Container Registry) → click it
2. Click **Create repository**
repository : 884455344312.dkr.ecr.us-east-1.amazonaws.com/meetingmind-backend
3. Repository name: `meetingmind-backend`
4. Everything else: leave as default
5. Click **Create repository**
6. Click on the repository you just created
7. Copy the **URI** at the top — it looks like:  
   `038832651887.dkr.ecr.us-east-1.amazonaws.com/meetingmind-backend`  
   Save this — you will need it in the next step.

---

## PHASE 5 — Build & Push Docker Image (Free, ~20 minutes)

**What is this doing?** Packaging your entire backend (FastAPI + all dependencies) into a portable container image and uploading it to ECR so EC2 can download and run it.

### Step 10: Log Docker into ECR

Open PowerShell:

```powershell
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin 123456789012.dkr.ecr.ap-south-1.amazonaws.com

Mine : 

aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin 038832651887.dkr.ecr.us-east-1.amazonaws.com
```

Replace `123456789012` with your actual account number from the ECR URI you copied.  
You should see: `Login Succeeded`

### Step 11: Build the Docker Image

```powershell
cd "C:\Users\Varsha Parmar\My-Projects\Fiverr-SAAS\Meeting-MasterMind-AI"
```

```powershell
docker build -t meetingmind-backend ./backend
```

This takes 5-15 minutes the first time (downloading Python, installing packages). You will see lots of output — that is normal.  
Wait for: `Successfully built ...` or `writing image sha256:...`

### Step 12: Tag the Image for ECR

```powershell
docker tag meetingmind-backend:latest 123456789012.dkr.ecr.ap-south-1.amazonaws.com/meetingmind-backend:latest

mine:  
docker tag meetingmind-backend:latest 038832651887.dkr.ecr.us-east-1.amazonaws.com/meetingmind-backend:latest
```

### Step 13: Push the Image to ECR

```powershell
docker push 123456789012.dkr.ecr.ap-south-1.amazonaws.com/meetingmind-backend:latest

mine:  
docker push 038832651887.dkr.ecr.us-east-1.amazonaws.com/meetingmind-backend:latest
```

This uploads ~800 MB — will take 5-10 minutes depending on your internet speed. You will see progress bars.

### Step 14: Verify the Image is in ECR

1. AWS Console → ECR → your `meetingmind-backend` repository
2. You should see an image tagged `latest` with a size shown
3. If you see it — your image is safely stored and ready to deploy

**This is your checkpoint. Everything done so far is free or nearly free. EC2 has not started yet.**

---

## PHASE 6 — Prepare Your .env File (Free, ~15 minutes)

Before launching EC2, prepare the production environment file on your laptop. You will upload it to EC2 later.

### Step 15: Create the Production .env

Create a new file on your Desktop called `meetingmind-prod.env` and fill it with real values:

```env
# App
PROJECT_NAME="MeetingMind AI"
ENVIRONMENT=production
DEBUG=false

# Security — generate a secret key by running in PowerShell:
# -join ((1..32) | ForEach-Object { '{0:x}' -f (Get-Random -Max 256) })
SECRET_KEY=REPLACE_WITH_64_CHAR_RANDOM_STRING
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=15
REFRESH_TOKEN_EXPIRE_MINUTES=10080

# Database — these must match the docker-compose.prod.yml
POSTGRES_SERVER=db
POSTGRES_USER=postgres
POSTGRES_PASSWORD=REPLACE_WITH_STRONG_PASSWORD
POSTGRES_DB=meetingmind
POSTGRES_PORT=5432

# AWS
AWS_ACCESS_KEY_ID=REPLACE_WITH_ACCESS_KEY_FROM_CSV
AWS_SECRET_ACCESS_KEY=REPLACE_WITH_SECRET_KEY_FROM_CSV
AWS_REGION=us-east-1
AWS_S3_BUCKET_NAME=meeting-mastermind-ai-22

# Transcription
TRANSCRIPTION_SERVICE=aws_transcribe
AWS_TRANSCRIBE_LANGUAGE_CODE=en-US
AWS_TRANSCRIBE_OUTPUT_PREFIX=transcribe-output

# LLM (Claude)
LLM_PROVIDER=claude
LLM_MODEL=claude-3-sonnet-20240229
LLM_API_KEY=REPLACE_WITH_ANTHROPIC_API_KEY
CLAUDE_API_KEY=REPLACE_WITH_ANTHROPIC_API_KEY
CLAUDE_MODEL=claude-3-sonnet-20240229

# Stripe
STRIPE_SECRET_KEY=REPLACE_WITH_STRIPE_KEY
STRIPE_WEBHOOK_SECRET=REPLACE_WITH_WEBHOOK_SECRET
STRIPE_PRO_PRICE_ID=REPLACE
STRIPE_BUSINESS_PRICE_ID=REPLACE

# Storage
USE_LOCAL_STORAGE=false
USE_LOCAL_WHISPER_FOR_DEV=false

# Cost tracking
ENABLE_COST_TRACKING=true
MONTHLY_BUDGET_LIMIT=50.0

# CORS — update with your Vercel URL after frontend is deployed
CORS_ORIGINS=["http://localhost:3000"]
```

To generate a secure SECRET_KEY, run this in PowerShell:
```powershell
-join ((65..90) + (97..122) + (48..57) | Get-Random -Count 64 | ForEach-Object {[char]$_})
```

---

## PHASE 7 — Launch EC2 (Timer starts here)

You are now ready. Everything is prepared. EC2 will be running and ready in about 5 minutes.

### Step 16: Launch EC2 Instance

1. AWS Console → search **EC2** → click it
2. Click **Launch instance**
3. Fill in:
   - **Name:** `meetingmind-server`
   - **AMI:** Ubuntu Server 22.04 LTS → make sure it says **(Free tier eligible)**
   - **Instance type:** `t2.micro` → make sure it says **(Free tier eligible)**
4. **Key pair** → click **Create new key pair**
   - Name: `meetingmind-key`
   - Type: RSA
   - Format: `.pem`
   - Click **Create key pair** — a file downloads automatically
   - Move this file to: `C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem`
5. **Network settings** → click **Edit**
   - Security group name: `meetingmind-sg`
   - Rule 1: SSH, port 22, Source: **My IP** (important — not Anywhere)
   - Click **Add security group rule**:
     - Rule 2: HTTP, port 80, Source: Anywhere
   - Click **Add security group rule**:
     - Rule 3: Custom TCP, port 8000, Source: Anywhere (temporary — for testing)
6. **Storage:** change to `20 GB` (free tier allows up to 30 GB)
7. Click **Launch instance**
8. Click **View all instances** — wait until **Instance state** shows `Running` and **Status check** shows `2/2 checks passed` (takes ~2 minutes)

### Step 17: Allocate an Elastic IP

Without this, your server's IP address changes every time it restarts.

1. EC2 Console → left sidebar → **Network & Security** → **Elastic IPs**
2. Click **Allocate Elastic IP address** → **Allocate**
3. Select the new IP → **Actions** → **Associate Elastic IP address**
4. Instance: select `meetingmind-server` → **Associate**
5. Note your Elastic IP (e.g. `13.235.xx.xx`) — this is your server's permanent address

mine : 52.22.244.241

### Step 18: Fix SSH Key Permissions (Windows)

Open PowerShell **as Administrator**:

```powershell
icacls "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" /inheritance:r
icacls "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" /grant:r "$env:USERNAME:(R)"
mine :
icacls "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" /grant:r "varsha parmar:(R)"
```

### Step 19: SSH Into Your Server

```powershell
ssh -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" ubuntu@YOUR_ELASTIC_IP

mine:  
ssh -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" ec2-user@52.22.244.241

```

Type `yes` when asked about fingerprint.  
You should see: `ubuntu@ip-xx-xx-xx-xx:~$` — you are now inside the server.

---

## PHASE 8 — Server Setup (Run inside EC2)

All commands below are run inside the SSH session on EC2.

### Step 20: Install Docker

```bash
curl -fsSL https://get.docker.com | sh
sudo usermod -aG docker ubuntu
newgrp docker
docker --version
```

mine(as above is not working) :

sudo dnf update -y
sudo dnf install -y docker

sudo systemctl enable docker
sudo systemctl start docker

sudo systemctl status docker
q
docker --version
docker run hello-world
- if not giving permission

sudo usermod -aG docker ec2-user
exit
ssh -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" ec2-user@52.22.244.241
docker run hello-world

### Step 21: Install Docker Compose Plugin

```bash
sudo apt-get install -y docker-compose-plugin
docker compose version
```

mine(docker compose was not found) so i needed to install it:

docker compose version

sudo mkdir -p /usr/local/lib/docker/cli-plugins

sudo curl -SL https://github.com/docker/compose/releases/latest/download/docker-compose-linux-x86_64 \
-o /usr/local/lib/docker/cli-plugins/docker-compose

sudo chmod +x /usr/local/lib/docker/cli-plugins/docker-compose

### Step 22: Install AWS CLI

```bash
sudo apt-get install -y awscli
aws --version
```

mine:
sudo dnf install -y awscli
aws --version

### Step 23: Configure AWS CLI on EC2

```bash
aws configure
```

Enter the same keys as Step 6:
```
AWS Access Key ID: <your key>
AWS Secret Access Key: <your secret>
Default region name: ap-south-1
Default output format: json
```

### Step 24: Install Nginx

```bash
sudo apt-get install -y nginx
sudo systemctl enable nginx
sudo systemctl start nginx
```

mine:
sudo dnf install nginx
sudo systemctl start nginx
sudo systemctl enable nginx

Test: open `http://YOUR_ELASTIC_IP` in your browser — you should see the Nginx welcome page.
http://52.22.244.241

### Step 25: Create App Directory

```bash
mkdir -p ~/meetingmind
```

---

## PHASE 9 — Upload Config Files to EC2

Do these from PowerShell on your **Windows machine** (open a new PowerShell tab, keep the SSH tab open).

### Step 26: Upload docker-compose.prod.yml

```powershell
scp -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" "C:\Users\Varsha Parmar\My-Projects\Fiverr-SAAS\Meeting-MasterMind-AI\docker-compose.prod.yml" ubuntu@YOUR_ELASTIC_IP:~/meetingmind/docker-compose.prod.yml
```
min:
scp -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" "C:\Users\Varsha Parmar\My-Projects\Fiverr-SAAS\Meeting-MasterMind-AI\docker-compose.prod.yml" ec2-user@52.22.244.241:~/meetingmind/docker-compose.prod.yml


### Step 27: Upload Your .env File

```powershell
scp -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" "C:\Users\Varsha Parmar\Desktop\meetingmind-prod.env" ubuntu@YOUR_ELASTIC_IP:~/meetingmind/.env
```

mine:

scp -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" "C:\Users\Varsha Parmar\Desktop\meetingmind-prod.env" ec2-user@52.22.244.241:~/meetingmind/.env

### Step 28: Create the ECR Variables File

Back in your **SSH session** on EC2:

```bash
nano ~/meetingmind/.env.deploy
```

Paste (replace with your actual account number):
```env
ECR_REGISTRY=123456789012.dkr.ecr.ap-south-1.amazonaws.com
ECR_REPOSITORY=meetingmind-backend
IMAGE_TAG=latest
POSTGRES_PASSWORD=SAME_PASSWORD_AS_IN_ENV_FILE
```
mine: 
ECR_REGISTRY=038832651887.dkr.ecr.us-east-1.amazonaws.com
ECR_REPOSITORY=meetingmind-backend
IMAGE_TAG=latest
POSTGRES_PASSWORD=SAME_PASSWORD_AS_IN_ENV_FILE  # real value only in the .env on the server

Save: `Ctrl+O` → Enter → `Ctrl+X`

---

## PHASE 10 — First Deploy

Run all of these inside your **SSH session** on EC2.

### Step 29: Log Docker into ECR

```bash
aws ecr get-login-password --region ap-south-1 \
  | docker login --username AWS --password-stdin \
    123456789012.dkr.ecr.ap-south-1.amazonaws.com
```

mine:
aws ecr get-login-password --region us-east-1 | docker login --username AWS --password-stdin 038832651887.dkr.ecr.us-east-1.amazonaws.com

You should see: `Login Succeeded`

### Step 30: Start All Services

```bash
cd ~/meetingmind
export $(grep -v '^#' .env.deploy | xargs)
docker compose -f docker-compose.prod.yml up -d
```

This pulls your image from ECR and starts the backend + database containers.  
First pull takes 2-5 minutes. Check status:

```bash
docker compose -f docker-compose.prod.yml ps
```

Both `meetingmind-db` and `meetingmind-backend` should show `running`.

### Step 31: Run Database Migrations

```bash
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

You should see migration steps being applied. This creates all your database tables.

### Step 32: Test the API

```bash
curl http://localhost:8000/health
```

If you get a response (any JSON response), your backend is live.

---

## PHASE 11 — Nginx Reverse Proxy

### Step 33: Configure Nginx

```bash
sudo nano /etc/nginx/sites-available/meetingmind
```

Paste this exactly:

```nginx
server {
    listen 80;
    server_name _;

    client_max_body_size 100M;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_connect_timeout 75s;
    }
}
```

Save: `Ctrl+O` → Enter → `Ctrl+X`

```bash
sudo ln -s /etc/nginx/sites-available/meetingmind /etc/nginx/sites-enabled/
sudo rm /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

`nginx -t` must say `syntax is ok`. If it does, test from your browser:  
Open `http://YOUR_ELASTIC_IP` — you should get an API response (not the Nginx welcome page anymore).

above step complete of mine:
sudo nano /etc/nginx/conf.d/meetingmind.conf

add these line

server {
    listen 80;
    server_name _;

    client_max_body_size 100M;

    location / {
        proxy_pass http://localhost:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 300s;
        proxy_connect_timeout 75s;
    }
}

Save with:

Ctrl + O
Enter
Ctrl + X

sudo nginx -t

sudo systemctl enable nginx
sudo systemctl restart nginx

### Step 34: Remove Port 8000 from Security Group

Now that Nginx is routing traffic, close the direct port:

1. EC2 Console → **Security Groups** → `meetingmind-sg` → **Inbound rules** → **Edit inbound rules**
2. Delete the row for port 8000
3. **Save rules**

---

## PHASE 12 — Frontend on Vercel (Free)

### Step 35: Deploy Frontend

1. Go to https://vercel.com → sign up / log in with GitHub
2. Click **Add New Project**
3. Import your `MeetingAI` repository
4. **Root Directory** → click **Edit** → type `frontend` → click outside to confirm
5. Framework: Next.js (auto-detected)
6. **Environment Variables** → Add:
   - Key: `NEXT_PUBLIC_API_URL`
   - Value: `http://YOUR_ELASTIC_IP`
7. Click **Deploy**

Wait ~2 minutes. Vercel gives you a URL like `https://meeting-ai-abc.vercel.app`.

### Step 36: Update CORS on Backend

Back in SSH on EC2, update the .env with your Vercel URL:

```bash
nano ~/meetingmind/.env
```

Find the `CORS_ORIGINS` line and change it to:
```env
CORS_ORIGINS=["https://meeting-ai-abc.vercel.app","http://localhost:3000"]
```

Restart the backend:
```bash
docker compose -f docker-compose.prod.yml restart backend
```

---

## PHASE 13 — Test End to End

### Step 37: Full Flow Test

1. Open your Vercel URL in the browser
2. Register a new account
3. Create a workspace
4. Upload `backend/sample_meeting.wav` (the test file in your repo)
5. Wait 2-5 minutes
6. Refresh the meeting — you should see a transcript and summary

If this works, your deployment is complete.

---

## PHASE 14 — GitHub CI/CD Secrets (for auto-deploy on git push)

### Step 38: Add Secrets to GitHub

Go to `https://github.com/varshaparmar22/MeetingAI` → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**

Add each of these:

| Secret Name | Value |
|-------------|-------|
| `AWS_ACCESS_KEY_ID` | From your IAM CSV |
| `AWS_SECRET_ACCESS_KEY` | From your IAM CSV |
| `AWS_REGION` | `ap-south-1` |
| `ECR_REPOSITORY` | `meetingmind-backend` |
| `ECR_REGISTRY` | `123456789012.dkr.ecr.ap-south-1.amazonaws.com` |
| `EC2_HOST` | Your Elastic IP |
| `EC2_USER` | `ubuntu` |
| `EC2_SSH_KEY` | Open `meetingmind-key.pem` in Notepad, copy entire contents including the `-----BEGIN...` and `-----END...` lines |

After this, every `git push origin main` will automatically build, push to ECR, and redeploy on EC2.

---

## Important: Stop EC2 When Not Using It

During development, stop the instance to save your free tier hours:

1. EC2 Console → your instance → **Instance state** → **Stop instance**

To start it again: **Instance state** → **Start instance**

Your Elastic IP stays the same. Your data is preserved. Only the running hours are paused.

---

## Troubleshooting

**Backend container not starting:**
```bash
docker compose -f ~/meetingmind/docker-compose.prod.yml logs backend
```

**Out of memory (t2.micro has only 1 GB RAM) — add swap:**
```bash
sudo fallocate -l 1G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

**Database tables missing:**
```bash
docker compose -f ~/meetingmind/docker-compose.prod.yml exec backend alembic upgrade head
```

**Check what's running:**
```bash
docker compose -f ~/meetingmind/docker-compose.prod.yml ps
docker stats --no-stream
```

**Re-deploy manually after a code change:**
```bash
cd ~/meetingmind
aws ecr get-login-password --region ap-south-1 | docker login --username AWS --password-stdin 123456789012.dkr.ecr.ap-south-1.amazonaws.com
export $(grep -v '^#' .env.deploy | xargs)
docker compose -f docker-compose.prod.yml pull backend
docker compose -f docker-compose.prod.yml up -d --no-deps backend
docker compose -f docker-compose.prod.yml exec backend alembic upgrade head
```

---

## Deployment Checklist

**Free steps (do these first):**
- [ ] Step 1-3: AWS account + billing alert + region set
- [ ] Step 4-6: IAM user created + AWS CLI configured + `aws sts get-caller-identity` works
- [ ] Step 7-8: S3 bucket created + `aws s3 ls` shows it
- [ ] Step 9: ECR repository created + URI copied
- [ ] Step 10-13: Docker image built + pushed to ECR + visible in console
- [ ] Step 15: Production .env file prepared on Desktop

**EC2 steps (timer starts here):**
- [ ] Step 16-17: EC2 launched + Elastic IP attached
- [ ] Step 18-19: SSH key permissions fixed + SSH connection works
- [ ] Step 20-25: Docker, Docker Compose, AWS CLI, Nginx installed
- [ ] Step 26-28: docker-compose.prod.yml + .env + .env.deploy uploaded to EC2
- [ ] Step 29-32: ECR login + `docker compose up` + migrations + `/health` responds
- [ ] Step 33-34: Nginx configured + port 8000 removed from security group
- [ ] Step 35-36: Vercel deployed + CORS updated + backend restarted
- [ ] Step 37: End-to-end test passes (register → upload → transcript appears)
- [ ] Step 38: GitHub secrets added (CI/CD auto-deploy working)


mine: when connection close ssh.

open cmd as aadmin and ssh -i "C:\Users\Varsha Parmar\.ssh\meetingmind-key.pem" ec2-user@52.22.244.241 