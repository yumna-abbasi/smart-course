# Auth / Login Flow

Auth Service (port 8006) is the sole owner of credential operations — password hashing, password verification, and JWT issuance. It shares `postgres-users` with User Service but no service other than Auth Service ever writes or reads password hashes.

---

## Student self-registration

- Student calls `POST /auth/register` with email, password, and full name
- Auth Service always forces `role = student` regardless of any role field in the request, preventing privilege escalation at registration time
- Auth Service hashes the password using PBKDF2-SHA256 with 390,000 iterations and a random 16-byte salt, stored as `pbkdf2_sha256$iterations$salt_b64$digest_b64`
- Auth Service persists the new user record to `users_db`
- Returns the user record — no token is issued at registration

## Admin-created user

- Admin authenticates first (see Login below) and holds a JWT with `role = admin`
- Admin calls `POST /users` on User Service with email, password, full name, and target role
- User Service verifies the JWT locally via `verify_token()` from `smartcourse_shared` — no network call to Auth Service
- User Service delegates creation to Auth Service via an internal HTTP call: `POST /internal/users`
- Auth Service hashes the password and persists the user with the specified role to `users_db`
- User Service returns the new user record to the admin

## Login

- User calls `POST /auth/login` with email and password
- Auth Service fetches the user record from `users_db` by email
- Auth Service verifies the submitted password against the stored hash using `hmac.compare_digest` — constant-time comparison to prevent timing attacks
- If the user record is not found or the password is wrong, a generic `401 Unauthorized` is returned — the response does not distinguish between the two cases
- Auth Service checks the `is_active` flag; inactive users receive `403 Forbidden`
- Auth Service issues a signed JWT (HS256, pure stdlib — no third-party JWT library) containing:
  - `sub` — user UUID
  - `role` — user role string
  - `iat` — issued-at timestamp
  - `exp` — expiry timestamp (default 120 minutes, configurable)
- Returns `{ access_token, role, user }` to the caller

## Authenticated requests to any service

- Client includes `Authorization: Bearer <token>` on every protected request
- Each service calls `verify_token()` from `smartcourse_shared.auth` — validates the HS256 signature and the `exp` claim locally using only the shared JWT secret; no network call is made to Auth Service at request time
- User Service is the only service that additionally performs a DB lookup: it hydrates the full `User` ORM object from `users_db` to enforce `is_active` and expose the user to the handler
- All other services (Course, Enrollment, Progress, Analytics, Notification) trust the `sub` and `role` claims from the token directly and never hit a database during auth

## Password update

- User (self) or admin calls `PUT /users/{id}` on User Service with a new password
- User Service verifies the JWT and enforces that only the account owner or an admin may update the password
- User Service delegates the credential update to Auth Service via an internal HTTP call: `PATCH /internal/users/{id}/password`
- Auth Service rehashes the new password and updates `users_db`
- Returns `204 No Content`; no new token is issued — the existing token remains valid until expiry
