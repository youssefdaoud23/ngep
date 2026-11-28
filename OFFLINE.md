# Mobile and offline mode

Use a secure context: HTTPS with a trusted certificate, or localhost during development. Browser installation availability depends on the browser/OS. The PWA service worker caches only the public shell, JavaScript, stylesheet, manifest and icon. No auth or business API responses are cached, and logout does not delete encrypted pending submissions.

1. Sign in, open a published form while connected. Keep it open if you expect loss of connectivity.
2. Select Save encrypted offline instead of submitting. Use a unique separate passphrase (12–256 characters). Fill the form and submit. A device-only receipt appears.
3. Reconnect, sign in to the same account/server and open Offline outbox. Enter the passphrase, unlock an entry, inspect the payload and confirm synchronization. The server enforces current authorization and the published version. A successful receipt removes only that local entry. Failure retains it. A stale schema needs manual review/re-entry. No background synchronization or automatic retries.

Storage is bounded to 100 entries per account, 128 KiB each. AES-GCM with random per-entry IV, PBKDF2-SHA256 with 310,000 iterations and random salt. The passphrase is not stored. This protects at-rest browser data against casual access; it cannot protect against malicious scripts, device compromise, unlocked memory, weak passphrases or a compromised server. The browser can erase storage, and there is no passphrase recovery. Use trusted managed devices; avoid sensitive data in test environments. A user who lost authorization cannot synchronize. Local encrypted entries may remain on the device until removed. No server-side offline revocation of data already stored locally.

The server commits each submission ID receipt alongside the record and workflow enqueue. An identical request ID returns the first receipt, with no duplicate enqueue; changed payloads or account/server mismatch fail. This is not exactly-once external workflow delivery; existing automation uncertainty/reconciliation rules still apply.

Deferred: offline schema/package download, multi-device sync, offline record editing, conflict merge, native mobile apps, mobile-device management and live deployment acceptance.
