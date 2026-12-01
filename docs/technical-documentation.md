# BarangAI technical documentation

Version documented: the working tree of 28 November 2026, on top of commit `5d3793b` (the code on GitHub `main`, merged as `e8f7197`). Parts marked **(not yet on GitHub)** are in this checkout but not committed: the administrator Accounts page, account bans and migration 0013.

## 1. Overview

BarangAI is an incident-reporting system for Philippine barangays. Residents photograph a local problem, such as a flood, a fallen tree or exposed wiring. The app fills in the category, a description and the location, and the resident checks them before sending. Barangay staff then verify the report and move it through a fixed status path until it is resolved. Administrators see every barangay and manage accounts.

Design principles:

- **People decide, the AI assists.** The model's prediction, the resident's category and the staff-verified category are stored as three separate fields. Residents review every auto-filled value, and staff verify every report.
- **Permissions live in the API.** FastAPI alone decides who can see or change each report and photo.
- **Privacy by default.** Photos are kept outside public folders. Faces and licence plates are blurred and metadata is removed before storage.
- **Nothing is sent automatically to outside offices.** Staff may record coordination with another agency, but the system never forwards reports.
- **No paid services.** External services are optional, and the app works offline from the cloud with reduced AI.

## 2. Technical requirements

### 2.1 Hardware and hosting

Since 3 November 2026 the system runs locally. One laptop serves the website, API, database and private photos. Staff use the laptop's browser, and residents use an Android app over the same Wi-Fi.

| Item | Requirement |
| --- | --- |
| Server | A Windows laptop. 8 GB RAM works; the Android build may need Gradle memory caps. |
| Network | A trusted Wi-Fi network or phone hotspot shared by the laptop and phones. Traffic is plain HTTP on the local network. |
| Resident devices | Android phones with the BarangAI app (portrait-only on phones). |
| Staff devices | A desktop browser on the laptop, or a phone browser with the mobile layout. |
| Internet (optional) | Needed for Cloudflare photo descriptions, OpenStreetMap street names and map tiles. Without it the local checker picks the category and pins can be typed as coordinates. |

### 2.2 Software

| Layer | Requirement |
| --- | --- |
| API runtime | Python 3.12 or later |
| Web build | Node.js 22 |
| Database | SQLite for the local deployment (`barangai-dev.db`). PostgreSQL is supported, and was verified on PostgreSQL 16 in Docker and on Supabase. |
| Android build | JDK 21, Android SDK platform 36, Gradle 8.14 |
| AI extras | `onnxruntime`, `numpy`, `opencv-python-headless` (the `ai` extra) |

### 2.3 Optional configuration

| Variable | Purpose |
| --- | --- |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_WORKERS_AI_TOKEN` | Enable the vision model, chatbot answers and the staff brief wording (Workers Free allocation only) |
| `GEOCODER=nominatim`, `GEOCODER_CONTACT` | Street names from OpenStreetMap Nominatim |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI` | Resident Google sign-in (off in phone/LAN mode) |
| `MAX_REPORTS_PER_DAY`, `MAX_ADDENDA_PER_DAY`, `MAX_PREVIEWS_PER_DAY`, `MAX_SIGNUPS_PER_HOUR` | Abuse limits counted in the database |
| `OPERATOR_NAME`, `PRIVACY_CONTACT` | Operator details on the Terms and Privacy pages |

### 2.4 Non-functional requirements

| Concern | How it is met |
| --- | --- |
| Security | argon2 password hashing; HttpOnly session cookie plus CSRF token; role and barangay checks on every route; another resident's report returns 404 |
| Privacy | Photos stored outside the web root; EXIF and GPS metadata removed; faces (YuNet) and licence plates (LPD-YuNet) blurred before storage and before any cloud call; emails, phone numbers and report IDs masked before chat text leaves the server |
| Abuse limits | Per-account rate limits plus daily caps counted in the database (`usage.py`) for sign-ups, previews, reports, additions and Cloudflare calls |
| Cost | No paid API use or automatic billing; Cloudflare is limited to the Workers Free allocation |
| Usability | English and Filipino (everyday Taglish); phone-first resident screens; light and dark themes; animation turned off under `prefers-reduced-motion` |
| Reliability | Each AI part has a fallback: the local checker replaces Cloudflare, a fixed reply replaces the chatbot, and a template replaces the staff brief |

## 3. Components

### 3.1 Repository layout

