-- 0014: TLS certificate info on HTTP services (Phase 4, TLS only).
--
-- The worker's existing httpx run gains -tls-grab (no extra stage, no extra
-- HTTP requests: the certificate comes from the handshake already made).
-- Only the leaf certificate facts triage needs are stored: subject/issuer,
-- SANs, validity window, sha256 fingerprint and the self-signed/mismatched
-- flags. Screenshots and banner grabbing are deliberately not part of this
-- phase.
--
-- Change tracking gains cert_changed, emitted only when the subject or SAN
-- set really changes — a plain renewal (new fingerprint/dates, same names)
-- is not an event.

ALTER TABLE programs
    ADD COLUMN IF NOT EXISTS tls_enabled BOOLEAN NOT NULL DEFAULT true;

ALTER TABLE http_services
    ADD COLUMN IF NOT EXISTS tls_subject_dn TEXT,
    ADD COLUMN IF NOT EXISTS tls_issuer_dn TEXT,
    ADD COLUMN IF NOT EXISTS tls_sans TEXT[] NOT NULL DEFAULT '{}',
    ADD COLUMN IF NOT EXISTS tls_not_before TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS tls_not_after TIMESTAMPTZ,
    ADD COLUMN IF NOT EXISTS tls_fingerprint_sha256 TEXT,
    ADD COLUMN IF NOT EXISTS tls_self_signed BOOLEAN NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS tls_mismatched BOOLEAN NOT NULL DEFAULT false;

-- Extend the kind CHECK from 0013 with cert_changed.
ALTER TABLE changes DROP CONSTRAINT IF EXISTS changes_kind_check;

ALTER TABLE changes
    ADD CONSTRAINT changes_kind_check
    CHECK (kind IN (
        'host_new',
        'host_became_resolved',
        'host_became_unresolved',
        'ips_changed',
        'cname_changed',
        'service_new',
        'service_status_changed',
        'service_title_changed',
        'service_tech_changed',
        'port_new',
        'cert_changed'));
