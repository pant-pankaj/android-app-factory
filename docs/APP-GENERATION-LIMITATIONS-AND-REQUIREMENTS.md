# Android App Factory — App Generation Limitations, Similarity Risks & Product Requirements

**Assessment date:** 24 December 2026  
**Repository reviewed:** `pant-pankaj/android-app-factory` (`main`)  
**Purpose:** Record what the current codebase actually generates, where it is still only a starter/scaffolding system, what can make client apps look or behave alike, and what must be added before the Factory can reliably produce complete, client-specific Android products.

> **Update, later the same day:** new apps now start from a product brief that becomes the eight specification files, starter code is optional, existing repositories can be registered with their own code and workflow, and the separation check compares specifications, source and dependencies between apps. Sections 2, 3A, 3B and 3G describe the version before that change. The factory still does not write an app's features for you.

---

## 1. Executive summary

The current Factory has useful infrastructure: per-app private GitHub repositories, five technology starter choices, per-app signing identities, GitHub Actions builds, APK/AAB artifact handling, client account access, and an encrypted signing-key vault.

However, **the current app generator is primarily a starter-project/scaffolding generator, not yet a complete requirements-to-application generator**.

The most important limitation is that app creation currently accepts a small set of registration fields (name, package ID, description, source repository, certificate subject, technology and owner). The repository provisioning code calls the selected starter's `files(package_id, app_name)` function. The detailed product description is not transformed into a structured feature specification, UX plan, design system, architecture, data model, dependency plan or app-specific implementation.

As a result, choosing different technologies can produce different starter scaffolds, but it does not by itself ensure that two apps have meaningfully different product functionality, user journeys, UI, themes, data handling or architecture.

**Important clarification about app flags:** We cannot conclude from the codebase alone that another app was flagged by Google Play because it shared a template or technology. Google does not publish a simple rule that says using the same framework, starter template, SDK or design pattern automatically causes enforcement. Reused code, repetitive functionality, misleading metadata, policy violations, low-value/repetitive content, unsafe permissions, ownership/control signals and other evidence may be considered in context. The Factory must create legitimate, useful, policy-compliant apps—not attempt to disguise common ownership or evade enforcement. Separate repositories and signing keys are good isolation/security practices, but they do not guarantee that Google will not associate apps or accounts.

---

## 2. What is implemented today (confirmed in source)

### 2.1 Technology starter registry

The current registry in `backend/app/starters/__init__.py` exposes these choices:

| Factory option | Current implementation |
|---|---|
| `native` | Native Android starter, currently a Java `MainActivity` (the UI label says Kotlin/Java, but the generated activity inspected is Java) |
| `flutter` | Flutter/Dart starter |
| `maui` | .NET MAUI Android starter |
| `react_native` | React Native using Expo prebuild |
| `capacitor` | Ionic/Capacitor-style web-to-Android starter |

The selected starter also supplies a corresponding GitHub Actions workflow. This is a useful foundation, but the technology choice is currently a single registration value—not the output of a requirements-based architecture decision.

### 2.2 Current starter UI is placeholder-level

The inspected starter files contain minimal placeholder experiences:

- **Native:** a single Java Activity with a centered text label. The manifest uses Android's built-in Material Light theme and a generic label. The generated native starter does not yet provide a Kotlin/Jetpack Compose implementation.
- **Flutter:** a single screen with a generic message and `ThemeData(useMaterial3: true)`. No client-specific color, typography, spacing, component or navigation system is generated.
- **React Native / Expo:** a single basic view with a white background, centered content and a simple title. No client-specific design tokens or real product flows.
- **.NET MAUI:** a basic page with a centered label. No product-specific page hierarchy, navigation or design system.
- **Capacitor:** a very small HTML page with system fonts and basic centered layout. It is a web shell starter, not a generated Ionic product experience.

These are valid starting points for developers to customize. They should not be represented as finished client apps.

### 2.3 Current registration input is too small for full app generation

The current `AppCreate` schema includes:

- App name
- Android application/package ID
- Short description
- Optional source repository
- Certificate subject details
- One technology selection
- Client owner assignment

It does **not** currently capture a full app brief, such as:

- Target audience, business purpose and problem being solved
- Core features and feature priorities
- User roles and permissions inside the app
- User journeys, screens, navigation and states
- Brand assets, color palette, typography and visual references
- Data entities, storage rules, sync and offline requirements
- Backend, API contracts, authentication and integrations
- Required Android permissions and justification
- Privacy, retention, deletion and consent requirements
- Accessibility, localization and device support
- Analytics, crash reporting and notification requirements
- Performance, reliability and security requirements
- Acceptance criteria and test scenarios

