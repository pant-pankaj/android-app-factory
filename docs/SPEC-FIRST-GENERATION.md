# Specification-first app generation

Each client's app is designed around that client's brief. The Factory keeps one reliable
*method* (brief → specification → checks → approval → project) but imposes no shared
starter screen, palette, navigation, dependency set or permission list.

## Flow

1. **Brief** (dashboard step 1, `POST /api/specs`): purpose, problem, audience, features
   (with the device features and data each needs), roles, journeys, data entities, brand
   (colours, personality, font, theme modes), phones, connectivity, backend, sign-in,
   sensitive data, languages, the team that maintains the app, later platforms,
   analytics, monetization. Two contrasting sample briefs live in
   `backend/app/specs/samples/` and load from the dashboard.
2. **Specification** (`backend/app/specs/decide.py`): every choice records its reason.
   - Technology: each supported technology is scored against the brief (team skills,
     reuse of a web app, low-end phones, offline use, device features, brand, later iOS,
     web or desktop). The best score wins; an admin can choose another one only with a
     written reason, which is kept in `TECH_STACK.md`.
   - Architecture: complexity, pattern, data strategy (local only, offline-first sync,
     network-first cache, network only), navigation (single screen, bottom tabs, drawer
     or home list) and state management.
   - Dependency plan: one entry per need the brief creates. Each technology's catalogue
     (`catalog.py`) says whether that need is built into the platform (no package),
     added automatically (pinned or framework-matched) or needs client-side setup
     (keys, Firebase projects), which is recorded but not added. No analytics, ads or
     tracking SDK appears unless the brief asks for it.
   - Permissions: derived from the dependency plan and tied to the features that need
     them. Photo picking uses the system picker, so no media permission is requested.
   - Design tokens (`tokens.py`): palette, type scale, radii, spacing, touch target and
     motion from the client's colours and personality; text colours are adjusted until
     they meet WCAG AA and every pair is recorded.
   - Tests and release gates for every feature, journey, screen, runtime permission,
     sensitive entity and added package.
3. **Eight linked files** (`render.py`): IDs live in one file each (F, R, J, S in
   APP_SPEC; ADR in ARCHITECTURE; D in TECH_STACK; E in DATA_AND_API; P in
   SECURITY_PRIVACY; T in TEST_PLAN) and every mention links to its definition, so a
   feature can be followed to its screen, packages, permissions, data and tests.
4. **Checks** (`consistency.py`): every feature has a screen and a test; every package and
   permission is tied to a feature; every entity is classified for privacy; technology
   and SDK levels match across files; contrast passes; every link resolves and each file
   mentions the IDs it is responsible for. A draft with problems cannot be approved.
5. **Difference check** (`difference.py`): compares the draft with approved specs of
   earlier apps. A single shared trait (for example the same technology) is normal and
   never flagged. Matching on several traits at once (technology, dependency set, look,
   navigation and screens, permissions) or a near-identical name or purpose raises a
   finding that needs a written reason before approval, or a changed brief. The aim is
   that each app genuinely fits its own client; it does not try to hide who built it.
6. **Approval** (`POST /api/specs/{id}/approve`), then **create the app** with `spec_id`.
   A new repository receives the eight files at its root (where the repository check
   in `repo_check.py` expects them), the specification itself in `.factory/spec.json`, a
   README that links them, and a project generated from the specification: theme files
   from the tokens, one labelled placeholder per screen in the chosen navigation, exactly
   the planned packages and exactly the permissions in the register. The project is on
   by default so the repository can build a signed APK or AAB straight away; set
   `include_scaffold: false` for the files alone. The generated project is checked
   against the specification before the repository is created. A specification
   produces one app only. All projects target and compile against API 36; the native
   project is Kotlin with the Android Gradle Plugin 9.2.

## What is still developer work

Feature logic, data access and API calls are implemented against the specification;
each screen stays a labelled placeholder until its tests in `TEST_PLAN.md` pass. Brand
fonts need licensed font files. Packages marked *manual* need the client's keys or a
version check. For Expo and Capacitor, framework-matched packages are resolved on the
first build; commit the lock file afterwards.

## Other ways to add an app

- **Hand-written brief** (`brief` instead of `spec_id`): the eight files carry the
  brief's answers as written (`app/specs/handwritten.py`). The optional one-screen
  scaffold uses the brief's colours, with the text colour darkened or lightened until it
  meets WCAG AA on the background. Nothing is derived or cross-checked, so prefer an
  approved specification for new clients.
- **Existing repository**: the repository brings its own eight files, which
  `docs/REGISTER-EXISTING-REPO.md` describes. A specification cannot be combined with an
  existing repository.

Whichever way an app arrives, the separation check (`distinctness.py`) compares it with
the Factory's other apps: spec text that is mostly shared, identical code files or an
identical set of four or more dependencies are flagged. Generated documents are written
around each app's own name, purpose, brand and plan so that two derived apps do not
trip it.