| Path | Component |
| --- | --- |
| `apps/api` | FastAPI back end: `barangai/` package, Alembic migrations (`0001`–`0013`), tests, tools |
| `apps/api/models` | ONNX models: `mobileclip2-s0` (category checker), `yunet` (faces), `lpd_yunet` (licence plates) |
| `apps/api/data` | GeoJSON barangay boundaries: 75 in Dasmariñas, 13 around DLSU Taft |
| `apps/api/tools` | Evaluation and export scripts: `evaluate_ai.py`, `evaluate_faces.py`, `evaluate_grouping.py`, `export_checker.py`, `export_boundaries.py` |
| `apps/web` | Vite + React single-page app in feature folders |
| `apps/mobile` | Capacitor Android shell that loads the site from the laptop |
| `deploy/start-local.ps1` | Local launcher (`-Lan` for phones) |
| `ml/`, `models/` | Old EfficientNet classifier, frozen and unused |
| `docs/` | Architecture, API, feature status, mobile, evaluation and deletion guides |

### 3.2 Back-end modules (`apps/api/barangai`)

| Module | Responsibility |
| --- | --- |
| `main.py` | App setup, routing, serving the built website from the same origin |
| `auth.py`, `google_auth.py` | Password and Google sign-in, sessions, CSRF, preferences |
| `accounts.py` | Password change, self-service account deletion, deletion requests |
| `admin.py` **(not yet on GitHub)** | Administrator Accounts routes: create, move, reset password, ban, delete |
| `reports.py`, `workflow.py` | Report submission, listing, detail, status transitions and staff actions |
| `media.py`, `privacy.py` | Image cleaning, resizing, metadata removal, face and plate blurring, private storage |
| `ai.py`, `vision.py`, `checker.py` | Report AI: Cloudflare vision model plus the MobileCLIP2-S0 checker |
| `geo.py` | Reverse geocoding through Nominatim |
| `barangays.py` | Placing reports in barangays from GeoJSON boundaries in plain Python |
| `cases.py`, `duplicates.py` | Grouped incidents, "I see this too" and duplicate suggestions (`duplicates.py` frozen) |
| `trust.py` | Staff-only photo hints: pin far from the photo's GPS, old photo, missing details |
| `priority.py` | Staff-only suggested priority with reasons |
| `brief.py` | Kap's daily staff brief, counted in SQL |
| `chat.py` | Resident chatbot (Kap) |
| `points.py` | Points, barangay reward shops, single-use codes |
| `notifications.py` | In-app notifications |
| `usage.py`, `body_limit.py` | Abuse caps and request size limits |
| `delete_report.py`, `bootstrap_staff.py`, `seed_demo.py` | Command-line tools for operators and demos |

### 3.3 Front end (`apps/web/src/features`)

React 19, React Router 7, TanStack Query, Tailwind CSS 4 with shadcn/ui and Radix, Leaflet maps, Recharts, Motion and the bundled Nunito font.

| Folder | Screens |
| --- | --- |
| `auth` | Sign-in and sign-up with the animated Kap mascot |
| `home` | Resident Home |
| `reports` | Multi-step report form, map picker, report list and detail, status journey, photo viewer, deletion panels |
| `community` | Shared map of accepted cases |
| `chat` | Chat with Kap |
| `rewards` | Points balance, barangay shops, codes |
| `notifications` | Updates |
| `account`, `legal` | Settings, Terms, Privacy |
| `staff` | Staff desk: overview, report queue, map, updates, rewards desk, barangay filter |
| `admin` **(not yet on GitHub)** | Accounts page |

Resident routes: `/home`, `/report`, `/reports`, `/reports/:id`, `/community`, `/updates`, `/help`, `/rewards`. Staff and administrator routes: `/desk`, `/desk/reports`, `/desk/reports/:id`, `/desk/map`, `/desk/updates`, `/desk/rewards`, `/desk/accounts`.

### 3.4 Android app (`apps/mobile`)

The Android app is a Capacitor 8 shell (`com.barangai.app`). It loads the website from the laptop, so there is one origin and cookie sign-in keeps working. It adds native GPS, which browsers refuse on plain HTTP. On first launch it asks for the laptop's address and remembers it. Website changes reach phones after a rebuild and an app reload; only changes under `apps/mobile` need a new APK.

## 4. Features

### 4.1 Roles

| Role | Can do |
| --- | --- |
| Resident | Submit reports, add details, track status, join cases ("I see this too"), chat with Kap, earn and spend points, request deletion, delete own account |
| Staff | Work on their own barangay's reports: verify, change status with a description, record actions, group cases, decide deletion requests, manage the barangay's rewards and honour codes |
| Administrator | Everything staff can do, in all barangays, plus delete reports outright and manage accounts **(Accounts page not yet on GitHub)**: create staff and administrators, move staff, reset passwords, ban, and delete any account except their own |

### 4.2 Reporting with AI assistance

