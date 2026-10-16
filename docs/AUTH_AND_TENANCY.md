# Auth And Tenancy

## Purpose

This document describes the current authentication flow, request-context model, and tenant-scoping rules that shape the rest of the system.

## Authentication Model

PrepIQ uses JWT-based authentication.

The backend receives bearer tokens and uses them in two layers:

- middleware for best-effort request-state extraction
- route dependencies for actual authentication and authorization enforcement

Identity services now live in `app/services/identity/`. Login rejects disabled accounts. `/auth/me` reads the employee within the requested tenant and derives permissions and the displayed role from the current account, with role/mapping/permission tenant predicates. Account mutations verify credentials and merge preferences under current locks. See [IDENTITY_RESTAURANT_REFACTOR.md](IDENTITY_RESTAURANT_REFACTOR.md).

The token extraction dependency and legacy permission gate still use signed claims. Refresh-cookie behavior and device registration compatibility are retained. This extraction does not add central access-token revocation or change shared-access behavior.

## Middleware Behavior

`AuthExtractionMiddleware` decodes the bearer token when possible and populates `request.state` with:

- `username`
- `restaurant_id`
- `subscription_tier`

Important behavior:

- middleware does not reject requests on its own
- invalid tokens are logged and skipped
- actual 401 behavior is left to route dependencies so responses still flow through FastAPI correctly

This makes middleware contextual, not authoritative.

## Route Dependency Behavior

The main backend auth dependency is `get_current_user` in `app/api/dependencies.py`.

It decodes the JWT and constructs `CurrentUser` with:

- `username`
- `restaurant_id`
- `subscription_tier`
- `employee_id`
- `name`
- `role_id`

This object is the main user-context contract used by service construction.

## Service Construction Pattern

Most backend services are created through `build_service(...)` and receive:

- `db`
- `restaurant_id`
- `subscription_tier`
- `employee_id`

This pattern is the standard mechanism for tenant-aware business logic.

## Permission Model

The backend also supports permission-aware access through `check_permissions(...)`.

Current behavior:

- if `role_id` is absent, shared-access v1 behavior can bypass granular permission enforcement
- if `role_id` is present, permissions are checked against role-permission records scoped to the same restaurant

This permission model still exists, but it should be treated as a task-specific or legacy-style infrastructure surface rather than the default framing for all new v1 feature work.

This means permission checks are role-aware and tenant-aware.

## Tenancy Model

PrepIQ is multi-tenant by restaurant.

The operational rule is:

- normal application reads and writes must stay inside the current `restaurant_id`

This is enforced primarily through repository construction and query patterns.

## Repository Pattern

Repositories are expected to receive:

- `db`
- `restaurant_id`

Normal tenant-bound repositories should inherit from `BaseRepository` so restaurant filtering remains consistent.

This is one of the most important data-isolation rules in the system.

## Client Auth Model

### Web

The web client stores and restores auth session information through local storage.

Current stored state includes:

- token
- user
- tier
- preferences
- theme

The web auth context also normalizes tier values so non-basic backend tiers become `full` in client access logic.

### Mobile

The mobile client mirrors the same pattern through async storage.

Current stored state includes:

- token
- user
- tier
- preferences
- theme

Mobile also normalizes backend tiers into `basic` versus `full` for client access behavior.

## Device registration compatibility

`/auth/register-device` still uses the identity service and auth DTOs. Registration persists a SHA-256 fingerprint hash and returns a device token. Native device/POS HTTP modules and their unused device-context extraction dependency are retired; token utilities and ORM mappings remain for the supported registration contract.

## Current authentication behavior and checks

Login accepts the existing form username/password fields, trims the username, verifies the stored password and rejects disabled accounts. Successful responses include access-token expiry, normalized tier and preferences. The refresh token is an HttpOnly, SameSite=Lax cookie; the current route sets `secure=False`. `/auth/refresh` uses that cookie, and `/auth/me`/`whoami` read current tenant-scoped account and role state. Logout records activity and deletes the refresh cookie. A JWT `jti` is present for future use; current auth does not enforce a token blacklist or MFA.

Useful manual regression checks from the old auth testing notes are retained here:

1. Verify successful login, bad credentials, blank/trimmed usernames and a disabled account using a disposable test account.
2. Reload each client and check its restored token, user, tier and preferences; verify Basic/Full normalization for legacy tier values.
3. Check `/auth/me` with valid, missing, expired and foreign-tenant account context. Shared-access accounts without a role retain their existing behavior.
4. Exercise password/email/phone and preference updates through the current settings routes; verify credential checks and unchanged fields.
5. Exercise refresh with and without its cookie, then logout and check cookie/client-state clearing. Logout does not promise immediate revocation of an already issued access token.
6. Check device registration against the current request/response DTO when that compatibility path is used.

Automated coverage lives in `tests/configuration/`, with concurrency and tenant/reference guards. The original manual testing and implementation narratives remain [archived](../notes/archive/auth/AUTH_V1_TESTING_GUIDE.md). Migration context now lives [beside the SQL scripts](../scripts/migrations/README.md). Historical MFA/blacklist preparation is not an implemented authentication feature.

## Documentation Rule

When documenting auth-sensitive or tenant-sensitive behavior:

- distinguish middleware context extraction from enforced auth dependencies
- distinguish backend tier values from client-normalized tier buckets
- keep `restaurant_id` isolation explicit
- treat permission checks and tenant checks as related but different concerns