The short description is not a substitute for these requirements.

---

## 3. The specific limitations that can make generated apps too similar

### A. No structured per-app Markdown specification

The current generated repository does not receive a complete product specification in Markdown. There is no enforced, app-specific set of documents that explains what this particular app is supposed to do and how it must be built.

**Required change:** Every generated app repository should contain a reviewed specification pack:

1. `APP_SPEC.md` — product purpose, audience, features, exclusions, roles, user journeys and acceptance criteria.
2. `DESIGN_SYSTEM.md` — client brand, colors, typography, spacing, iconography, components, layout rules, dark/light mode and accessibility.
3. `ARCHITECTURE.md` — modules, navigation, state management, data flow, backend boundaries, offline strategy and major technical decisions.
4. `TECH_STACK.md` — selected framework, language, SDK/toolchain versions, libraries, dependency rationale and alternatives considered.
5. `DATA_AND_API.md` — data model, API contracts, authentication, integrations, error handling and sync behaviour.
6. `SECURITY_PRIVACY.md` — permissions, sensitive data, consent, storage, encryption, retention, deletion and privacy disclosures.
7. `TEST_PLAN.md` — unit, integration, UI, accessibility, security and release acceptance tests.
8. `RELEASE.md` — package ID, versioning, SDK targets, signing expectations and release procedure.

These documents must describe the actual app, not be copied unchanged from a common template. The implementation and tests must be checked against them.

### B. No real app-specific design system generation

The current starters use framework defaults or a tiny hard-coded layout. The Factory does not currently generate a design system from client branding and UX requirements.

**Required change:** Generate per-app design tokens and reusable UI components from the approved design brief. At minimum define:

- Primary, secondary, accent, background, surface, text, border and status colors
- Typography family, scale, weights and line heights
- Spacing scale, sizing, corner radii, elevation and layout breakpoints
- Buttons, inputs, cards, lists, dialogs, navigation, empty states, loading states and error states
- Icon and image treatment
- Responsive layouts, accessibility contrast, touch targets and screen-reader labels
- Light/dark theme behaviour where required

A common design-system *mechanism* is acceptable. A single mandatory palette, screen layout or component arrangement for every client is not.

### C. No feature-driven architecture selection

The current technology field selects one of five fixed starter modules. It does not evaluate the product's needs and explain why a technology is suitable.

**Required change:** Add an architecture decision stage. Choose technology based on the actual requirements, team/client constraints, native-device integration, performance, offline use, accessibility, maintenance, existing systems and expected lifecycle. Support a justified choice of native Kotlin/Jetpack Compose, Java where needed, Flutter, React Native/Expo, .NET MAUI or Capacitor. Do not force a different stack merely to make apps look unrelated; do not force the same stack when it is unsuitable.

The current `native` option should be clarified: either implement a real Kotlin/Jetpack Compose starter as the preferred modern native option, or label the current Java starter accurately. A Kotlin/Java label must not imply that both implementations are already generated.

### D. No feature-specific application implementation

The starter generator currently writes fixed files from `starter.files(package_id, app_name)`. The app's business description is not used to generate a real feature set, screens, workflows or domain model.

**Required change:** Convert the approved `APP_SPEC.md` into a task plan and implementation. Build the actual domain features, navigation, state management, persistence, API integration, validation, error handling and accessibility behaviour. A starter screen that says “Your app is ready to customize” is only a scaffold and must be labelled as such in the dashboard.

### E. No app-specific dependency planning or inventory enforcement

The starter modules include framework/toolchain dependencies, but there is no complete product-driven dependency plan in the app-creation input. The reviewed starter code does not show a mandatory per-app software bill of materials (SBOM), license review, vulnerability report or dependency justification gate.

**Required change:**

- Add only dependencies required by the approved feature specification.
- Record each direct dependency, version, purpose, licence and transitive dependency tree.
- Generate an SBOM (for example CycloneDX) for every release.
- Run dependency vulnerability and licence checks before release.
- Pin or lock versions and define a controlled update policy.
- Flag abandoned, vulnerable, unmaintained or unnecessary packages.
- Avoid adding analytics, advertising, tracking or networking SDKs unless the product requires them and disclosures/consent are addressed.

Different apps may legitimately use the same mature libraries. The goal is justified, safe dependencies—not artificial dependency variation.

### F. No complete permissions/privacy policy analysis

The current starter manifests are minimal, but the Factory does not yet derive Android permissions from feature requirements and produce a verified permission/privacy rationale for every app.

