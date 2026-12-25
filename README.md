# CTF Platform

Runs capture the flag events: teams, challenges, hints, files, a scoreboard and certificates.

- `backend`: the API, in Python with FastAPI and MongoDB
- `frontend`: the website, in Next.js

## Run it on your computer

With Docker: `docker compose up --build`, then open http://localhost:3000.

Without Docker you need Python 3.12, Node 22 and MongoDB. In one terminal:

    cd backend
    python -m venv .venv
    .venv\Scripts\activate          (on Mac or Linux: source .venv/bin/activate)
    pip install -r requirements.txt
    python seed.py --running        (a sample event; prints the password it made)
    uvicorn app.main:app --reload

And in another:

    cd frontend
    npm install
    npm run dev

## Put it online

1. **Backend on Render.** New, Blueprint, and choose this repository. Fill in:
   `MONGODB_URL` (from MongoDB Atlas), `FRONTEND_URL` (your website address),
   `SUPERADMIN_EMAIL` and `SUPERADMIN_PASSWORD` (your own first account).
   `RESEND_API_KEY` is optional; without it the site sends no email, so forgotten
   passwords cannot be reset. Render makes `JWT_SECRET` for you.
2. **Website on Vercel.** Choose `frontend` as the root directory and set `API_URL` to
   the address of the backend, such as `https://ctf-backend.onrender.com`.
   Deploy again whenever you change it.
3. Sign in with the administrator account and make an event under Organise.

The browser only talks to the website, which passes `/api/v1` on to the backend. So
`ALLOWED_ORIGINS` can stay empty. All settings are explained in `.env.example`.

## Running an event

Make the event, add categories and challenges, and publish the challenges. Press Open
registration. The event starts and ends by itself at the dates you set, or when you press
Start now and End now. Freezing the scoreboard hides later points from players, while their
flags keep counting. When it is over, make the certificates.

Organisers and authors cannot compete, because they can see hidden challenges.

## Tests

    cd backend
    pip install -r requirements-dev.txt
    python -m pytest

They use an in-memory database. Set `TEST_MONGODB_URL` to use a real one.
