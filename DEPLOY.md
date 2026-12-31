# Deploy TerraWatch AI (Render, free tier)

No secrets or environment variables are needed.

## Option A — Blueprint (recommended)
1. Render dashboard → **New** → **Blueprint**
2. Connect GitHub repo `Ashith-1326/TerraWatch-AI`, branch `main`
   - If the repo does not appear, grant Render's GitHub app access to this repo.
3. Render reads `render.yaml`: one **free** Python web service `terrawatch-ai`,
   build `pip install -r requirements.txt`,
   start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`,
   health check `/api/health`.
4. Apply. If the name `terrawatch-ai` is taken, use `terrawatch-ashith`.
5. Verify: live URL loads, `/api/health` returns `{"status":"ok",...}`,
   run the Western Ghats sample analysis end to end.

## Option B — Manual web service
New → Web Service → same repo → Runtime Python → Plan **Free** →
build/start commands as above → Health Check Path `/api/health`.

## After live
- Set the GitHub repo homepage to the live URL.
- Add the live link to README top.
- Free tier sleeps after inactivity; first visit can take ~50s to wake.
- SQLite history is ephemeral on Render free (resets on redeploy/restart).
