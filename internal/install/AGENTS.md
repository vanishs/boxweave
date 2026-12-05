# Installer module

Use current source/tests and the relevant [installation](../../docs/getting-started/MANUAL_INSTALL.md) or [Doctor/Recover](../../docs/process/DOCTOR_RECOVER.md) contract. Use the matching [upgrade lineage and compatibility contract](../../docs/getting-started/MANUAL_INSTALL.md#forward-only-controller-upgrade-new-baseline). Preserve exact ownership, original receipts, approval/drift checks and native poststate.

Use a suitable authorized fixture; clean-host setup is needed only for tests that actually require it. Diagnose real refusals without bypassing safeguards. No extra workflow or approval for ordinary in-scope development.
