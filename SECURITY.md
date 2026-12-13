# Security Policy

## System and Scope

TaskFlow is a personal task planner with browser guest storage, authenticated
Supabase storage and synchronization, and Python desktop companions for KDE,
Linux and Windows. This policy covers application source, database migrations,
desktop clients and installers, and release automation in this repository.
The repository owner is responsible for confirming deployment configuration;
checked-in migrations and documentation do not prove the deployed state.

## Threat Model and Trust Boundaries

Treat browser clients, task/course/Todo content, local imports, HTTP requests,
resource identifiers and third-party sites as untrusted inputs. A signed-in
user is authorized for their own data only. The browser and desktop clients use
public Supabase keys and user sessions; they must never receive service-role
or secret keys.

Supabase Auth, PostgreSQL RLS and private Realtime authorization are server-side
enforcement boundaries. A client-side filter or UI state reset is not a
replacement for authorization. Repository instances retain the account scope
for which they were created even when a shared client's session changes.

The desktop companion crosses a separate loopback HTTP boundary. Being on
localhost does not make a caller trusted. Its per-install API credential,
account tokens, cached personal data and generated connection files are
sensitive. Installation and release tooling can write files or launch processes
with the installing user's privileges.

## Security Invariants

- Every task, course and Todo operation must remain bound to the intended
  account. Stale asynchronous work after sign-out or account change must not
  read, create, mutate or import data under another account.
- RLS must deny unauthenticated access and cross-account CRUD, including
  ownership reassignment and bulk import. Per-user Realtime topics must enforce
  the same isolation.
- Account transitions must remove prior-account snapshots and subscriptions;
  late results must not restore them. Authentication failures must not grant
  cloud access.
- Guest-to-cloud imports require the user's explicit action, verify the intended
  destination and imported content, preserve concurrent guest edits and failures,
  and remain safely retryable.
- User-authored content must be rendered as data without script, markup or
  command execution. Identifiers and imported inputs must be validated at the
  boundary where they affect a privileged operation.
- Every desktop companion endpoint must remain loopback-only and require the
  installation's bearer credential, expected Host and browser-origin rejection.
  CORS must not expose this API to arbitrary web pages.
- Passwords, bearer and refresh tokens, local API credentials and private task
  data must not leak through logs, API responses, artifacts or releases.
  Sensitive desktop files must have appropriate access restrictions for each
  supported platform.
- Install, update and uninstall paths must remain confined to their intended
  application-owned destinations. Uninstall must not delete unrelated user data.
- Credentials must travel only to the intended authenticated cloud service over
  an appropriately protected transport. Release builds must contain only public
  configuration, never account sessions or installation credentials.

## Reportable Findings and Severity Context

Report reachable failures of these boundaries with the attacker capability,
entry point, affected account or asset, and concrete impact. Cross-account
data access or mutation, credential disclosure, unauthorized companion access,
and unsafe installation or release behavior are material findings.

Assess severity from demonstrated reachability and impact. Missing controls,
dependency names, unsupported deployment assumptions and failing mocks alone
do not establish an exploitable vulnerability. A test is evidence of the
behavior it exercises; it is not proof of deployed database authorization or
of behavior on an untested operating system.

## Out of Scope, Exclusions, and Accepted Risk

No finding class or component is excluded by this policy. Any future accepted
risk or suppression requires an explicit owner decision and supporting evidence.
This policy does not authorize live-service testing, changes to external
systems, access to other users' data or disclosure of sensitive findings.

## Known Limitations and Compensating Controls

Guest data is browser-local. The documented desktop design stores tokens in
private files rather than an encrypted keyring. These are design facts to
consider when establishing attacker preconditions, not blanket exclusions.

Production migration state, Supabase Realtime public-access settings, Auth
configuration, hosting controls and platform-specific file permissions require
separate verification. Local unit tests and source inspection cannot establish
that these deployed controls are active. Password reset, OAuth, collaboration,
recurring tasks and an offline mutation queue are not implemented according to
the current project documentation; their absence is not itself proof of a
security-boundary failure.