**Required change:** Maintain a permission register. For each permission or sensitive API, record the feature requiring it, user-facing disclosure, runtime consent, data collected, retention, sharing and policy basis. Compare manifest permissions and SDK behaviour with the app's privacy policy and Google Play Data Safety answers. Remove permissions that are not needed.

### G. Similarity/separation check is narrow and heuristic

The current `backend/app/separation.py` checks a limited set of things:

- Same source repository across different clients
- Same certificate SHA-256 fingerprint
- Similar first two package-ID segments (warning)
- Matching certificate common name or organisation (warning)
- Configured Factory-owner identifiers appearing in selected text source files

The source scan includes selected text formats such as Kotlin, Java, Gradle, XML, JSON, Dart, C#, JavaScript, HTML, CSS, Markdown and configuration files. It skips common build/dependency directories and files over its size limit.

This is useful as a basic accidental-leakage check, but it is **not** a comprehensive application similarity, security, policy or originality review. It does not establish that two apps are different in their actual features, user journeys, visual design, runtime behaviour, API usage, data model, assets, privacy disclosures or store listing content. It also does not determine why Google may have reviewed or flagged an app.

**Required change:** Build a broader quality and compliance review based on legitimate product differentiation and policy correctness. Use human review for ambiguous findings; do not treat a similarity score as a Google enforcement predictor.

### H. No full release quality gate for product requirements

The current workflows focus on compiling, signing, verifying the signing certificate and uploading APK/AAB artifacts. That is essential, but successful compilation does not prove that the app is useful, safe, accessible, original in its product value, or compliant with Play policies.

**Required change:** Add tests and release gates for:

- Requirements acceptance criteria
- Unit, integration and UI tests
- App launch and critical user journeys
- Accessibility and responsive layout
- Permission and privacy consistency
- Dependency vulnerability and licence review
- SDK/target API compatibility
- Crash and performance checks
- Store listing and asset completeness
- Release artifact and signing verification

---

## 4. What should be common and what must be app-specific

The Factory should standardize reliable infrastructure—not force identical client products.

| Can be shared as Factory infrastructure | Must be decided and implemented per app |
|---|---|
| Authentication and account isolation | Product purpose and target audience |
| Private-repository provisioning | Features and user journeys |
| Build orchestration and CI workflow contract | Screen structure and navigation |
| Signing and certificate verification | Branding and design tokens |
| Secure secrets handling | Data model and business rules |
| Artifact storage and handover format | Backend/API integrations |
| Standard security/test tooling | Permissions and privacy disclosures |
| Documentation templates | Actual app-specific documentation |
| Common coding-quality rules | Architecture and dependency choices |

Reusable libraries and templates are allowed when they provide real engineering value. They must not silently impose identical business logic, screens, branding, permissions, data collection or unnecessary SDKs on unrelated clients.

---

## 5. Client-by-client isolation requirements

Continue preserving the existing isolation model:

- One private GitHub repository per app.
- Unique package/application ID per app, chosen legitimately for the client.
- Unique signing key and certificate per app.
- Repository-scoped GitHub Actions secrets.
- Separate app configuration, build history and artifacts.
- Access control so a client sees only their assigned applications.
- No client credentials or private source copied into another client's repository.
- No shared client data, API credentials or storage namespace.
- Audit app creation, source changes, build dispatch, signing, export and administrative actions.
- Ability to suspend/lock one app's build or credentials without automatically changing another app's state.
- Back up and recover each app's signing identity independently.

These controls limit accidental cross-client contamination and improve security. They do not guarantee that Google will not associate apps/accounts or apply policy enforcement across related entities.

---

## 6. Recommended end-to-end generation workflow

1. **Collect a real product brief.** Capture the app's purpose, users, features, journeys, branding, integrations, data and compliance requirements.
2. **Create the Markdown specification pack.** Draft `APP_SPEC.md`, `DESIGN_SYSTEM.md`, `ARCHITECTURE.md`, `TECH_STACK.md`, `DATA_AND_API.md`, `SECURITY_PRIVACY.md` and `TEST_PLAN.md`.
3. **Review and approve the specification.** Do not start implementation from an ambiguous one-line description.
4. **Choose technology with documented reasoning.** Use requirements and maintenance needs, not a random framework switch.
5. **Generate app-specific code and assets.** Implement the real screens, flows, data model and integrations. Avoid leaving placeholder screens in a release candidate.
6. **Create dependency and permission inventories.** Record why every important dependency and permission is needed.
7. **Run automated checks and tests.** Include code quality, SBOM, vulnerability/licence review, privacy/permission consistency, UI tests and accessibility.
8. **Run human product/compliance review.** Confirm that the app delivers the declared value and that listing, content, permissions and disclosures are accurate.
9. **Build and cryptographically verify.** Keep the per-app signing identity unchanged across future releases.
10. **Deliver the complete client handover.** Include source, technical docs, dependency/SBOM inventory, assets, build artifacts, signing package when explicitly requested, and release instructions.