1. The resident takes a photo or picks one from the gallery. The browser shrinks it to 1,600 px.
2. The server cleans the photo, blurs faces and plates, and removes metadata, reading the capture time and GPS first.
3. A Cloudflare vision model (Mistral Small 3.1 24B) suggests a category, writes a description of that photo and lists hazard flags. The local MobileCLIP2-S0 checker cross-checks the category and stands in when Cloudflare is down.
4. If nothing looks broken, the AI still picks the closest category but marks it "AI unsure · please check".
5. The location comes from the photo's GPS, then the phone's GPS, with an OpenStreetMap street name. The pin can be moved by hand.
6. Before sending, the app checks for the resident's own open report or a neighbour's open case nearby, and offers to add the photo to it instead.
7. The Review step shows a disclaimer and a required tick while any AI or GPS value is still in use.

Categories: flooding, fallen trees, broken streetlights, exposed wiring, potholes, uncollected garbage, damaged signage, other.

### 4.3 Status workflow

```mermaid
stateDiagram-v2
  state "Under Verification" as UnderVerification
  state "In Progress" as InProgress
  [*] --> Pending
  Pending --> UnderVerification: staff start checking
  UnderVerification --> Accepted: verified category required
  UnderVerification --> Rejected: reason from a fixed list
  Accepted --> InProgress
  InProgress --> Resolved
```

Every status change needs a description, which residents see together with the status history. Rejection needs one of seven fixed reasons. Residents never see staff IDs, coordination notes or automatic logs.

### 4.4 Staff tools

- Queue with filters, category counts, a seven-day trend and an incident map with barangay borders
- **Barangay jurisdiction:** the server places each report from its pin. Staff only see their own barangay, and pins outside every boundary go to administrators.
- **Grouped cases:** staff confirm reports as one incident, and the group shares one status. Duplicates are suggested from checker embeddings within a per-category radius.
- **Suggested priority (staff only):** based on severity, hazards, how many residents reported it and how recent it is, with reasons shown. It only reorders the queue if staff choose that sort.
- **Photo hints (staff only):** pin far from the photo's GPS, old photo, future date, no camera details. These never block a report.
- **Kap's daily brief:** counts come from SQL. The AI only rewords them, and any wording with a different number is replaced by a template.
- Notifications for new reports, added details and deletion requests

### 4.5 Community, points and chat

- **Community map:** accepted cases shown without photos, descriptions, names or AI hazard flags
- **Points:** 25 when a report is accepted, 10 when it is resolved, plus 5 for the first reporter in a group, for at most 5 rewarded reports a day. 5 points equal ₱1 in value. Points are spent in any barangay's shop for a single-use code that expires in 30 days and is refunded if unused. The app moves no money.
- **Chat with Kap:** the model judges whether a message is about the app and either answers as Kap or gives a fixed refusal. Report status always comes from the database, never from the model.

### 4.6 Privacy and account features

- Terms and Privacy pages in English and Filipino, with agreement recorded at sign-up
- Password change; administrator or command-line reset (there is no email service)
- Resident deletion requests decided by barangay staff; self-service account deletion
- Operator deletion command with a dry-run, exact confirmation and an append-only receipt
- Theme (system, light, dark) and language saved on the account

## 5. Architecture

### 5.1 System view (current local deployment)

```mermaid
flowchart LR
  subgraph Phones
    AND[Android app<br/>Capacitor shell + native GPS]
  end
  subgraph Laptop
    BR[Staff browser]
    API[FastAPI + Uvicorn<br/>serves website and /api]
    WEB[Built React site<br/>apps/web/dist]
    DB[(SQLite<br/>barangai-dev.db)]
    MED[Private photos<br/>private_media/]
    ONNX[ONNX models<br/>MobileCLIP2-S0, YuNet, LPD-YuNet]
  end
  AND -- Wi-Fi, same origin, cookie + CSRF --> API
  BR --> API
  API --> WEB
  API --> DB
  API --> MED
  API --> ONNX
  API -. cleaned photo, chat text .-> CF[Cloudflare Workers AI<br/>optional]
  API -. pin rounded to ~11 m .-> OSM[OpenStreetMap Nominatim<br/>optional]
```

The browser never reads a photo file directly. It only receives authenticated `/reports/{id}/image` responses after the API has checked permissions.

### 5.2 Report AI pipeline

```mermaid
flowchart TD
  P[Photo from camera or gallery] --> S[Browser shrinks to 1,600 px]
  S --> C[Server: rotate, resize, read EXIF]
  C --> B[Blur faces YuNet + plates LPD-YuNet]
  B --> X[Remove metadata, store privately]
  B --> V{Cloudflare configured?}
  V -- yes --> VM[Vision model: category, description, hazards]
  V -- no --> CK
  VM --> CK[MobileCLIP2-S0 checker cross-checks]
  CK --> R[Suggestion with source: agreed / vision / checker]
  R --> U[Resident reviews and edits]
  U --> ST[Staff verify]
```

### 5.3 Data model

