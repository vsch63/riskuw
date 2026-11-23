# RiskUW API Versioning Policy

## Overview

RiskUW implements a **URL-based API versioning** strategy with a 12-month deprecation policy. This document describes the versioning scheme, deprecation process, and migration guidelines for API consumers.

## Versioning Scheme

### URL Path Versioning (Primary)

API versions are specified in the URL path:

```
/api/v1/...    # Version 1 (deprecated)
/api/v2/...    # Version 2 (current)
```

### Header-Based Versioning (Fallback)

Clients can also specify version via headers:

```http
# Custom header
X-API-Version: v2

# Or via Accept header (RFC 7231)
Accept: application/vnd.riskuw.v2+json
```

### Version Detection Priority

1. **URL Path** (`/api/v1/`, `/api/v2/`) - Highest priority
2. **Accept Header** (`application/vnd.riskuw.v2+json`)
3. **Custom Header** (`X-API-Version: v2`)
4. **Default** - Latest stable version (currently v2)

## Supported Versions

| Version | Status | Release Date | Sunset Date | Support Level |
|---------|--------|--------------|-------------|---------------|
| v1 | Deprecated | 2024-01-15 | 2026-12-31 | Security fixes only |
| v2 | Current | 2026-01-15 | TBD | Full support |

## Deprecation Policy

### 12-Month Deprecation Window

When a new version is released:
- Previous version enters **deprecated** status
- 12-month sunset period begins
- Deprecation headers added to all responses

### Deprecation Headers

Deprecated API versions include these headers in responses:

```http
Deprecation: true
Sunset: Sat, 31 Dec 2026 23:59:59 GMT
Link: <https://api.riskuw.example.com/api/v2/...>; rel="successor-version"
Warning: 299 - "API version v1 is deprecated and will be retired on 2026-12-31. Please migrate to version v2."
```

### Header Definitions

| Header | Description | Example |
|--------|-------------|---------|
| `Deprecation` | Indicates deprecated endpoint | `true` |
| `Sunset` | RFC 7234 date when version will be removed | `Sat, 31 Dec 2026 23:59:59 GMT` |
| `Link` | Points to successor version | `<https://api.example.com/api/v2/...>; rel="successor-version"` |
| `Warning` | Human-readable deprecation notice | `299 - "API version v1 is deprecated..."` |
| `X-API-Version` | Version that served the response | `v1` |
| `X-API-Supported-Versions` | All currently supported versions | `v1, v2` |

## Migration Guide

### From v1 to v2

#### Breaking Changes in v2

1. **Response Format Standardization**
   - All list endpoints return paginated responses with consistent structure
   - Error responses follow RFC 7807 Problem Details format

2. **Authentication**
   - JWT tokens now include `token_kind` claim
   - Session version tracking for forced re-authentication

3. **Rate Limiting**
   - Per-tenant daily quotas added
   - Sliding window algorithm replaced fixed window

3. **New Required Fields**
   - `tenant_id` required in all mutating requests
   - `request_id` correlation ID in all responses

#### Migration Steps

1. **Update Base URL**
   ```diff
   - const BASE_URL = 'https://api.riskuw.example.com/api/v1'
   + const BASE_URL = 'https://api.riskuw.example.com/api/v2'
   ```

2. **Handle Paginated Responses**
   ```typescript
   // v1
   const users = await api.get('/users');
   
   // v2
   const response = await api.get('/users');
   const users = response.data.items;
   const total = response.data.total;
   ```

3. **Update Error Handling**
   ```typescript
   // v1
   catch (error) {
     console.error(error.response.data.detail);
   }
   
   // v2
   catch (error) {
     const problem = error.response.data;
     console.error(problem.title, problem.detail, problem.instance);
   }
   ```

4. **Add Tenant Context**
   ```typescript
   // v2 requires tenant_id for write operations
   await api.post('/submissions', {
     ...data,
     tenant_id: currentUser.tenantId  // Required in v2
   });
   ```

## Client SDK Usage

### Versioned Client (Recommended)

```typescript
import { createVersionedClient, useAPIVersion } from '@/api/versioned-client';

// In React components
function MyComponent() {
  const { client, version, warnings } = useAPIVersion();
  
  const fetchData = async () => {
    const data = await client.get('/submissions');
  };
  
  if (warnings.length > 0) {
    return <DeprecationBanner warnings={warnings} />;
  }
  
  return <div>Current version: {version}</div>;
}
```

### Manual Version Control

```typescript
import { versionedApiClient } from '@/api/versioned-client';

// Set version globally
versionedApiClient.setVersion('v2');

// Or per-request
const data = await versionedApiClient.get('/submissions', {}, 'v2');

// Check deprecation status
if (versionedApiClient.isDeprecated('v1')) {
  const warning = versionedApiClient.getDeprecationWarning('v1');
  console.warn(`Migrate to ${warning?.successorVersion} by ${warning?.sunsetDate}`);
}
```

## Version Lifecycle

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│  Release    │────▶│  Current    │────▶│  Deprecated │────▶│  Retired    │
│  Candidate  │     │  (Stable)   │     │  (12 months)│     │  (Removed)  │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                           │                    │
                           │                    │
                    Full support         Security fixes
                    New features         Deprecation headers
                                         Migration period