---

## 7. Priority implementation roadmap

### P0 — Correctly describe the current product
- Label generated starter projects as scaffolds, not complete apps.
- Make the dashboard show the selected technology and the actual starter limitations.
- Correct the Native Android label/implementation mismatch.
- Ensure the app name and launcher label are correctly applied in every starter.

### P1 — Specification-first app creation
- Expand app creation to capture a structured product brief.
- Generate the per-app Markdown specification pack.
- Require review/approval before code generation.
- Store the approved specification in that app's private repository.

### P2 — Real app-specific design and architecture
- Generate a design system from client brand requirements.
- Add architecture selection with a documented rationale.
- Implement actual product-specific screens, features and data flows.
- Support Kotlin/Jetpack Compose as a first-class native option.

### P3 — Dependency, security and privacy governance
- Generate SBOM and dependency/licence/vulnerability reports.
- Add permission rationale and privacy/Data Safety consistency checks.
- Scan app assets, configuration and source for accidental cross-client data leakage.
- Add API/backend isolation checks where an app uses external services.

### P4 — Product quality and release gates
- Add automated functional/UI/accessibility tests.
- Add crash/performance and target SDK checks.
- Add human review checklist and evidence archive.
- Block release when required checks fail, with actionable remediation.

### P5 — Continuous maintenance
- Track framework and dependency end-of-life.
- Re-test generated projects when starter versions change.
- Keep a per-app architecture/dependency history.
- Test signing recovery and client handover periodically.

---

## 8. Acceptance criteria for calling an app “client-ready”

An app should not be marked client-ready merely because APK/AAB build succeeded. It must satisfy all of the following:

- [ ] Approved app-specific `APP_SPEC.md` exists and matches implemented behaviour.
- [ ] App-specific `DESIGN_SYSTEM.md` exists and is applied in the UI.
- [ ] Architecture and technology decisions are documented.
- [ ] No placeholder-only screens or sample copy remain in release functionality.
- [ ] Core user journeys and acceptance criteria pass tests.
- [ ] App name, icon, package ID and store metadata are correct.
- [ ] Dependencies are justified, pinned, inventoried and checked.
- [ ] Permissions are necessary and disclosed accurately.
- [ ] Privacy policy and Data Safety declarations match actual app behaviour.
- [ ] Accessibility and supported-device checks pass.
- [ ] Client repository, configuration, data and signing identity are isolated.
- [ ] Release artifact signature matches the app's existing signing identity.
- [ ] Client handover documentation and future update instructions are complete.
- [ ] Required human review is recorded.

---

## 9. Evidence reviewed and scope limitations

This assessment is based on the current `main` branch source inspected on 24 December 2026, including:

- `README.md`
- `docs/ARCHITECTURE.md`
- `docs/SECURITY.md`
- `backend/app/schemas.py`
- `backend/app/routers/apps.py`
- `backend/app/github_actions.py`
- `backend/app/starters/__init__.py`
- `backend/app/starters/common.py`
- `backend/app/starters/native.py`
- `backend/app/starters/flutter.py`
- `backend/app/starters/react_native.py`
- `backend/app/starters/maui.py`
- `backend/app/starters/capacitor.py`
- `backend/app/separation.py`

This is a source-code assessment, not a review of Google's internal enforcement systems, an audit of every generated client repository, or a forensic analysis of any specific Play Console warning/suspension. To identify why a particular app was flagged, its exact Play Console notice, policy category, app bundle/source revision, permissions, SDK inventory, store listing and relevant review evidence must be examined.

## 10. Final conclusion

The current Android App Factory is a capable **multi-technology project provisioning and Android build/signing platform**, but it is not yet a complete **requirements-driven, design-aware, app-specific product generation platform**.

The highest-value next step is to make generation specification-first: every client gets an accurate Markdown product/design/architecture/technology/security specification, and the generated implementation must demonstrably follow it. Technology choice, theme, patterns, dependencies, permissions, data flows and functionality should be justified by that app's actual requirements.

The objective is legitimate product quality, client isolation, transparent ownership, security and Google Play policy compliance—not cosmetic code variation or an attempt to evade platform review.
