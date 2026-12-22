# Free 24/7 Cloud Deployment Guide (Render — Zero Credit Card Required)

**BazaarSense** is pre-configured with a production multi-stage [Dockerfile](Dockerfile) and [render.yaml](render.yaml) so it runs 24/7 on **Render.com's Free Web Service** (with React + FastAPI + WebSocket + Tesseract OCR + SQLite + NSE India live feeds all in one container!).

## Option 1: Deploy to Render.com (Recommended — Free, No Card Needed)

1. **Push this folder to a GitHub repository:**
   ```bash
   cd /Users/jayjain/.gemini/antigravity/scratch/india-paper-trading
   git init
   git add .
   git commit -m "BazaarSense India Paper Trading, Options F&O & ML Ensemble"
   git branch -M main
   git remote add origin https://github.com/<YOUR-USERNAME>/bazaarsense-india.git
   git push -u origin main
   ```

2. **Deploy on Render:**
   - Go to https://dashboard.render.com → click **New +** → **Blueprint** (or **Web Service**).
   - Connect your `bazaarsense-india` GitHub repo.
   - Render automatically detects **`render.yaml`** (`plan: free`, `region: singapore` — closest to India for low latency!).
   - Click **Apply / Deploy Web Service**.
   - In ~3 minutes you get a permanent free HTTPS link like:
     `https://bazaarsense-india.onrender.com`

3. **Share with any device!**
   - Works 24/7 on phones, tablets, and laptops even when your Mac is turned off.
   - Uploaded CSV/Excel portfolios & paper trades stay shared across all connected devices.

> **Free-tier caveat:** Render free web services spin down after ~15 minutes of inactivity and wake up in ~25–40s on the next visit. Also, free-tier ephemeral disks reset on redeploy (for permanent multi-month trade history, optionally attach a free Turso/Neon/Supabase Postgres DB later — let me know if you want that!).

## Option 2: Hugging Face Spaces (Always-Free Docker, 16GB RAM!)

1. Create a new **Docker Space** (Public or Private) at https://huggingface.co/spaces.
2. Push this exact repo — Hugging Face auto-builds `Dockerfile`.
3. Set Space variable `PORT=7860` (matching HF Spaces' default port).

## Option 3: Railway / Fly.io

Both detect `Dockerfile` automatically:
- **Fly.io**: `fly launch` → `fly deploy`
- **Railway**: Connect GitHub repo → deploy automatically
