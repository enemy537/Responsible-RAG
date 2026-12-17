Status: done

# C2 — Static site, CloudFront, ACM, Route 53

**Spec:** §2.1 (Static site, DNS and TLS).
**Owns:** `cloud/modules/edge/`, `cloud/modules/dns/`.
**Depends on:** C1

## Acceptance criteria
- [x] Private S3 site bucket with OAC. CloudFront serves the default behaviour from S3, and `/api/*` from API Gateway (from C4) with no caching, all methods, and the Authorization header forwarded.
- [x] SPA fallback via a viewer-request CloudFront Function on the default (S3) behavior only (extension-less paths → `/index.html`); no distribution-wide error responses, so API 403/404 are untouched.
- [x] ACM certificate in us-east-1 with DNS validation in the Route 53 zone. Apex and `www` aliases.
- [x] The hosted zone's NS records are output, with the registrar steps in `docs/runbooks/dns.md`.
- [x] Security headers response policy (HSTS, nosniff, frame-deny, referrer).

## Notes
- **dns** (wired in `main.tf`): inputs `domain_name`, provider alias `aws.us_east_1`. Outputs `zone_id`, `name_servers`, `certificate_arn` (validated; apply blocks until the registrar NS are set, see `docs/runbooks/dns.md`). Root output `name_servers` added.
- **edge** (stub commented in `main.tf`, validated standalone): inputs `name_prefix, domain_name, zone_id, certificate_arn, api_origin_domain` (HTTP API host, no scheme), `origin_verify_secret` (sensitive). Outputs `site_bucket`, `distribution_id`, `distribution_domain`. Alias A/AAAA records for apex and www are created inside edge.
- **Requests to others:** C1/root needs a `origin_verify_secret` variable (or C4 generates it and exposes it); C4 must output `api_origin_domain` and validate header `X-Origin-Verify`. Then uncomment the edge block and add site outputs.
- `/api/*`: CachingDisabled, AllViewerExceptHostHeader (forwards Authorization), all methods, https-only, read timeout 30 s. PriceClass_100, HTTP/3, TLS 1.2_2021, security headers (HSTS, nosniff, DENY, referrer) on both behaviors.
- fmt and validate clean (root with Docker, edge standalone).
