# Putting MemoryMesh online

Four free accounts, about 30 minutes. At the end you have a public link that
works on any phone.

```
 Judge's phone ──► Vercel (the website) ──/api──► Render (the Python API) ──► Neon (PostgreSQL)
                   free, always on                 free, sleeps after 15 min      free, sleeps when idle
```

- **Vercel** serves the React website and forwards every `/api/...` request to
  Render (see `web/vercel.json`), so the browser only ever talks to one address.
- **Render** runs `api.py`, the same code as on your laptop (see `render.yaml`).
- **Neon** stores the memory. Render's free disk is wiped on every restart, so
  memory can't live in a SQLite file there.

**Secrets rule:** the database address and any AI key are typed ONLY into the
Render dashboard (and, optionally, your own `.env`). Never into code, never into
chat, never into GitHub.

---

## Step 1: GitHub (where the code lives)

1. Sign up at **github.com** (skip if you have an account).
2. Click **+** (top right) → **New repository**.
   - Name: `memorymesh`
   - **Private** is fine (Render and Vercel can read private repositories).
   - Do NOT tick "Add a README" (the project already has one).
3. Click **Create repository** and copy the address it shows, like
   `https://github.com/<your-name>/memorymesh.git`.
4. Tell Claude that address. Claude connects the project and pushes the code
   (Git may open a browser window once to sign you in: sign in yourself).

## Step 2: Neon (the database)

1. Sign up at **neon.tech** ("Sign up with GitHub" is easiest).
2. Create a project:
   - Name: `memorymesh`
   - Region: **AWS Asia Pacific (Singapore)**, the same region as Render below.
   - PostgreSQL version: the default.
3. On the project dashboard click **Connect**. Copy the **connection string**
   (it starts with `postgresql://` and contains a password).
   - Pooled or not doesn't matter: MemoryMesh switches to the direct address itself.
4. Keep this tab open. Don't paste the string anywhere except the two places below.
5. Optional, to test the database from your laptop: open `.env` and add a line
   `MEMORYMESH_TEST_DATABASE_URL=<paste here>`. Then tell Claude "test Postgres".

## Step 3: Render (the API)

1. Sign up at **render.com** with **GitHub**, and allow it to see the
   `memorymesh` repository.
2. Click **New +** → **Blueprint** → pick `memorymesh` → **Connect**.
   Render reads `render.yaml` and shows one service: `memorymesh-api`.
3. It asks for two values:
   - `DATABASE_URL`: paste the Neon connection string.
   - `LLM_API_KEY`: leave **empty** (the rules work without AI). You can add a
     Groq key later in Settings → Environment.
4. Click **Apply**. The first build takes a few minutes.
5. When it says **Live**, open its address + `/health`, e.g.
   `https://memorymesh-api-rllx.onrender.com/health`. You should see
   `{"status":"ok","storage":"postgres"}`.
6. **Copy the service's address** (top of its page). If it is not exactly
   `https://memorymesh-api-rllx.onrender.com`, tell Claude: `web/vercel.json` must point at it.

## Step 4: Vercel (the website)

1. Sign up at **vercel.com** with **GitHub**.
2. **Add New…** → **Project** → import `memorymesh`.
3. Set **Root Directory** to `web` (click Edit next to it). Vercel then detects
   Vite by itself. No environment variables are needed.
4. Click **Deploy**. After about a minute you get a link like
   `https://memorymesh-xxxx.vercel.app`.
5. Open it on your phone. The first visit may show **😴 Waking up the server…**
   for up to a minute (Render's free plan sleeps). That's expected.

## Step 5: Check it (Claude can do this with you)

- Story mode plays to the end; the summary appears.
- Chat: "I moved to Pune last week" appears in the memory.
- Two browsers (phone and laptop) have separate memories.
- Results section shows the benchmark.

---

## Good to know

- **Free plan limits.** Render sleeps after 15 minutes without visitors; while
  the page is open it pings `/health` every 10 minutes to stay awake. Neon's free
  plan has a monthly compute allowance; `/health` never touches the database, so
  an idle database can sleep.
- **Before a live presentation:** open the link 2 minutes early so the server is
  awake. For a room with bad Wi-Fi, use the local version (`DEMO.md`).
- **Rate limits:** one address may send 60 changes and 600 requests per minute;
  more get a friendly "please wait" message. Change them in Render's
  Environment settings (`MEMORYMESH_WRITES_PER_MINUTE`, `MEMORYMESH_READS_PER_MINUTE`).
- **Updating:** push to GitHub; Render and Vercel redeploy by themselves.
- **Something wrong?** Render → `memorymesh-api` → **Logs** shows the server's
  messages. Vercel → project → **Deployments** shows build logs.
