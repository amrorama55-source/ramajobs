# Remote Job Radar — Rama Khaled Amro

Automated remote job tracker tailored to Rama's CV:
- **Target Roles:** AI Trainer, Content Evaluator, Data Labeling/Annotation, Prompt Engineering, Fact-Checking, Bilingual (AR/EN) QA, Remote Operations, Data Entry, Non-Voice Customer Support.
- **Filters:**
  - **No Phone Calls** (excludes call centers, phone support, cold calling, telemarketing).
  - **Jordan / MENA / Worldwide Eligible** (excludes US-only, UK-only, EU-only, Canada-only).
  - **High Match Score (90%+)** based on CV skills.
- **Sources:** Remotive, RemoteOK, Jobicy, Himalayas, WeWorkRemotely.

## Setup on GitHub (Free & Automatic every 4 hours)
1. Create a new GitHub repository and push the contents of `remote-job-radar/`.
2. Go to **Settings → Secrets and variables → Actions → New repository secret** and add:
   - `EMAIL_SENDER`: Your Gmail address (e.g. `amrorama55@gmail.com`)
   - `EMAIL_PASSWORD`: A **Gmail App Password** (Google Account → Security → 2-Step Verification → App passwords)
   - `EMAIL_RECEIVER`: `amrorama55@gmail.com`
   - *(Optional)* `TELEGRAM_BOT_TOKEN` & `TELEGRAM_CHAT_ID` if you also want Telegram alerts.
3. Go to **Actions → Remote Job Radar → Run workflow** to test immediately.