```

### Version Release Schedule

- **Major versions** (v1, v2, v3): Released annually
- **Minor versions**: Not used (all changes are backward-compatible within a major version)
- **Patch versions**: Not exposed in API (handled transparently)

## Backwards Compatibility Guarantees

Within a major version (e.g., v2.x):

✅ **Guaranteed:**
- Existing endpoints will not be removed
- Existing fields will not be removed or type-changed
- Existing query parameters will not be removed
- Response status codes for success cases unchanged

❌ **Not Guaranteed:**
- New fields may be added to responses
- New optional query parameters may be added
- New endpoints may be added
- New error codes may be added for new validation rules

## Testing Multiple Versions

### Local Development

```bash
# Run tests against v1
API_VERSION=v1 npm test

# Run tests against v2
API_VERSION=v2 npm test

# Run tests against both
npm run test:all-versions
```

### CI/CD Pipeline

The CI pipeline runs tests against all supported versions:

```yaml
# .github/workflows/api-tests.yml
strategy:
  matrix:
    api-version: ['v1', 'v2']
steps:
  - name: Run API tests
    run: npm test -- --api-version=${{ matrix.api-version }}
```

## Monitoring & Alerts

### Deprecation Metrics

Track these metrics to monitor migration progress:

- `api_requests_by_version` - Request count per version
- `api_deprecation_warnings` - Deprecation header responses sent
- `api_migration_rate` - Percentage of traffic on latest version

### Alerting Rules

```yaml
# Alert if >10% traffic on deprecated version after 6 months
- alert: HighDeprecatedAPIUsage
  expr: |
    sum(rate(api_requests_by_version{version=~"v1"}[5m]))
    /
    sum(rate(api_requests_by_version[5m]))
    > 0.10
  for: 1h
  labels:
    severity: warning
  annotations:
    summary: "High usage of deprecated API version"
```

## Product Versioning API (Sprint 3)

RiskUW v2 includes a product versioning system for configuration snapshots,
diff, and rollback. These endpoints are under the product resource and require
`admin` or `super_admin` role.

### Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/products/{code}/versions` | List all versions for a product (descending) |
| `GET` | `/products/{code}/versions/{version}` | Get full snapshot for a specific version |
| `GET` | `/products/{code}/versions/diff?from={v1}&to={v2}` | Field-level diff between two versions |
| `POST` | `/products/{code}/versions/{version}/rollback` | Rollback to a version (creates new version) |

### List Versions Response

```json
[
  {
    "id": "uuid",
    "version_number": 3,
    "created_at": "2026-11-19T10:30:00Z",
    "changed_by": "admin",
    "change_reason": "Rollback to version 1: Fixed STP threshold"
  },
  {
    "id": "uuid",
    "version_number": 2,
    "created_at": "2026-11-19T10:00:00Z",
    "changed_by": "admin",
    "change_reason": "Updated STP threshold"
  },
  {
    "id": "uuid",
    "version_number": 1,
    "created_at": "2026-11-19T09:00:00Z",
    "changed_by": "admin",
    "change_reason": "Initial version"
  }
]
```

### Diff Response

```json
{
  "from_version": 1,
  "to_version": 2,
  "changes": [
    {
      "field": "product.stp_threshold",
      "old_value": 50,
      "new_value": 75,
      "change_type": "changed"
    },
    {
      "field": "thresholds[0].max_age",
      "old_value": 65,
      "new_value": 70,
      "change_type": "changed"
    }
  ],
  "total_changes": 2
}
```

### Rollback Request/Response

**Request:**
```json
{
  "reason": "Revert STP threshold change"
}
```

**Response:**
```json
{
  "version_number": 4,
  "rollback_from_version": 1,
  "message": "Product rolled back to version 1, created new version 4"
}
```

### Diff Algorithm

- Deep object comparison across the full product graph (product, rules, thresholds, build_table, formulas, uw_scales)
- Nested objects use dot notation (e.g., `thresholds.stp_threshold`)
- Arrays show as added/removed items by index
- Change types: `added`, `removed`, `changed`

### Rollback Behavior

1. User selects target version N
2. Modal shows diff (current vs version N)
3. User enters reason → confirms
4. System creates new version N+1 with version N's snapshot
5. Applies all config to product + related tables in single transaction
6. Logs audit event with `entity_ref: "product_code:vN→vN+1 (rollback)"`
7. UI refreshes to show new version

### Garbage Collection

- Keeps last 100 versions per product
- Cron job deletes older versions (soft delete with `deleted_at`)
- Configurable via `VERSION_GC_MAX_VERSIONS` env var (default: 100)

## Support Contacts

- **API Questions**: api-support@riskuw.example.com
- **Migration Assistance**: platform-team@riskuw.example.com
- **Security Issues**: security@riskuw.example.com

## Changelog

| Date | Version | Changes |
|------|---------|---------|
| 2026-11-19 | v2.1.0 | Product Versioning API (Sprint 3): snapshots, diff, rollback, audit trail, GC |
| 2026-01-15 | v2.0.0 | Initial v2 release with pagination, RFC 7807 errors, tenant context |
| 2024-01-15 | v1.0.0 | Initial API release |