```mermaid
flowchart LR
  BARANGAY -- contains --> REPORT
  BARANGAY -- assigns staff --> USER
  BARANGAY -- offers --> REWARD
  USER -- submits --> REPORT
  USER -- owns --> LOGIN_SESSION
  USER -- links --> OAUTH_IDENTITY
  USER -- receives --> NOTIFICATION
  USER -- earns --> POINT_ENTRY
  USER -- redeems --> VOUCHER
  REWARD -- issues --> VOUCHER
  CASE -- groups --> REPORT
  REPORT -- status history --> REPORT_EVENT
  REPORT --> STAFF_ACTION
  REPORT --> REPORT_ADDENDUM
  REPORT --> DUPLICATE_SUGGESTION
  REPORT --> DELETION_REQUEST
```

Each arrow is a one-to-many relationship. There are 16 tables in `models.py`, created through Alembic migrations `0001`–`0013`. A report keeps `model_category`, `resident_category` and `verified_category` as separate columns. `USAGE` holds the database-counted abuse caps.

### 5.4 Security model

- Every route checks the role and, for staff, the report's barangay. Reports a caller may not see answer 404, so their existence is not revealed.
- POST, PUT, PATCH and DELETE need the `X-CSRF-Token` header to match the readable cookie.
- A banned account gets 403 on sign-in and on every signed-in route **(not yet on GitHub)**.
- OpenAPI `/docs` is only available in development.

The full route list is in [api.md](api.md).

## 6. Results

All results come from synthetic accounts, incidents and photos. No user study or field evaluation has been done yet, and no accuracy figure exists for the report AI.

### 6.1 Automated tests

| Date | API tests | Web tests | Other |
| --- | --- | --- | --- |
| 28 Nov 2026 (this working tree) | 354 passed, 0 failed (3 min 27 s) | Not run for this document | — |
| 3 Nov 2026 | 212 passed, 1 skipped | 60 passed | Typecheck and production build passed |
| 2 Nov 2026 | 205 passed, 1 skipped | 54 passed | Migration 0009 upgraded and downgraded with rows kept |
| 29 Oct 2026 | 123 passed | 34 passed | Build passed |
| 20 Oct 2026 | 90 passed | 18 passed | 10 ML tests; real-browser smoke test at 390×844 |

Test files: 23 API test modules (auth, admin, reports, workflow, cases, duplicates, barangays, points, chat, privacy and storage, hardening, and more) and 16 web test files.

### 6.2 Measured component results

| Component | Result | Limits |
| --- | --- | --- |
| Face blurring (YuNet), 3 Nov 2026 | In 329 of 330 held-out cases, at least 70% of the face was blurred (synthetic faces pasted on 27 public scene photos, 15 size, tilt and turn conditions). The old Haar cascade managed 183. Across 60 scene photos YuNet drew 4 boxes, all on faces; Haar drew 6, all on wires, poles or bark. | Pasted faces are easier than real ones. Real profiles, backs of heads and crowds were not tested. |
| Plate blurring (LPD-YuNet), 4 Nov 2026 | Found 67 of 72 drawn Philippine-style plates, with no false boxes on drawn signs and wires | Real plates not measured. The model was trained on Chinese plates. |
| Category checker | The ONNX export matches PyTorch exactly; about 70 ms per photo locally | 0.5 cutoff not calibrated; accuracy not measured |
| Vision model (Cloudflare) | Live calls on 28 Oct 2026: about 5 neurons and 2 s per photo; descriptions in English and Filipino; an intact road correctly came back "AI unsure" | Prompts untuned; no accuracy measured |
| Barangay jurisdiction | With the 75 Dasmariñas barangays loaded, a Salawag staff account saw 2 of 15 synthetic reports and an administrator saw all 15 | Boundaries not checked against barangay staff's own maps |
| PostgreSQL and storage | Docker PostgreSQL 16: migrations kept legacy rows, photos were EXIF-stripped and owner-only, data survived a restart. Live Supabase: private bucket, TLS 1.3, other residents denied (404). | Hosted on Render with a new Supabase project from 30 Nov 2026; hosted flows not yet re-checked |

### 6.3 Not yet measured

- Accuracy of the report AI: run `apps/api/tools/evaluate_ai.py` on labelled photos, keeping tuning and test photos apart
- Duplicate and grouping accuracy (0.85 similarity cutoff, search radii): `apps/api/tools/evaluate_grouping.py`
- Priority weights, abuse-limit defaults and photo-hint thresholds (all starting values)
- Usability study with residents and staff (blank materials in [evaluation.md](evaluation.md))
- Camera, GPS and install checks on physical phones; human review of the Filipino wording; legal review of the Terms and Privacy pages

## 7. Running it

```powershell
npm --prefix apps/web run build
.\deploy\start-local.ps1 -Lan
```

Staff open `http://127.0.0.1:8000` on the laptop, and residents enter the printed Phone address in the Android app. Building the APK, firewall rules and demo accounts are covered in [mobile.md](mobile.md).
